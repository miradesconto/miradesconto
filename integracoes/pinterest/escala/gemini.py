"""Gemini: título curto validado contra invenção e revisão visual da arte. Falha fechada."""
import base64
import json
import re
import unicodedata
from urllib.request import Request, urlopen

from escala.candidatos import MAX_L1, MAX_L2, MAX_SUB, tem_termo_comercial, titulo_regra

MODELO = "gemini-3.5-flash-lite"
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODELO}:generateContent"


def gemini_json(api_key, prompt, imagem_png=None, http=urlopen):
    parts = [{"text": prompt}]
    if imagem_png is not None:
        parts.append({"inline_data": {"mime_type": "image/png", "data": base64.b64encode(imagem_png).decode("ascii")}})
    corpo = {"contents": [{"parts": parts}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2}}
    req = Request(URL, data=json.dumps(corpo).encode("utf-8"), method="POST",
                  headers={"x-goog-api-key": api_key, "Content-Type": "application/json"})
    try:
        with http(req, timeout=30) as resp:
            dados = json.load(resp)
        return json.loads(dados["candidates"][0]["content"]["parts"][0]["text"])
    except Exception:
        raise RuntimeError("Gemini indisponível") from None  # sem corpo de erro: pode conter dados da conta


def _palavras(texto):
    sem_acento = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode().lower()
    return re.findall(r"[a-z0-9]+", sem_acento)


def palavras_validas(texto, original):
    permitidas = set(_palavras(original))
    return all(p in permitidas for p in _palavras(texto) if len(p) >= 3)


PROMPT_TITULO = """Você escreve títulos curtos para um pin do Pinterest de um produto da Shopee.
Título original do anúncio: {titulo}
Responda só JSON: {{"linha1": "...", "linha2": "...", "subtitulo": "..."}}.
Regras: use SOMENTE palavras que aparecem no título original (pode reordenar e omitir);
linha1 até {l1} caracteres com o nome do produto; linha2 até {l2} caracteres complementando (pode ser vazia);
subtitulo até {sub} caracteres começando com "Para" ou vazio. Sem preço, desconto, emoji ou palavras como promoção."""


def titulo_curto(titulo, api_key, http=urlopen):
    if not api_key:
        return titulo_regra(titulo)
    try:
        r = gemini_json(api_key, PROMPT_TITULO.format(titulo=titulo, l1=MAX_L1, l2=MAX_L2, sub=MAX_SUB), http=http)
        l1, l2, sub = (str(r.get(k, "") or "").strip() for k in ("linha1", "linha2", "subtitulo"))
    except (RuntimeError, AttributeError):
        return titulo_regra(titulo)
    dentro = l1 and len(l1) <= MAX_L1 and len(l2) <= MAX_L2 and len(sub) <= MAX_SUB
    if dentro and all(palavras_validas(x, titulo) and not tem_termo_comercial(x) for x in (l1, l2, sub)):
        return l1, l2, sub
    return titulo_regra(titulo)


PROMPT_REVISAO = """Você revisa a arte de um pin do Pinterest antes da publicação automática.
Título original do anúncio na Shopee: {titulo}
Reprove (aprovado=false) se QUALQUER item ocorrer: foto do produto borrada, pixelada ou cortada;
texto cortado, sobreposto ou ilegível; produto da foto incompatível com o título original;
qualquer preço, desconto, porcentagem ou promessa de frete escrita na arte; logo distorcido.
Responda só JSON: {{"aprovado": true|false, "motivos": ["..."]}}."""


def revisar(api_key, png, titulo_original, http=urlopen):
    # "indisponivel" separa falha de infraestrutura (sem chave, cota, rede) de uma reprovação de verdade.
    indisponivel = {"aprovado": False, "motivos": ["revisão indisponível"], "indisponivel": True}
    if not api_key:
        return indisponivel
    try:
        r = gemini_json(api_key, PROMPT_REVISAO.format(titulo=titulo_original), imagem_png=png, http=http)
    except RuntimeError:
        return indisponivel
    if not isinstance(r, dict) or not isinstance(r.get("aprovado"), bool):
        return indisponivel  # resposta fora do formato não é uma reprovação da arte
    motivos = r.get("motivos", [])
    motivos = [str(m)[:200] for m in motivos][:5] if isinstance(motivos, list) else []
    return {"aprovado": r["aprovado"] is True, "motivos": motivos, "indisponivel": False}
