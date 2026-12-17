"""Anúncio pausado lido no cartão público do Mercado Livre."""
import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'integracoes'))
sys.path.insert(0, str(ROOT / 'integracoes/mercadolivre'))
import catalogo
import rebuild_catalog
from product_card import extract

URL = 'https://produto.mercadolivre.com.br/MLB-5174506341-fone-x-_JM'


def card(paused):
    flag = '<span class="poly-component__paused"> Anúncio pausado</span>' if paused else ''
    return ('<html><body><div class="poly-card poly-card--list">'
            f'<a href="{URL}" class="poly-component__title">Fone X</a>'
            '<div class="poly-component__price"><div class="poly-price__current">'
            '<span class="andes-money-amount"><span class="andes-money-amount__currency-symbol">R$</span>'
            '<span class="andes-money-amount__fraction">274</span></span></div></div>'
            f'{flag}</div></body></html>')


class ListingStatusTests(unittest.TestCase):
    def test_extract_marks_paused_card(self):
        self.assertIs(extract(card(True), 'MLB5174506341', URL)['paused'], True)

    def test_extract_active_card(self):
        result = extract(card(False), 'MLB5174506341', URL)
        self.assertIs(result['paused'], False)
        self.assertEqual(result['price'], 274)

    def test_refresh_one_paused_keeps_price(self):
        evidence = {'status': 'verified', 'method': 'poly-card-v1', 'itemId': 'MLB5174506341',
                    'variationId': None, 'currency': 'BRL', 'checkedAt': '2026-12-15T10:00:00+00:00',
                    'price': 300.0, 'oldPrice': None}
        old = {'id': 'MLB5174506341', 'price': 300.0, 'affiliateUrl': 'https://meli.la/x',
               'productUrl': URL, 'priceCheck': evidence}
        with patch.object(rebuild_catalog, 'fetch_affiliate_page', return_value=('u', card(True))):
            result, error = rebuild_catalog.refresh_one(copy.deepcopy(old), '2026-12-16T22:00:00+00:00')
        self.assertIsNone(error)
        self.assertEqual(result['price'], 300.0)
        self.assertEqual(result['priceCheck'], evidence)
        self.assertEqual(result['listingStatus'], 'paused')
        self.assertEqual(result['listingStatusCheckedAt'], '2026-12-16T22:00:00+00:00')

    def test_refresh_one_active_marks_active(self):
        old = {'id': 'MLB5174506341', 'price': 280.0, 'affiliateUrl': 'https://meli.la/x', 'productUrl': URL}
        with patch.object(rebuild_catalog, 'fetch_affiliate_page', return_value=('u', card(False))):
            result, _ = rebuild_catalog.refresh_one(old, '2026-12-16T22:00:00+00:00')
        self.assertEqual(result['price'], 274)
        self.assertEqual(result['listingStatus'], 'active')
        self.assertEqual(result['listingStatusCheckedAt'], result['priceCheck']['checkedAt'])

    def test_resumed_listing_with_price_jump_clears_pause(self):
        old = {'id': 'MLB5174506341', 'price': 100.0, 'affiliateUrl': 'https://meli.la/x', 'productUrl': URL,
               'listingStatus': 'paused', 'listingStatusCheckedAt': '2026-12-15T10:00:00+00:00'}
        with patch.object(rebuild_catalog, 'fetch_affiliate_page', return_value=('u', card(False))):
            result, error = rebuild_catalog.refresh_one(dict(old), '2026-12-16T22:00:00+00:00')
        self.assertIsNone(result)
        self.assertEqual(error['listingStatus'], 'active')
        self.assertEqual(error['listingStatusCheckedAt'], '2026-12-16T22:00:00+00:00')

    def test_catalog_accepts_listing_status(self):
        catalog = catalogo.read_json(ROOT / 'dados/catalogo.json')
        target = catalog['products'][0]
        target.update(listingStatus='paused', listingStatusCheckedAt='2026-12-16T22:00:00+00:00')
        catalogo.validate(copy.deepcopy(catalog), ROOT)
        target['listingStatus'] = 'sold'
        with self.assertRaisesRegex(ValueError, 'Status de anúncio inválido'):
            catalogo.validate(catalog, ROOT)


if __name__ == '__main__':
    unittest.main()
