"""Ranking comercial dos achadinhos da Shopee.

Critério editorial v4 (blog/PROMPT-EDITORIAL.md): demanda 25, preço 25, comissão 20,
reputação 15 e conversão real 15. Dado ausente vale zero; nada é estimado.

O repositório é público: comissão e conversões entram só na conta e nunca são gravadas
nem impressas. O site recebe a nota final, a avaliação pública e o link com sub_id.

    python integracoes/shopee/ranking.py --coletar saida.json   (exige SHOPEE_APP_ID/SECRET)
    python integracoes/shopee/ranking.py --aplicar saida.json   (grava em _data/)
    python integracoes/shopee/ranking.py --inicial              (só dados já publicados)
"""
import argparse
import json
import math
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent))
from afiliados import ApiError, Shopee, brl, quoted, short_link  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PUBLICADOS = ROOT / "_data/shopee_gamer_publicados.json"
RANKING = ROOT / "_data/shopee_ranking.json"
PESOS = {"demanda": 25, "preco": 25, "comissao": 20, "reputacao": 15, "conversao": 15}
CAMPOS = ("itemId shopId priceMin priceMax sales ratingStar commissionRate commission "
          "shopType periodEndTime")
VALIDADE_H = 36
DIAS_CONVERSAO = 60
DESTAQUES = 12


def numero(valor):
    try:
        n = float(valor)
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) and n >= 0 else None


def entre(valor, baixo=0.0, alto=1.0):
    return max(baixo, min(alto, valor))


def pontos(dados, mediana_preco):
    """Pontos por critério. `dados`: preco, vendas, avaliacao, comissao_rs, oficial, conversoes, idade_h."""
    preco, vendas = numero(dados.get("preco")), numero(dados.get("vendas"))
    avaliacao, comissao = numero(dados.get("avaliacao")), numero(dados.get("comissao_rs"))
    conversoes = numero(dados.get("conversoes"))
    partes = dict.fromkeys(PESOS, 0.0)
    if vendas:
        partes["demanda"] = PESOS["demanda"] * entre(math.log10(vendas + 1) / 4)  # 10 mil vendas = máximo
    if preco and mediana_preco:
        # Metade da mediana do grupo = máximo; 50% acima dela = zero.
        partes["preco"] = PESOS["preco"] * entre(1.5 - preco / mediana_preco)
    if comissao:
        partes["comissao"] = PESOS["comissao"] * entre(math.sqrt(comissao / 15))  # R$ 15 por venda = máximo
    if avaliacao:
        partes["reputacao"] = 12 * entre((avaliacao - 4) / 1) + (3 if dados.get("oficial") else 0)
    if conversoes:
        partes["conversao"] = PESOS["conversao"] * entre(conversoes / 3)
    return partes


def nota(dados, mediana_preco):
    total = sum(pontos(dados, mediana_preco).values())
    idade = numero(dados.get("idade_h"))
    if idade is None or idade > VALIDADE_H:
        total *= 0.5  # preço vencido perde metade da nota
    return round(total)


def medianas(linhas):
    grupos = {}
    for linha in linhas:
        preco = numero(linha.get("price_min_brl"))
        if preco:
            grupos.setdefault(linha.get("keyword"), []).append(preco)
    return {k: median(v) for k, v in grupos.items() if len(v) >= 3}


def idade_h(texto, agora):
    try:
        return (agora - datetime.fromisoformat(texto)).total_seconds() / 3600
    except (TypeError, ValueError):
        return None


def sub_id(texto):
    return re.sub(r"[^a-z0-9]", "", str(texto or "").lower())[:30]


def conversoes_por_item(api, agora):
    """Itens vendidos por anúncio, sem pedidos cancelados. None quando o relatório falha."""
    contagem, cursor = {}, None
    campos = "nodes { orders { orderStatus items { itemId qty } } } pageInfo { hasNextPage scrollId }"
    for _ in range(20):
        extra = {"scrollId": quoted(cursor)} if cursor else {}
        pagina = api.call("conversionReport", campos, limit=500,
                          purchaseTimeStart=agora - DIAS_CONVERSAO * 86400, purchaseTimeEnd=agora, **extra)
        for no in pagina.get("nodes") or []:
            for pedido in no.get("orders") or []:
                if pedido.get("orderStatus") == "CANCELLED":
                    continue
                for item in pedido.get("items") or []:
                    chave = str(item.get("itemId"))
                    contagem[chave] = contagem.get(chave, 0) + int(item.get("qty") or 0)
        info = pagina.get("pageInfo") or {}
        if not info.get("hasNextPage") or not info.get("scrollId") or info["scrollId"] == cursor:
            break
        cursor = info["scrollId"]
    return contagem


