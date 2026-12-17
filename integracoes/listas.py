"""Gera as listas temáticas (destino dos pins) a partir da Shopee e das ofertas do Mercado Livre.

Sem relógio: a ordem usa só os dados, para o CI conferir a geração com --check.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'integracoes'))
import catalogo  # noqa: E402
import oferta_dados  # noqa: E402

LIMIT = 24
MIN_ITEMS = 3
SITE = 'https://miradesconto.com.br'
LIST_LINK = re.compile(r'/lista/([a-z0-9-]+)/')
PINNED_STATUS = {'published', 'existing', 'uncertain'}
TAGS = re.compile(r'[<>]')
PRIVATE = ('sales', 'rank')


def _price(value):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return number if number > 0 else None


def shopee_item(row: dict) -> dict | None:
    item_id = str(row.get('item_id') or '')
    if not item_id or not row.get('title') or not row.get('image_url') or not row.get('affiliate_url'):
        return None
    item = {'id': 'shopee-' + item_id, 'itemId': item_id, 'shortName': TAGS.sub('', oferta_dados.short_name(row['title'])),
            'store': 'Shopee', 'affiliateUrl': row['affiliate_url'], 'imageUrl': row['image_url'],
            'sales': row.get('sales') if isinstance(row.get('sales'), int) else 0}
    low, high = _price(row.get('price_min_brl')), _price(row.get('price_max_brl'))
    checked = row.get('checked_at')
    if low and high and low <= high and checked:
        try:
            checked_text = oferta_dados.checked_text(checked)
        except ValueError:
            return item
        text = oferta_dados.brl(float(low))
        item.update(price=float(low), priceText=text if low == high else 'a partir de ' + text,
                    priceCheckedAt=checked, priceCheckedText=checked_text)
    return item


def ml_item(offer: dict) -> dict | None:
    if offer.get('availability') != 'available':
        return None
    item = {'id': offer['id'], 'shortName': TAGS.sub('', offer.get('shortName') or offer['name']), 'store': offer.get('store') or 'Mercado Livre',
            'affiliateUrl': offer['affiliateUrl'], 'imageUrl': offer.get('imageUrl'), 'detailUrl': offer.get('landingUrl'),
            'rank': offer.get('rank') if isinstance(offer.get('rank'), int) else 10 ** 6}
    if offer.get('priceVerified') and offer.get('priceText'):
        item.update(price=offer['price'], priceText=offer['priceText'], priceCheckedAt=offer['priceCheckedAt'],
                    priceCheckedText=offer['priceCheckedText'])
    return item


def pinned_items(state: dict) -> dict[str, str]:
    pinned = {}
    for key, post in sorted((state or {}).get('posts', {}).items()):
        match = LIST_LINK.search(str(post.get('link') or ''))
        if post.get('status') in PINNED_STATUS and match:
            pinned[str(key)] = match.group(1)
    return pinned


def _order(item):
    day = 0
    if 'price' in item:  # dia de Brasília, como as datas mostradas no site
        day = int(datetime.fromisoformat(item['priceCheckedAt']).astimezone(oferta_dados.BRASILIA).strftime('%Y%m%d'))
    tie = -item['sales'] if 'sales' in item else item.get('rank', 10 ** 6)
    return (0 if 'price' in item else 1, -day, tie, item['id'])


def build_lists(definitions: list, shopee_rows: list, offers: dict, pinned: dict) -> list[dict]:
    pinned = {str(k): v for k, v in pinned.items()}
    slugs = [d['slug'] for d in definitions]
    pools = {slug: [] for slug in slugs}
    pinned_pool = {slug: [] for slug in slugs}
    seen = set()
    for row in shopee_rows:
        item = shopee_item(row)
        if not item or item['id'] in seen:
            continue
        target = pinned.get(item['itemId'])
        if target not in pools:
            target = next((d['slug'] for d in definitions if row.get('keyword') in d['shopeeKeywords']), None)
            if not target:
                continue
            pools[target].append(item)
        else:
            pinned_pool[target].append(item)
        seen.add(item['id'])
    for offer in offers.values():
        item = ml_item(offer)
        target = next((d['slug'] for d in definitions if offer.get('category') in d['mlCategories']), None)
        if item and target and item['id'] not in seen:
            pools[target].append(item)
            seen.add(item['id'])
    for item_id, slug in sorted(pinned.items()):
        if 'shopee-' + item_id not in seen and slug in pools:
            pinned_pool[slug].append({'id': 'shopee-' + item_id, 'itemId': item_id, 'shortName': 'Achado da Shopee',
                                      'store': 'Shopee', 'missing': True})
    result = []
    for definition in definitions:
        slug = definition['slug']
        fixed = sorted(pinned_pool[slug], key=_order)
        # Os fixados ocupam vagas do limite: o item já estava entre os 24 quando virou pin,
        # então registrar o pin não muda a lista gerada (o CI confere a geração com --check).
        kept = [i for i in fixed if not i.get('missing')]
        free = sorted(pools[slug], key=_order)[:max(LIMIT - len(kept), 0)]
        items = sorted(free + kept, key=_order)
        items += [i for i in fixed if i.get('missing')]
        result.append({**definition, 'items': items, 'count': len(items), 'thin': len(items) < MIN_ITEMS})
    return result


def list_url(slug: str, item_id: str) -> str:
    query = urlencode({'item': item_id, 'utm_source': 'pinterest', 'utm_medium': 'organic_social',
                       'utm_campaign': 'lista', 'utm_content': item_id})
    return f'{SITE}/lista/{slug}/?{query}#p-{item_id}'


def destinations(lists: list) -> dict:
    rows = {}
    for lst in lists:
        for item in lst['items']:
            if item['id'].startswith('shopee-') and not item.get('missing'):
                rows[item['id']] = {'slug': lst['slug'], 'url': list_url(lst['slug'], item['id'])}
    return dict(sorted(rows.items()))


def unlisted_keywords(definitions: list, shopee_rows: list) -> list[str]:
    known = {k for d in definitions for k in d['shopeeKeywords']}
    return sorted({r.get('keyword') for r in shopee_rows if r.get('keyword') and r.get('keyword') not in known})


def _public(lst):
    items = [{k: v for k, v in item.items() if k not in PRIVATE} for item in lst['items']]
    return {**lst, 'items': items}


def render(root: Path = ROOT) -> dict[str, str]:
    definitions = catalogo.read_json(root / 'dados/listas.json')['lists']
    shopee = catalogo.read_json(root / '_data/shopee_gamer_publicados.json')
    ranking_file = root / '_data/shopee_ranking.json'
    ranking = catalogo.read_json(ranking_file).get('itens', {}) if ranking_file.exists() else {}
    # Link oficial com sub_id "site": permite saber, no relatório da Shopee, que a venda veio daqui.
    shopee = [{**row, 'affiliate_url': ranking.get(str(row.get('item_id')), {}).get('link_site') or row.get('affiliate_url')}
              for row in shopee]
    offers = catalogo.read_json(root / '_data/ofertas_site.json')
    state_file = root / 'integracoes/pinterest/estado_escala.json'
    state = catalogo.read_json(state_file) if state_file.exists() else {}
    lists = build_lists(definitions, shopee, offers, pinned_items(state))
    files = {'_data/listas_site.json': catalogo.dumps({l['slug']: _public(l) for l in lists}, pretty=True) + '\n',
             'docs/pinterest-listas.json': catalogo.dumps(destinations(lists), pretty=True) + '\n'}
    for lst in lists:
        front = {'layout': 'lista', 'permalink': f"/lista/{lst['slug']}/", 'lista_id': lst['slug'],
                 'title': lst['seoTitle'], 'description': lst['description']}
        body = '\n'.join(f'{k}: {json.dumps(v, ensure_ascii=False)}' for k, v in front.items())
        files[f"_listas/{lst['slug']}.md"] = f'---\n{body}\n---\n'
    return files


def generate(check: bool = False, root: Path = ROOT) -> dict[str, str]:
    files = render(root)
    stale = [p for p in (root / '_listas').glob('*.md') if p.relative_to(root).as_posix() not in files]
    if check:
        errors = [n for n, t in files.items()
                  if not (root / n).exists() or (root / n).read_bytes().decode('utf-8') != t]
        if errors or stale:
            raise SystemExit('Listas desatualizadas: ' + ', '.join(errors + [p.name for p in stale]))
    else:
        for path in stale:
            path.unlink()
        for name, text in files.items():
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(text.encode('utf-8'))
    return files


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    out = generate(check=args.check)
    data = json.loads(out['_data/listas_site.json'])
    print('Listas consistentes: ' + ', '.join(f"{slug} ({lst['count']})" for slug, lst in data.items()))
