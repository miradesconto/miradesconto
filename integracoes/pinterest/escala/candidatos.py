"""Seleção dos achados mais vendidos da Shopee e textos curtos para os pins."""
import re
from urllib.parse import urlsplit

from fila_afiliados import validate_affiliate

MIN_VENDAS = 500
MAX_L1, MAX_L2, MAX_SUB = 22, 22, 40
IMAGEM_HOST = "cf.shopee.com.br"

ROTULOS = {
    "Decoração de setup": ("boneco gamer", "prateleira decorativa", "nicho parede", "fita led usb", "luminaria monitor"),
    "Organização": ("organizador de cabos", "painel perfurado organizador", "suporte headset", "suporte celular mesa",
                    "suporte notebook", "suporte para monitor"),
    "Periféricos": ("mousepad gamer", "apoio de pulso", "mouse gamer sem fio", "teclado mecanico switch red",
                    "headset gamer", "microfone usb", "hub usb", "leitor cartao usb", "kit limpeza teclado",
                    "power bank usb c"),
    "Cozinha": ("organizador de cozinha", "potes hermeticos", "utensilios silicone", "garrafa termica"),
    "Casa": ("organizador guarda roupa", "escova limpeza"),
    "Pets": ("comedouro pet", "brinquedo pet"),
    "Moda": ("bolsa feminina", "acessorios cabelo"),
    "Viagem": ("necessaire viagem", "organizador viagem"),
    "Papelaria": ("material escolar",),
    "Para o carro": ("acessorios carro",),
    "Games": ("controle dualsense", "controle xbox series", "console playstation 5", "console xbox series"),
}
# Termos comerciais nunca vão para a arte nem para o título do pin (preço muda; o pin dura meses).
_TERMOS = (r"promo[cç][aã]o|promo[cç][oõ]es|atualizar|ofertas?|frete|gr[aá]tis|envio imediato|pronta entrega|original|"
           r"lan[cç]amento|descontos?|off|cupom|cupons|estoque|black\s*friday|liquida[cç][aã]o|queima|baratos?|"
           r"menor\s+pre[cç]o|[uú]ltimas(?:\s+unidades)?|imperd[ií]vel|pre[cç]o")
COMERCIAL = re.compile(r"r\$|\$\s*\d|\d\s*%|%|\b(?:" + _TERMOS + r")\b", re.I)
PROMO = re.compile(r"r\$\s*[\d.,]*|\$\s*[\d.,]+|-?\d+(?:[.,]\d+)?\s*%|\b(?:" + _TERMOS + r")\b\s*!*", re.I)
MARCAS = {"jbl", "amd", "aoc", "hp", "lg", "tcl", "qcy", "msi", "xxl", "xl", "dji", "asus", "acer", "nvidia"}
UNIDADES = {"cm", "mm", "m", "kg", "g", "ml", "l", "mah", "w", "v", "pol"}
SIGLAS = {"usb", "led", "rgb", "hd", "ssd", "tws", "hdmi", "nvme", "pc", "tv", "lcd", "argb", "anc", "ram",
          "cpu", "gpu", "rtx", "gtx", "abs", "mdf", "ps4", "ps5", "4k", "8k", "fhd", "uhd", "vga", "usb-c"}
MINUSCULAS = {"de", "da", "do", "das", "dos", "e", "para", "com", "em", "a", "o", "no", "na", "sem", "por"}
CONECTOR = re.compile(r"\s+(?:para|com)\s+|\s*[|,–]\s*|\s+-\s+", re.I)


def vendas_txt(sales):
    if sales >= 1000:
        return f"+{sales // 1000} mil vendidos"
    if sales >= 100:
        return f"+{sales // 100 * 100} vendidos"
    return ""


def rotulo(keyword):
    for nome, chaves in ROTULOS.items():
        if keyword in chaves:
            return nome
    return "Achado Shopee"


