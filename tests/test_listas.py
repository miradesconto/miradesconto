"""Listas temáticas para o Pinterest: definições, ordem, itens fixos por pin e saídas."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'integracoes'))
import listas


def row(i, keyword='potes hermeticos', price='50.00', high=None, at='2026-12-16T20:00:00+00:00', sales=100):
    return {'item_id': str(i), 'shop_id': '9', 'title': f'Produto {i}', 'image_url': f'https://cf.shopee.com.br/file/{i}',
            'affiliate_url': f'https://s.shopee.com.br/x{i}', 'keyword': keyword, 'price_min_brl': price,
            'price_max_brl': high if high is not None else price, 'checked_at': at, 'sales': sales}


DEFS = [
    {'slug': 'a', 'title': 'A', 'intro': 'i', 'seoTitle': 'A', 'description': 'd', 'shopeeKeywords': ['potes hermeticos'], 'mlCategories': []},
    {'slug': 'b', 'title': 'B', 'intro': 'i', 'seoTitle': 'B', 'description': 'd', 'shopeeKeywords': ['potes hermeticos', 'pet'], 'mlCategories': ['Áudio']},
]


class ListasTests(unittest.TestCase):
    def test_definitions_valid(self):
        data = json.loads((ROOT / 'dados/listas.json').read_text(encoding='utf-8'))
        defs = data['lists']
        self.assertEqual(len(defs), 14)
        slugs = [d['slug'] for d in defs]
        self.assertEqual(len(slugs), len(set(slugs)))
        self.assertTrue(all(re.fullmatch(r'[a-z0-9-]+', s) for s in slugs))
        categories = {o['category'] for o in json.loads((ROOT / '_data/ofertas_site.json').read_text(encoding='utf-8')).values()}
        for d in defs:
            self.assertTrue(set(d['mlCategories']) <= categories, d['slug'])
            self.assertTrue(d['intro'] and d['seoTitle'] and d['description'])

    def test_shopee_item_price_text(self):
        item = listas.shopee_item(row(1, price='92.90'))
        self.assertEqual(item['id'], 'shopee-1')
        self.assertEqual(item['priceText'], 'R$ 92,90')
        self.assertEqual(item['price'], 92.9)
        self.assertEqual(item['priceCheckedText'], '16/12/2026 às 17h00')
        self.assertEqual(listas.shopee_item(row(2, price='10.00', high='25.00'))['priceText'], 'a partir de R$ 10,00')

    def test_shopee_item_bad_price(self):
        for low, high in ((None, None), ('', ''), ('0', '0'), ('30', '20')):
            r = row(1, price=low, high=high)
            item = listas.shopee_item(r)
            self.assertEqual(item['id'], 'shopee-1')
            self.assertNotIn('price', item)
            self.assertNotIn('priceText', item)

    def test_ml_item_requires_available(self):
        offer = {'id': 'MLB1', 'shortName': 'X', 'store': 'Mercado Livre', 'affiliateUrl': 'https://meli.la/a',
                 'imageUrl': 'https://x/y.jpg', 'rank': 3, 'landingUrl': '/oferta/mlb1/', 'availability': 'paused',
                 'priceVerified': True, 'price': 10, 'priceText': 'R$ 10,00', 'priceCheckedAt': '2026-12-16T20:00:00+00:00',
                 'priceCheckedText': 'x'}
        self.assertIsNone(listas.ml_item(offer))
        offer.update(availability='available', priceVerified=False)
        item = listas.ml_item(offer)
        self.assertEqual(item['detailUrl'], '/oferta/mlb1/')
        self.assertNotIn('priceText', item)

    def test_order_cap_and_unique(self):
        rows = [row(i, at=f'2026-12-{10 + i % 5:02d}T10:00:00+00:00', sales=i) for i in range(25)]
        rows += [row(100 + i, price=None) for i in range(5)]
        a, b = listas.build_lists(DEFS, rows, {}, {})
        self.assertEqual(a['count'], 24)
        self.assertEqual(b['count'], 0)
        ids = [x['id'] for x in a['items']]
        self.assertTrue(all('price' in x for x in a['items']))  # os sem preço ficaram fora do corte
        days = [x['priceCheckedAt'][:10] for x in a['items']]
        self.assertEqual(days, sorted(days, reverse=True))
        same_day = [x for x in a['items'] if x['priceCheckedAt'].startswith('2026-12-14')]
        self.assertEqual([x['id'] for x in same_day], ['shopee-24', 'shopee-19', 'shopee-14', 'shopee-9', 'shopee-4'])
        self.assertEqual(len(ids), len(set(ids)))

    def test_no_price_goes_last(self):
        a, _ = listas.build_lists(DEFS, [row(1, price=None, sales=999), row(2, sales=1)], {}, {})
        self.assertEqual([x['id'] for x in a['items']], ['shopee-2', 'shopee-1'])

    def test_pinned_beyond_cap_and_fixed_list(self):
        rows = [row(i, sales=1000 - i) for i in range(30)]
        a, b = listas.build_lists(DEFS, rows, {}, {'29': 'b'})
        self.assertNotIn('shopee-29', [x['id'] for x in a['items']])
        self.assertIn('shopee-29', [x['id'] for x in b['items']])
        rows2 = [row(i, sales=1000 - i) for i in range(30)]
        a2, _ = listas.build_lists(DEFS, rows2, {}, {'29': 'a'})
        self.assertEqual(a2['count'], 24)
        self.assertEqual(a2['items'][-1]['id'], 'shopee-29')
        self.assertNotIn('shopee-23', [x['id'] for x in a2['items']])

    def test_registrar_pin_nao_muda_a_lista(self):
        rows = [row(i, sales=1000 - i) for i in range(30)]
        antes, _ = listas.build_lists(DEFS, rows, {}, {})
        depois, _ = listas.build_lists(DEFS, rows, {}, {'7': 'a'})
        self.assertEqual(antes['items'], depois['items'])

    def test_pinned_missing_item_kept(self):
        a, _ = listas.build_lists(DEFS, [row(1), row(2), row(3)], {}, {'77': 'a'})
        missing = [x for x in a['items'] if x['id'] == 'shopee-77'][0]
        self.assertTrue(missing['missing'])
        self.assertNotIn('affiliateUrl', missing)
        self.assertNotIn('price', missing)
        self.assertNotIn('shopee-77', listas.destinations([a]))

    def test_pinned_items_parses_state(self):
        state = {'schemaVersion': 1, 'posts': {
            '1': {'status': 'published', 'link': 'https://miradesconto.com.br/lista/achados-pet/?item=shopee-1#p-shopee-1'},
            '2': {'status': 'existing', 'link': 'https://miradesconto.com.br/lista/viagem/?item=shopee-2'},
            '3': {'status': 'published', 'link': 'https://s.shopee.com.br/abc'}}}
        self.assertEqual(listas.pinned_items(state), {'1': 'achados-pet', '2': 'viagem'})

    def test_nome_sem_tags(self):
        item = listas.shopee_item({**row(1), 'title': 'Fone </script><script>alert(1)</script> Bom'})
        self.assertNotIn('<', item['shortName'])
        self.assertNotIn('>', item['shortName'])

    def test_dia_de_brasilia_na_ordem(self):
        # 01h UTC do dia 16 ainda é dia 15 em Brasília: empata com o das 20h UTC do dia 15 e desempata pelas vendas.
        madrugada = row(1, at='2026-12-16T01:00:00+00:00', sales=1)
        noite = row(2, at='2026-12-15T20:00:00+00:00', sales=50)
        a, _ = listas.build_lists(DEFS, [madrugada, noite], {}, {})
        self.assertEqual([x['id'] for x in a['items']], ['shopee-2', 'shopee-1'])

    def test_thin_list(self):
        a, _ = listas.build_lists(DEFS, [row(1), row(2)], {}, {})
        self.assertTrue(a['thin'])

    def test_destinations_url(self):
        a, _ = listas.build_lists(DEFS, [row(5)], {}, {})
        self.assertEqual(listas.destinations([a]), {'shopee-5': {
            'slug': 'a',
            'url': 'https://miradesconto.com.br/lista/a/?item=shopee-5&utm_source=pinterest&utm_medium=organic_social'
                   '&utm_campaign=lista&utm_content=shopee-5#p-shopee-5'}})

    def test_render_reproducible_and_check(self):
        files = listas.render(ROOT)
        self.assertEqual(files, listas.render(ROOT))
        data = json.loads(files['_data/listas_site.json'])
        for slug in data:
            self.assertIn(f'_listas/{slug}.md', files)
        self.assertIn('docs/pinterest-listas.json', files)

    def test_no_sales_in_output(self):
        data = json.loads(listas.render(ROOT)['_data/listas_site.json'])
        for lst in data.values():
            for item in lst['items']:
                self.assertFalse({'sales', 'rating', 'discount'} & set(item), item['id'])


if __name__ == '__main__':
    unittest.main()
