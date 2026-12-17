"""Reconfere na API da Shopee o preço dos achados que estão nas listas do site.

Roda a cada 6 horas (shopee-precos-listas.yml) para que o preço das listas fique
dentro da janela de 24 horas. Só mexe em preço e data de conferência; vendas,
título e foto continuam vindo da coleta diária.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from afiliados import ApiError, Shopee, verified_product  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DADOS = ROOT / '_data/shopee_gamer_publicados.json'
LISTAS = ROOT / '_data/listas_site.json'
NAO_ENCONTRADO = 'oferta não retornada'


def refresh(rows, listed_ids, api, now, pause=0.5, limit=250):
    """Devolve (linhas novas, resumo). Sai com erro, sem gravar nada, se nenhuma consulta funcionar."""
    alvos = [r for r in rows if f"shopee-{r.get('item_id')}" in listed_ids]
    alvos.sort(key=lambda r: (str(r.get('checked_at') or ''), str(r['item_id'])))
    alvos = alvos[:limit]
    novos, nao_encontrados, erros = {}, [], []
    for index, row in enumerate(alvos):
        if index and pause:
            time.sleep(pause)
        try:
            produto = verified_product(api, row['shop_id'], row['item_id'])
        except ApiError as erro:
            (nao_encontrados if str(erro).startswith(NAO_ENCONTRADO) else erros).append(str(row['item_id']))
            continue
        novos[str(row['item_id'])] = {'price_min_brl': produto['price_min_brl'],
                                      'price_max_brl': produto['price_max_brl'],
                                      'checked_at': now.isoformat()}
    if alvos and len(erros) == len(alvos):
        raise SystemExit(f'API da Shopee falhou em todas as {len(alvos)} consultas; nada foi gravado.')
    return aplicar(rows, novos), {'consultados': len(alvos), 'atualizados': len(novos),
                                  'nao_encontrados': nao_encontrados, 'erros': erros, 'novos': novos}


def aplicar(rows, novos):
    """Põe os preços reconferidos nas linhas, pelo item_id (serve também para refazer sobre uma main mais nova)."""
    return [{**r, **novos[str(r.get('item_id'))]} if str(r.get('item_id')) in novos else r for r in rows]


def gravar(rows):
    DADOS.write_bytes((json.dumps(rows, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--novos', help='arquivo onde guardar os preços reconferidos')
    parser.add_argument('--aplicar', help='reaplica preços guardados com --novos, sem consultar a API')
    args = parser.parse_args()
    rows = json.loads(DADOS.read_text(encoding='utf-8'))
    if args.aplicar:
        gravar(aplicar(rows, json.loads(Path(args.aplicar).read_text(encoding='utf-8'))))
        return
    listas = json.loads(LISTAS.read_text(encoding='utf-8'))
    ids = {item['id'] for lista in listas.values() for item in lista['items'] if not item.get('missing')}
    api = Shopee(os.getenv('SHOPEE_APP_ID', ''), os.getenv('SHOPEE_APP_SECRET', ''))
    saida, resumo = refresh(rows, ids, api, datetime.now(timezone.utc).replace(microsecond=0))
    gravar(saida)
    if args.novos:
        Path(args.novos).write_text(json.dumps(resumo['novos'], ensure_ascii=False), encoding='utf-8')
    print(json.dumps({k: v for k, v in resumo.items() if k != 'novos'}, ensure_ascii=False))


if __name__ == '__main__':
    main()