def tem_termo_comercial(texto):
    return bool(COMERCIAL.search(str(texto or "")))


def _caixa(palavra, primeira):
    baixa = palavra.lower()
    if baixa in SIGLAS or baixa in MARCAS or re.fullmatch(r"\d+[a-z]", palavra, re.I):  # 3D, 4K, JBL
        return palavra.upper()
    numero = re.fullmatch(r"(\d+)([a-z]+)", baixa)
    if numero:  # 4cm continua 4cm; 520bt vira 520BT; 144hz vira 144Hz
        sufixo = numero.group(2)
        return numero.group(1) + (sufixo if sufixo in UNIDADES else "Hz" if sufixo == "hz" else sufixo.upper())
    if any(c.isupper() for c in palavra[1:]) and palavra != palavra.upper():
        return palavra  # caixa mista da própria marca (iPhone, PlayStation)
    if not primeira and palavra.lower() in MINUSCULAS:
        return palavra.lower()
    return palavra[:1].upper() + palavra[1:].lower()


def _limpar(titulo):
    texto = PROMO.sub(" ", str(titulo or ""))
    texto = re.sub(r"[^\w\s|,–\-/.+]", " ", texto)  # tira emoji e símbolos decorativos
    palavras = texto.split()
    return " ".join(_caixa(p, i == 0) for i, p in enumerate(palavras))


def _encher(palavras, limite):
    linha, resto = "", list(palavras)
    while resto:
        candidato = (linha + " " + resto[0]).strip()
        if len(candidato) > limite:
            break
        linha = candidato
        resto.pop(0)
    if not linha and resto:  # palavra única maior que o limite
        linha = resto.pop(0)[:limite]
    partes = linha.split()
    while len(partes) > 1 and partes[-1].lower() in MINUSCULAS:  # não terminar em "de", "e"...
        resto.insert(0, partes.pop())
    return " ".join(partes), resto


def titulo_regra(titulo):
    limpo = _limpar(titulo)
    corte = CONECTOR.search(limpo)
    nucleo = limpo[:corte.start()].strip() if corte and corte.start() > 0 else limpo
    sub = ""
    para = re.search(r"\bpara\s+(.+)", limpo[len(nucleo):], re.I)
    if para:
        sub_palavras = re.sub(r"[|,–]", " ", "Para " + para.group(1)).split()
        sub, _ = _encher(sub_palavras, MAX_SUB)
    l1, resto = _encher(nucleo.split(), MAX_L1)
    l2, _ = _encher(resto, MAX_L2)
    return (l1 or "Achado Shopee"), l2, sub


def _host(url):
    try:
        return urlsplit(url).hostname
    except (ValueError, AttributeError):
        return None


def candidatos(rows, usados, destinos=None):
    """Com `destinos` (docs/pinterest-listas.json), só entra quem está numa lista do site."""
    saida = []
    for row in rows:
        destino = None
        if destinos is not None:
            destino = destinos.get(f"shopee-{row.get('item_id')}")
            if not destino:
                continue
        sales = row.get("sales")
        if not isinstance(sales, int) or isinstance(sales, bool) or sales < MIN_VENDAS:
            continue
        if str(row.get("item_id")) in usados or _host(row.get("image_url")) != IMAGEM_HOST:
            continue
        try:
            validate_affiliate(row.get("affiliate_url"), "shopee")
        except ValueError:
            continue
        l1, l2, sub = titulo_regra(row.get("title"))
        pilulas = [p for p in (vendas_txt(sales), "Bem avaliado na Shopee", rotulo(row.get("keyword"))) if p]
        if destino:
            row = {**row, "destino": destino["url"], "lista": destino["slug"]}
        saida.append({**row, "item_id": str(row["item_id"]), "linha1": l1, "linha2": l2,
                      "subtitulo": sub, "pilulas": pilulas})
    return sorted(saida, key=lambda x: x["sales"], reverse=True)
