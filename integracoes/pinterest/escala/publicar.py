"""Publica 1 pin por execução (máx. 5 por dia de Brasília) com os achados mais vendidos da Shopee.

Prévia (padrão): gera até 3 artes aprovadas em saida/, sem publicar nem salvar estado.
Publicação (--publish): só no workflow da main com MIRA_PINTEREST_ESCALA_ENABLED=true.
"""
import argparse
import base64
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

if __name__ == "__main__":  # execução direta: torna integracoes/pinterest importável
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api import PinterestHTTPError, pinterest_request  # noqa: E402
from escala.arte import imagem_ok, render  # noqa: E402
from escala.candidatos import candidatos, tem_termo_comercial, vendas_txt  # noqa: E402
from escala.gemini import revisar, titulo_curto  # noqa: E402
from fila_automatica import existing_pins, normalize  # noqa: E402
from link_rules import affiliate_description  # noqa: E402
from publicar_lote import find_board  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
DADOS = ROOT / "_data/shopee_gamer_publicados.json"
STATE = ROOT / "integracoes/pinterest/estado_escala.json"
DESTINOS = ROOT / "docs/pinterest-listas.json"
SAIDA = ROOT / "saida"
PASTA = "Ofertas de Tecnologia e Achadinhos | MiraDesconto"
LIMITE_DIA = 5
TENTATIVAS_POR_EXECUCAO = 4
PREVIAS = 3
MAX_FOTO = 8 * 1024 * 1024
BRASILIA = timezone(timedelta(hours=-3))  # sem horário de verão desde 2019


class ApiPinterest:
    existing_pins = staticmethod(existing_pins)
    find_board = staticmethod(find_board)
    request = staticmethod(pinterest_request)


def baixar_foto(url):
    req = Request(url, headers={"User-Agent": "MiraDesconto-Pins/1.0"})
    with urlopen(req, timeout=30) as resp:
        dados = resp.read(MAX_FOTO + 1)
    if len(dados) > MAX_FOTO:
        raise ValueError("Foto grande demais.")
    return dados


def _git(*args, raiz=ROOT):
    r = subprocess.run(["git", *args], cwd=raiz, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"git {args[0]} falhou.")
    return r.stdout.strip()


def gerar_listas(raiz):
    """Regenera as listas do site (o achado fixado pelo pin vai no mesmo commit do estado)."""
    if not (raiz / "dados/listas.json").exists():
        return []
    sys.path.insert(0, str(raiz / "integracoes"))
    import listas
    listas.generate(root=raiz)
    return ["_data/listas_site.json", "_listas", "docs/pinterest-listas.json"]