def coletar(api, linhas, links_prontos, pausa=0.25):
    agora = datetime.now(timezone.utc).replace(microsecond=0)
    try:
        conversoes = conversoes_por_item(api, int(agora.timestamp()))
        print("Relatório de conversão: ok", flush=True)
    except (ApiError, TypeError, ValueError) as erro:
        conversoes = None
        print(f"Relatório de conversão: {type(erro).__name__}; critério sem pontos", flush=True)
    vistos, falhas, sem_link = {}, 0, 0
    for linha in linhas:
        item, loja = str(linha["item_id"]), str(linha["shop_id"])
        time.sleep(pausa)
        try:
            nos = api.call("productOfferV2", f"nodes {{ {CAMPOS} }}", itemId=int(item), shopId=int(loja),
                           limit=1).get("nodes") or []
        except ApiError:
            falhas += 1
            continue
        no = next((n for n in nos if (str(n.get("itemId")), str(n.get("shopId"))) == (item, loja)), None)
        baixo, alto = brl(no.get("priceMin")) if no else None, brl(no.get("priceMax")) if no else None
        if not baixo or not alto or float(baixo) > float(alto):
            falhas += 1
            continue
        comissao = numero(no.get("commission"))
        if comissao is None and numero(no.get("commissionRate")) is not None:
            comissao = numero(no.get("commissionRate")) * float(baixo)
        vistos[item] = {
            "price_min_brl": baixo, "price_max_brl": alto, "checked_at": agora.isoformat(),
            "sales": int(numero(no.get("sales")) or 0), "avaliacao": numero(no.get("ratingStar")) or None,  # zero = ainda sem avaliações
            "oficial": 1 in (no.get("shopType") or []), "_comissao": comissao,
            "_conversoes": None if conversoes is None else conversoes.get(item, 0),
            "link_site": links_prontos.get(item),
        }
        if not vistos[item]["link_site"]:
            url = f"https://shopee.com.br/product/{loja}/{item}"
            try:
                vistos[item]["link_site"] = short_link(api.call(
                    "generateShortLink", "shortLink", mutation=True,
                    input=f'{{originUrl: {quoted(url)}, subIds: ["site", {quoted(sub_id(linha["keyword"]))}]}}'))
            except ApiError:
                sem_link += 1
    if not vistos:
        raise ApiError("nenhum anúncio confirmado; ranking anterior preservado")
    atualizadas = [{**l, **{k: v for k, v in vistos.get(str(l["item_id"]), {}).items() if k.startswith("price")}}
                   for l in linhas]
    meio = medianas(atualizadas)
    for linha in linhas:
        dado = vistos.get(str(linha["item_id"]))
        if dado:
            dado["nota"] = nota({"preco": dado["price_min_brl"], "vendas": dado["sales"],
                                 "avaliacao": dado["avaliacao"], "comissao_rs": dado.pop("_comissao"),
                                 "oficial": dado["oficial"], "conversoes": dado.pop("_conversoes"),
                                 "idade_h": 0}, meio.get(linha["keyword"]))
    print(f"{len(vistos)} de {len(linhas)} anúncios confirmados; {falhas} sem confirmação; "
          f"{sem_link} sem link com sub_id.", flush=True)
    return {"atualizado_em": agora.isoformat(), "itens": vistos}


def montar(linhas, coleta, anterior, agora):
    """Devolve (linhas com preço novo, ranking público)."""
    itens, novas = {}, []
    meio = medianas(linhas)
    antigos = (anterior or {}).get("itens") or {}
    for linha in linhas:
        linha, item = dict(linha), str(linha["item_id"])
        dado = coleta["itens"].get(item)
        if dado:
            for campo in ("price_min_brl", "price_max_brl", "checked_at"):
                linha[campo] = dado[campo]
            if dado["sales"]:
                linha["sales"] = dado["sales"]
            publico = {"nota": dado["nota"], "avaliacao": dado["avaliacao"], "oficial": dado["oficial"],
                       "link_site": dado["link_site"]}
        else:
            velho = antigos.get(item) or {}
            publico = {"nota": nota({"preco": linha.get("price_min_brl"), "vendas": linha.get("sales"),
                                     "avaliacao": velho.get("avaliacao"), "oficial": velho.get("oficial"),
                                     "idade_h": idade_h(linha.get("checked_at"), agora)},
                                    meio.get(linha["keyword"])),
                       "avaliacao": velho.get("avaliacao"), "oficial": velho.get("oficial"),
                       "link_site": velho.get("link_site")}
        itens[item] = {k: v for k, v in publico.items() if v is not None and v is not False}
        novas.append(linha)
    ordenadas = sorted(novas, key=lambda l: (-itens[str(l["item_id"])]["nota"], -(l.get("sales") or 0),
                                             str(l["item_id"])))
    ordem, destaques = {}, []
    for linha in ordenadas:
        ordem.setdefault(linha["keyword"], []).append(str(linha["item_id"]))
    lideres = {ids[0] for ids in ordem.values()}
    for linha in ordenadas:
        fresco = (idade_h(linha.get("checked_at"), agora) or 9999) <= VALIDADE_H
        if str(linha["item_id"]) in lideres and fresco and len(destaques) < DESTAQUES:
            destaques.append(str(linha["item_id"]))
    return novas, {"atualizado_em": coleta.get("atualizado_em"), "pesos": PESOS,
                   "destaques": destaques, "ordem": ordem, "itens": itens}


def ler(caminho, padrao=None):
    return json.loads(caminho.read_text(encoding="utf-8")) if caminho.is_file() else padrao


def gravar(caminho, dados):
    caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    modo = parser.add_mutually_exclusive_group(required=True)
    modo.add_argument("--coletar", type=Path)
    modo.add_argument("--aplicar", type=Path)
    modo.add_argument("--inicial", action="store_true")
    args = parser.parse_args()
    linhas, anterior = ler(PUBLICADOS), ler(RANKING, {})
    if args.coletar:
        links = {i: d["link_site"] for i, d in (anterior.get("itens") or {}).items() if d.get("link_site")}
        try:
            api = Shopee(os.getenv("SHOPEE_APP_ID", ""), os.getenv("SHOPEE_APP_SECRET", ""))
            gravar(args.coletar, coletar(api, linhas, links))
        except ApiError as erro:
            print(erro, file=sys.stderr)
            return 1
        return 0
    agora = datetime.now(timezone.utc)
    coleta = {"atualizado_em": agora.replace(microsecond=0).isoformat(), "itens": {}} if args.inicial \
        else ler(args.aplicar)
    novas, ranking = montar(linhas, coleta, anterior, agora)
    if novas != linhas:
        gravar(PUBLICADOS, novas)
    gravar(RANKING, ranking)
    print(f"Ranking com {len(ranking['itens'])} anúncios e {len(ranking['destaques'])} destaques.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
