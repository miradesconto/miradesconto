"""Dados das páginas de oferta: nome curto, histórico, parecidos e pins pausados."""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'integracoes'))
from oferta_dados import availability, brl, checked_text, valid_until, history_summary, paused_pins, related_ids, short_name


def obs(day, price, hour=12):
    at = datetime(2026, 9, 1, hour, tzinfo=timezone.utc) + timedelta(days=day)
    return {'at': at.isoformat(), 'price': price}


class OfertaDadosTests(unittest.TestCase):
    def test_brl(self):
        self.assertEqual(brl(589.9), 'R$ 589,90')
        self.assertEqual(brl(3752), 'R$ 3.752,00')

    def test_checked_text_in_brasilia(self):
        self.assertEqual(checked_text('2026-12-16T22:37:28+00:00'), '16/12/2026 às 19h37')
        self.assertEqual(checked_text('2026-12-17T01:05:00+00:00'), '16/12/2026 às 22h05')
        self.assertEqual(valid_until('2026-12-16T22:37:28+00:00'), '2026-12-17')

    def test_short_name(self):
        self.assertEqual(short_name('Apple iPhone 15 (128 GB) - Azul - Distribuidor Autorizado'),
                         'Apple iPhone 15 (128 GB) - Azul')
        long = 'Gabinete SSD De Protocolo Duplo M . 2 NVMe NGFF SATA Type C Caixa De Disco Rígido Externo'
        cut = short_name(long)
        self.assertLessEqual(len(cut), 70)
        self.assertTrue(long.startswith(cut))
        self.assertIn(long[len(cut):len(cut) + 1], ('', ' '))
        self.assertEqual(short_name('Caneca "Gamer" & Café 🎮'), 'Caneca "Gamer" & Café 🎮')

    def test_history_summary(self):
        h = history_summary([obs(0, 100), obs(1, 130, 8), obs(1, 120, 20), obs(2, 80)])
        self.assertEqual((h['days'], h['observations']), (3, 4))
        self.assertEqual((h['min'], h['max']), (80, 130))
        self.assertEqual(h['minText'], 'R$ 80,00')
        self.assertEqual(len(h['points']), 3)
        self.assertEqual((h['points'][0]['x'], h['points'][-1]['x']), (0, 100))
        self.assertEqual(h['points'][1]['y'], 0)
        self.assertEqual(h['points'][2]['y'], 100)

    def test_history_range_uses_all_observations(self):
        h = history_summary([obs(0, 100, 8), obs(0, 200, 20), obs(1, 200)])
        self.assertEqual((h['min'], h['max']), (100, 200))
        self.assertLessEqual(h['min'], h['avg'])
        self.assertLessEqual(h['avg'], h['max'])

    def test_history_none_when_insufficient(self):
        self.assertIsNone(history_summary([obs(0, 10), obs(0, 11, 18)]))
        self.assertIsNone(history_summary([]))

    def test_history_caps_30_points_and_90_days(self):
        h = history_summary([obs(d, 100 + d % 7) for d in range(200)])
        self.assertLessEqual(len(h['points']), 30)
        self.assertLessEqual(h['days'], 91)
        self.assertEqual(h['points'][-1]['x'], 100)

    def test_flat_history_is_centered(self):
        h = history_summary([obs(0, 50), obs(1, 50)])
        self.assertTrue(all(p['y'] == 50 for p in h['points']))

    def test_availability(self):
        self.assertEqual(availability({'available': False}), 'unavailable')
        self.assertEqual(availability({'listingStatus': 'paused'}), 'paused')
        self.assertEqual(availability({'listingStatus': 'active', 'available': None}), 'available')

    def test_related_ids(self):
        def offer(i, cat, price=None, **extra):
            return {'id': i, 'category': cat, 'price': price, 'priceVerified': price is not None,
                    'availability': 'available', **extra}
        offers = {o['id']: o for o in [
            offer('A', 'Áudio', 100), offer('B', 'Áudio', 160), offer('C', 'Áudio', 90),
            offer('D', 'Áudio'), offer('E', 'Áudio', 101, availability='paused'), offer('F', 'Games', 100)]}
        self.assertEqual(related_ids('A', offers), ['C', 'B', 'D'])
        self.assertEqual(related_ids('F', offers), [])

    def test_paused_pins(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'docs').mkdir()
            (root / 'integracoes/pinterest').mkdir(parents=True)
            (root / 'docs/pinterest-destinos.json').write_text(json.dumps([
                {'destination': 'https://miradesconto.com.br/oferta/mlb1/?utm_source=pinterest'},
                {'destination': 'https://miradesconto.com.br/oferta/mlb3/'}]), encoding='utf-8')
            (root / 'integracoes/pinterest/fila.json').write_text(json.dumps({'x': [{'link': 'https://meli.la/two'}]}), encoding='utf-8')
            (root / 'integracoes/pinterest/quebrado.json').write_text('{nao e json', encoding='utf-8')
            offers = {'MLB1': {'name': 'Um', 'availability': 'paused', 'affiliateUrl': 'https://meli.la/one'},
                      'MLB2': {'name': 'Dois', 'availability': 'unavailable', 'affiliateUrl': 'https://meli.la/two'},
                      'MLB3': {'name': 'Três', 'availability': 'available', 'affiliateUrl': 'https://meli.la/three'}}
            rows = paused_pins(root, offers)
        self.assertEqual([(r['id'], r['file'], r['status']) for r in rows],
                         [('MLB1', 'docs/pinterest-destinos.json', 'paused'),
                          ('MLB2', 'integracoes/pinterest/fila.json', 'unavailable')])

    def test_paused_pins_prefers_current_destinations(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'docs').mkdir()
            (root / 'docs/pinterest-destinos.json').write_text(json.dumps([
                {'destination': 'https://miradesconto.com.br/oferta/mlb9/?utm_campaign=velho'}]), encoding='utf-8')
            offers = {'MLB1': {'name': 'Um', 'availability': 'paused'},
                      'MLB9': {'name': 'Nove', 'availability': 'paused'}}
            rows = paused_pins(root, offers, [{'destination': 'https://miradesconto.com.br/oferta/mlb1/?utm_campaign=oferta'}])
        self.assertEqual([(r['id'], r['file']) for r in rows], [('MLB1', 'docs/pinterest-destinos.json')])

    def test_paused_pins_without_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(paused_pins(Path(tmp), {}), [])


if __name__ == '__main__':
    unittest.main()