def salvar_estado(state, path=STATE, git=None, raiz=ROOT, tentativas=3, gerar=gerar_listas):
    """Grava estado e listas num só commit e envia. Se a main andou, refaz sobre ela só se ninguém mexeu no estado."""
    git = git or (lambda *a: _git(*a, raiz=raiz))
    rel = path.relative_to(raiz).as_posix()

    def gravar():
        path.write_bytes((json.dumps(state, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        arquivos = [rel, *gerar(raiz)]
        git("add", "--", *arquivos)
        git("commit", "-m", "Pinterest escala: registra estado da publicação", "--", *arquivos)

    gravar()
    for _ in range(tentativas):
        try:
            git("push", "origin", "HEAD:main")
            return
        except RuntimeError:
            git("fetch", "origin", "main")
            if git("rev-parse", f"origin/main:{rel}") != git("rev-parse", f"HEAD~1:{rel}"):
                raise RuntimeError("Outro processo alterou o estado do Pinterest; automação pausada.")
            # Listas são geradas: em vez de rebase (conflito certo), alinha com a main e gera de novo.
            git("reset", "--hard", "origin/main")
            gravar()
    raise RuntimeError("Não foi possível enviar o estado do Pinterest.")


def _dia(texto):
    try:
        quando = datetime.fromisoformat(texto)
    except (TypeError, ValueError):
        return None
    if quando.tzinfo is None:
        quando = quando.replace(tzinfo=timezone.utc)
    return quando.astimezone(BRASILIA).date()


def confere_lista(url, item_id):
    """A lista publicada no site precisa já mostrar o cartão do achado antes do pin."""
    req = Request(url, headers={"User-Agent": "MiraDesconto-Pins/1.0"})
    with urlopen(req, timeout=25) as resp:
        body = resp.read(3_000_001).decode("utf-8", "replace")
    if f'id="p-shopee-{item_id}"' not in body:
        raise RuntimeError(f"Lista no ar ainda não mostra o achado {item_id}.")


def _textos(item):
    titulo = " ".join(x for x in (item["linha1"], item["linha2"]) if x)
    legenda = f"{titulo}: achado da Shopee com {vendas_txt(item['sales'])}. Veja este e outros achados na lista do MiraDesconto" if item.get("destino") else f"{titulo}: achado da Shopee com {vendas_txt(item['sales'])}. Veja detalhes e condições no anúncio"
    return titulo[:100], affiliate_description(legenda)


def run(rows, state, token, gemini_key, publish=False, save=None, baixar=baixar_foto, render_fn=render,
        revisar_fn=revisar, agora=None, limite_dia=LIMITE_DIA, api=ApiPinterest, saida_dir=SAIDA,
        destinos=None, check_live=confere_lista):
    if state.get("schemaVersion") != 1 or not isinstance(state.get("posts"), dict):
        raise ValueError("Estado inválido.")
    posts = state["posts"]
    if any(p.get("status") == "uncertain" for p in posts.values()):
        raise RuntimeError("Envio incerto pendente: conferir o Pinterest antes de continuar (ver README).")
    agora = agora or datetime.now(timezone.utc)
    hoje = agora.astimezone(BRASILIA).date()
    publicados_hoje = sum(1 for p in posts.values() if p.get("status") == "published" and _dia(p.get("at")) == hoje)
    if publish and publicados_hoje >= limite_dia:
        return {"publicado": None, "motivo": f"limite de {limite_dia} pins hoje atingido"}

    alterado = False

    def marcar(chave, valor, gravar=False):
        # Registros ficam em memória e vão juntos na próxima gravação (menos pushes disputando a main).
        nonlocal alterado
        if publish:
            posts[chave] = {**valor, "at": agora.isoformat()}
            alterado = True
            if gravar:
                save(state)
                alterado = False

    previas = []
    existentes = api.existing_pins(token) if publish else {}
    limite = TENTATIVAS_POR_EXECUCAO if publish else TENTATIVAS_POR_EXECUCAO + PREVIAS
    for item in candidatos(rows, usados=set(posts), destinos=destinos)[:limite]:
        chave, afiliado = item["item_id"], item["affiliate_url"]
        link = item.get("destino") or afiliado
        extra = {"affiliate": afiliado} if link != afiliado else {}
        repetido = next((existentes[normalize(x)] for x in (link, afiliado) if normalize(x) in existentes), None)
        if repetido:
            marcar(chave, {"status": "existing", "pinId": repetido, "link": link, **extra})
            continue
        if item.get("destino"):
            try:
                check_live(link, chave)
            except Exception as erro:  # página ainda não publicada: tenta numa próxima execução
                print(f"ADIADO {chave}: {erro}")
                continue
        try:
            foto = baixar(item["image_url"])
        except Exception:
            foto = b""
        if not imagem_ok(foto):
            marcar(chave, {"status": "imagem_ruim", "link": link})
            continue
        item["linha1"], item["linha2"], item["subtitulo"] = titulo_curto(item["title"], gemini_key)
        try:
            titulo, descricao = _textos(item)
            if any(tem_termo_comercial(x) for x in (item["linha1"], item["linha2"], item["subtitulo"], titulo)):
                raise ValueError("Termo comercial no título.")
            arquivo = render_fn(item, foto, Path(saida_dir) / f"pin-{chave}.png")
            png = Path(arquivo).read_bytes()
        except Exception as erro:  # qualquer falha da arte reprova este item e segue (não trava a fila)
            marcar(chave, {"status": "reprovado", "link": link, "motivos": [f"{type(erro).__name__}: {erro}"[:200]]})
            print(f"REPROVADO {chave}: {erro}")
            continue
        revisao = revisar_fn(gemini_key, png, item["title"])
        if revisao.get("indisponivel"):
            raise RuntimeError("Revisão do Gemini indisponível (chave, cota ou rede); nada foi registrado.")
        if revisao.get("aprovado") is not True:
            marcar(chave, {"status": "reprovado", "link": link, "motivos": revisao.get("motivos", [])})
            print(f"REPROVADO {chave}: {'; '.join(revisao.get('motivos', []))}")
            continue
        if not publish:
            previas.append(chave)
            print(f"PRÉVIA {chave}: {arquivo}")
            if len(previas) >= PREVIAS:
                break
            continue
        board = api.find_board(token, PASTA)
        sha = hashlib.sha256(png).hexdigest()
        marcar(chave, {"status": "uncertain", "link": link, **extra, "sha256": sha}, gravar=True)  # antes do POST
        try:
            criado = api.request(token, "/pins", {
                "board_id": board, "title": titulo, "description": descricao, "link": link,
                "alt_text": f"{titulo} — divulgação de afiliado MiraDesconto",
                "media_source": {"source_type": "image_base64", "content_type": "image/png",
                                 "data": base64.b64encode(png).decode("ascii")}})
        except PinterestHTTPError as erro:
            # 4xx (ex.: 429, limite de uso) é recusa: o pin não foi criado. Apaga o registro incerto
            # para a próxima execução tentar de novo, em vez de travar a automação.
            if 400 <= erro.code < 500 and erro.code != 408:
                posts.pop(chave, None)
                save(state)
                raise RuntimeError(f"Pinterest recusou o pin (HTTP {erro.code}); nada foi publicado. "
                                   "A próxima execução tenta de novo.") from None
            raise
        pin_id = str(criado.get("id", "")) if isinstance(criado, dict) else ""
        if not pin_id.isdigit():
            raise RuntimeError("Resposta incerta: verificar Pinterest antes de repetir.")
        conferido = api.request(token, "/pins/" + pin_id)
        if normalize(conferido.get("link", "")) != normalize(link) or str(conferido.get("board_id")) != str(board):
            raise RuntimeError("Pin criado, mas destino não confirmado; automação pausada.")
        marcar(chave, {"status": "published", "pinId": pin_id, "link": link, **extra, "sha256": sha}, gravar=True)
        print(f"PUBLICADO {chave}: https://www.pinterest.com/pin/{pin_id}/")
        return {"publicado": chave, "motivo": "ok"}
    if publish and alterado:
        save(state)
    if not publish:
        return {"publicado": None, "motivo": "prévia", "previas": previas}
    return {"publicado": None, "motivo": "nenhum candidato aprovado nesta execução"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    if args.publish and (os.getenv("GITHUB_ACTIONS") != "true" or os.getenv("GITHUB_REF") != "refs/heads/main"
                         or os.getenv("MIRA_PINTEREST_ESCALA_ENABLED") != "true"):
        raise RuntimeError("Publicação restrita ao workflow na main com MIRA_PINTEREST_ESCALA_ENABLED=true.")
    resultado = run(json.loads(DADOS.read_text(encoding="utf-8")), json.loads(STATE.read_text(encoding="utf-8")),
                    os.getenv("PINTEREST_ACCESS_TOKEN", "").strip(), os.getenv("GEMINI_API_KEY", "").strip() or None,
                    publish=args.publish, save=salvar_estado,
                    destinos=json.loads(DESTINOS.read_text(encoding="utf-8")))
    print(json.dumps(resultado, ensure_ascii=False))


if __name__ == "__main__":
    main()
