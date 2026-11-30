"""Arte do pin no padrão MiraDesconto: modelo HTML renderizado em PNG 1000×1500 pelo Chromium."""
import base64
import html
import io
import os
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
MODELO = Path(__file__).with_name("modelo.html")
MARCA = ROOT / "assets/pinterest/marca"
LARGURA, ALTURA = 1000, 1500
MIN_LADO = 700
FORMATOS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}

ICONES = {  # traço branco, 24×24
    "vendas": '<path d="M6 7h12l-1 13H7L6 7z"/><path d="M9 7a3 3 0 0 1 6 0"/>',
    "avaliado": '<path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/>',
    "rotulo": '<path d="M4 4h7l9 9-7 7-9-9V4z"/><circle cx="8" cy="8" r="1.5"/>',
}


def _formato(dados):
    try:
        with Image.open(io.BytesIO(dados)) as im:
            im.verify()
        with Image.open(io.BytesIO(dados)) as im:
            return im.format, im.size
    except Exception:
        return None, (0, 0)


def imagem_ok(dados):
    fmt, (w, h) = _formato(dados)
    return fmt in FORMATOS and w >= MIN_LADO and h >= MIN_LADO


def _data_uri(dados, mime):
    return f"data:{mime};base64," + base64.b64encode(dados).decode("ascii")


def _pilula(texto):
    chave = "vendas" if "vendid" in texto else "avaliado" if "avaliado" in texto else "rotulo"
    icone = (f'<svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" '
             f'stroke-linejoin="round">{ICONES[chave]}</svg>')
    return f'<div class="pilula"><b>{icone}</b><span>{html.escape(texto)}</span></div>'


def montar_html(item, foto):
    fmt, _ = _formato(foto)
    if fmt not in FORMATOS:
        raise ValueError("Foto do produto inválida.")
    trocas = {
        "{{FONTE_500}}": _data_uri((MARCA / "fontes/Poppins-Medium.ttf").read_bytes(), "font/ttf"),
        "{{FONTE_700}}": _data_uri((MARCA / "fontes/Poppins-Bold.ttf").read_bytes(), "font/ttf"),
        "{{FONTE_800}}": _data_uri((MARCA / "fontes/Poppins-ExtraBold.ttf").read_bytes(), "font/ttf"),
        "{{LOGO}}": _data_uri((MARCA / "logo-miradesconto.png").read_bytes(), "image/png"),
        "{{FOTO}}": _data_uri(foto, FORMATOS[fmt]),
        "{{LINHA1}}": html.escape(item.get("linha1", "")),
        "{{LINHA2}}": html.escape(item.get("linha2", "")),
        "{{SUBTITULO}}": html.escape(item.get("subtitulo", "")),
        "{{PILULAS}}": "".join(_pilula(p) for p in item.get("pilulas", [])[:3]),
    }
    texto = MODELO.read_text(encoding="utf-8")
    for chave, valor in trocas.items():
        texto = texto.replace(chave, valor)
    return texto


LARGURA_TITULO = 900


def _abrir(item, foto, canal, acao):
    from playwright.sync_api import sync_playwright

    canal = canal if canal is not None else (os.getenv("PIN_BROWSER_CHANNEL") or None)
    pagina_html = montar_html(item, foto)
    with sync_playwright() as p:
        navegador = p.chromium.launch(channel=canal) if canal else p.chromium.launch()
        try:
            pagina = navegador.new_page(viewport={"width": LARGURA, "height": ALTURA}, device_scale_factor=1)
            pagina.set_content(pagina_html, wait_until="load")
            # Ajusta o título só depois que a Poppins carregou (senão mede com a fonte reserva e corta).
            largura = pagina.evaluate("document.fonts.ready.then(() => window.ajustar())")
            return acao(pagina, largura)
        finally:
            navegador.close()


def medir_titulo(item, foto=None, canal=None):
    foto = foto or _foto_vazia()
    return _abrir(item, foto, canal, lambda pagina, largura: largura)


def _foto_vazia():
    buf = io.BytesIO()
    Image.new("RGB", (MIN_LADO, MIN_LADO), "white").save(buf, "PNG")
    return buf.getvalue()


def render(item, foto, saida, canal=None):
    saida = Path(saida)
    saida.parent.mkdir(parents=True, exist_ok=True)

    def fotografar(pagina, largura):
        if largura > LARGURA_TITULO:
            raise RuntimeError("Título não coube na arte.")
        pagina.screenshot(path=str(saida), type="png")

    _abrir(item, foto, canal, fotografar)
    with Image.open(saida) as im:
        if im.size != (LARGURA, ALTURA):
            raise RuntimeError("Arte com tamanho inesperado.")
    return saida
