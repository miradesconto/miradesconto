"""Funções puras que preparam os dados das páginas de oferta.

Nada aqui lê o relógio: toda janela de tempo é relativa aos próprios dados,
para que `campanha.py` continue reproduzível no CI.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

HISTORY_DAYS = 90
MAX_POINTS = 30
OFFER_PATH = re.compile(r'/oferta/(mlb\d+)/', re.I)
SUFFIXES = re.compile(r'\s*-\s*distribuidor autorizado\s*$', re.I)


def brl(value: float) -> str:
    text = f'{float(value):,.2f}'.replace(',', '#').replace('.', ',').replace('#', '.')
    return f'R$ {text}'


def short_name(name: str, limit: int = 70) -> str:
    clean = re.sub(r'\s+', ' ', SUFFIXES.sub('', name or '')).strip()
    if len(clean) <= limit:
        return clean
    cut = clean[:limit + 1]
    space = cut.rfind(' ')
    return (cut[:space] if space > 0 else clean[:limit]).rstrip(' -,;:')


def _parse(stamp: str) -> datetime:
    return datetime.fromisoformat(str(stamp).replace('Z', '+00:00'))


BRASILIA = timezone(timedelta(hours=-3))  # sem horário de verão desde 2019


def checked_text(stamp: str) -> str:
    local = _parse(stamp).astimezone(BRASILIA)
    return local.strftime('%d/%m/%Y às %Hh%M')


def valid_until(stamp: str) -> str:
    return (_parse(stamp).astimezone(BRASILIA) + timedelta(days=1)).date().isoformat()


def history_summary(observations: list[dict]) -> dict | None:
    rows = []
    for item in observations or []:
        try:
            price = float(item['price'])
            at = _parse(item['at'])
        except (KeyError, TypeError, ValueError):
            continue
        if price > 0:
            rows.append((at, price))
    if not rows:
        return None
    rows.sort(key=lambda row: row[0])
    start = rows[-1][0] - timedelta(days=HISTORY_DAYS)
    window = [row for row in rows if row[0] >= start]
    daily = {}
    for at, price in window:
        daily[at.date()] = price  # último preço do dia
    if len(daily) < 2:
        return None
    prices = [daily[day] for day in sorted(daily)]
    observed = [price for _, price in window]
    top, bottom = max(prices), min(prices)  # escala do gráfico: série diária completa
    low, high = min(observed), max(observed)
    avg = round(sum(price for _, price in window) / len(window), 2)
    count = len(prices)
    if count > MAX_POINTS:
        picks = sorted({round(i * (count - 1) / (MAX_POINTS - 1)) for i in range(MAX_POINTS)})
        prices = [prices[i] for i in picks]
    span = len(prices) - 1
    points = [{'x': round(100 * i / span, 2),
               'y': 50 if top == bottom else round(100 * (top - price) / (top - bottom), 2)}
              for i, price in enumerate(prices)]
    return {'days': count, 'observations': len(window),
            'min': low, 'avg': avg, 'max': high,
            'minText': brl(low), 'avgText': brl(avg), 'maxText': brl(high),
            'points': points}


def availability(item: dict) -> str:
    if item.get('available') is False:
        return 'unavailable'
    if item.get('listingStatus') == 'paused':
        return 'paused'
    return 'available'


def related_ids(item_id: str, offers: dict[str, dict], limit: int = 4) -> list[str]:
    item = offers[item_id]
    base = item.get('price') if item.get('priceVerified') else None
    peers = [o for key, o in offers.items()
             if key != item_id and o.get('category') == item.get('category')
             and o.get('availability') == 'available']

    def order(offer):
        key = offer.get('id') or ''
        if base is not None and offer.get('priceVerified') and isinstance(offer.get('price'), (int, float)):
            return (0, abs(offer['price'] - base), key)
        return (1, 0, key)

    return [o['id'] for o in sorted(peers, key=order)[:limit]]


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for inner in value.values():
            yield from _strings(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from _strings(inner)


def paused_pins(root: Path, offers: dict[str, dict], destinations: list | None = None) -> list[dict]:
    by_link = {o.get('affiliateUrl'): key for key, o in offers.items() if o.get('affiliateUrl')}
    # The destinations file is an output of the same generation run: use the
    # current rows when given, so the report never lags one run behind.
    sources = []
    if destinations is not None:
        sources.append(('docs/pinterest-destinos.json', destinations))
    else:
        sources.append(('docs/pinterest-destinos.json', root / 'docs/pinterest-destinos.json'))
    folder = root / 'integracoes/pinterest'
    if folder.is_dir():
        sources += [(path.relative_to(root).as_posix(), path) for path in sorted(folder.rglob('*.json'))]
    rows = set()
    for name, source in sources:
        if isinstance(source, Path):
            if not source.is_file():
                continue
            try:
                data = json.loads(source.read_text(encoding='utf-8'))
            except (ValueError, UnicodeDecodeError):
                continue
        else:
            data = source
        for text in _strings(data):
            match = OFFER_PATH.search(text)
            key = match.group(1).upper() if match else by_link.get(text)
            offer = offers.get(key) if key else None
            if offer and offer.get('availability') in ('paused', 'unavailable'):
                rows.add((key, name, text, offer.get('name', ''), offer['availability']))
    return [{'id': i, 'file': f, 'url': u, 'name': n, 'status': s} for i, f, u, n, s in sorted(rows)]
