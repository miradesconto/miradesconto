"""Publica 1 pin por execução (máx. 5 em 24 h) com os achados mais vendidos da Shopee.

Prévia (padrão): gera a arte do primeiro candidato aprovado em saida/, sem publicar nem salvar estado.
Publicação (--publish): só no workflow da main com MIRA_PINTEREST_ESCALA_ENABLED=true.
"""
import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

if __name__ == "__main__":  # execução direta: torna integracoes/pinterest importável
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import base64  # noqa: E402

from api import pinterest_request  # noqa: E402
from escala.arte import imagem_ok, render  # noqa: E402
from escala.candidatos import candidatos, vendas_txt  # noqa: E402
from escala.gemini import revisar, titulo_curto  # noqa: E402
from fila_automatica import checkpoint, existing_pins, normalize  # noqa: E402
from link_rules import affiliate_description  # noqa: E402
from publicar_lote import find_board  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
DADOS = ROOT / "_data/shopee_gamer_publicados.json"
STATE = ROOT / "integracoes/pinterest/estado_escala.json"
SAIDA = ROOT / "saida"
PASTA = "Ofertas de Tecnologia e Achadinhos | MiraDesconto"
LIMITE_DIA = 5
TENTATIVAS_POR_EXECUCAO = 4
MAX_FOTO = 8 * 1024 * 1024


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


def _quando(texto):
    try:
        return datetime.fromisoformat(texto)
    except (TypeError, ValueError):
        return None


def _textos(item):
    titulo = " ".join(x for x in (item["linha1"], item["linha2"]) if x)
    legenda = f"{titulo}: achado da Shopee com {vendas_txt(item['sales'])}. Veja detalhes e condições no anúncio"
    return titulo[:100], affiliate_description(legenda)


def run(rows, state, token, gemini_key, publish=False, save=None, baixar=baixar_foto, render_fn=render,
        revisar_fn=revisar, agora=None, limite_dia=LIMITE_DIA, api=ApiPinterest, saida_dir=SAIDA):
    if state.get("schemaVersion") != 1 or not isinstance(state.get("posts"), dict):
        raise ValueError("Estado inválido.")
    posts = state["posts"]
    if any(p.get("status") == "uncertain" for p in posts.values()):
        raise RuntimeError("Envio incerto pendente: conferir o Pinterest antes de continuar.")
    agora = agora or datetime.now(timezone.utc)
    recentes = [p for p in posts.values() if p.get("status") == "published"
                and (_quando(p.get("at")) or agora - timedelta(days=2)) > agora - timedelta(hours=24)]
    if publish and len(recentes) >= limite_dia:
        return {"publicado": None, "motivo": f"limite de {limite_dia} pins em 24 h atingido"}

    marcar = (lambda k, v: (posts.__setitem__(k, {**v, "at": agora.isoformat()}), save(state))) if publish else (lambda k, v: None)
    existentes = api.existing_pins(token) if publish else {}
    for item in candidatos(rows, usados=set(posts))[:TENTATIVAS_POR_EXECUCAO]:
        chave, link = item["item_id"], item["affiliate_url"]
        if normalize(link) in existentes:
            marcar(chave, {"status": "existing", "pinId": existentes[normalize(link)], "link": link})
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
            arquivo = render_fn(item, foto, Path(saida_dir) / f"pin-{chave}.png")
        except RuntimeError as erro:  # título que não cabe, tamanho errado: não publica esta arte
            marcar(chave, {"status": "reprovado", "link": link, "motivos": [str(erro)]})
            print(f"REPROVADO {chave}: {erro}")
            continue
        png = Path(arquivo).read_bytes()
        revisao = revisar_fn(gemini_key, png, item["title"])
        if revisao.get("aprovado") is not True:
            marcar(chave, {"status": "reprovado", "link": link, "motivos": revisao.get("motivos", [])})
            print(f"REPROVADO {chave}: {'; '.join(revisao.get('motivos', []))}")
            continue
        if not publish:
            print(f"PRÉVIA {chave}: {arquivo}")
            return {"publicado": None, "motivo": "prévia", "previa": chave}
        titulo, descricao = _textos(item)
        board = api.find_board(token, PASTA)
        sha = hashlib.sha256(png).hexdigest()
        marcar(chave, {"status": "uncertain", "link": link, "sha256": sha})  # persistir antes do POST
        criado = api.request(token, "/pins", {
            "board_id": board, "title": titulo, "description": descricao, "link": link,
            "alt_text": f"{titulo} — divulgação de afiliado MiraDesconto",
            "media_source": {"source_type": "image_base64", "content_type": "image/png",
                             "data": base64.b64encode(png).decode("ascii")}})
        pin_id = str(criado.get("id", "")) if isinstance(criado, dict) else ""
        if not pin_id.isdigit():
            raise RuntimeError("Resposta incerta: verificar Pinterest antes de repetir.")
        conferido = api.request(token, "/pins/" + pin_id)
        if normalize(conferido.get("link", "")) != normalize(link) or str(conferido.get("board_id")) != str(board):
            raise RuntimeError("Pin criado, mas destino não confirmado; automação pausada.")
        marcar(chave, {"status": "published", "pinId": pin_id, "link": link, "sha256": sha})
        print(f"PUBLICADO {chave}: https://www.pinterest.com/pin/{pin_id}/")
        return {"publicado": chave, "motivo": "ok"}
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
                    publish=args.publish, save=lambda s: checkpoint(s, path=STATE, persist_git=True))
    print(json.dumps(resultado, ensure_ascii=False))


if __name__ == "__main__":
    main()
