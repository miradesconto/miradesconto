"""Reconferência de preço da Shopee para os itens das listas (a cada 6 horas)."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'integracoes/shopee'))
import reconferir_listas as rl
from afiliados import ApiError

AGORA = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)


def row(i, low='10.00'):
    return {'item_id': str(i), 'shop_id': '9', 'title': f'P{i}', 'price_min_brl': low, 'price_max_brl': low,
            'checked_at': '2026-11-01T00:00:00+00:00', 'sales': 5}


class ApiFalsa:
    def __init__(self, precos=None, falha=None, todas_falham=False):
        self.precos, self.falha, self.todas_falham, self.chamadas = precos or {}, falha or set(), todas_falham, []

    def products(self, itemId, limit, **filters):
        self.chamadas.append(str(itemId))
        if self.todas_falham:
            raise ApiError('fora do ar', retryable=True)
        if str(itemId) in self.falha:
            return []
        low = self.precos.get(str(itemId), '12.50')
        return [{'itemId': itemId, 'shopId': '9', 'productName': f'P{itemId}', 'priceMin': low, 'priceMax': low,
                 'sales': 99}]


class ReconferirTests(unittest.TestCase):
    def test_atualiza_so_itens_das_listas(self):
        api = ApiFalsa(precos={'1': '20.00'})
        rows, resumo = rl.refresh([row(1), row(2)], {'shopee-1'}, api, AGORA, pause=0)
        self.assertEqual(api.chamadas, ['1'])
        self.assertEqual(rows[0]['price_min_brl'], '20.00')
        self.assertEqual(rows[0]['checked_at'], AGORA.isoformat())
        self.assertEqual(rows[0]['sales'], 5)  # vendas continuam vindo da coleta diária
        self.assertEqual(rows[1], row(2))
        self.assertEqual(resumo['atualizados'], 1)

    def test_item_nao_encontrado_fica_intacto(self):
        api = ApiFalsa(falha={'1'})
        rows, resumo = rl.refresh([row(1), row(2)], {'shopee-1', 'shopee-2'}, api, AGORA, pause=0)
        self.assertEqual(rows[0], row(1))
        self.assertEqual(rows[1]['checked_at'], AGORA.isoformat())
        self.assertEqual(resumo['nao_encontrados'], ['1'])

    def test_falha_geral_nao_grava(self):
        with self.assertRaises(SystemExit):
            rl.refresh([row(1), row(2)], {'shopee-1', 'shopee-2'}, ApiFalsa(todas_falham=True), AGORA, pause=0)

    def test_respeita_limite(self):
        api = ApiFalsa()
        rows, resumo = rl.refresh([row(i) for i in range(5)], {f'shopee-{i}' for i in range(5)}, api, AGORA,
                                  pause=0, limit=3)
        self.assertEqual(len(api.chamadas), 3)
        self.assertEqual(resumo['atualizados'], 3)

    def test_aplicar_reaplica_por_item_id(self):
        novos = {'2': {'price_min_brl': '7.00', 'price_max_brl': '7.00', 'checked_at': AGORA.isoformat()}}
        rows = rl.aplicar([row(1), row(2), row(3)], novos)
        self.assertEqual(rows[1]['price_min_brl'], '7.00')
        self.assertEqual(rows[1]['sales'], 5)
        self.assertEqual(rows[0], row(1))

    def test_resumo_traz_os_novos_precos(self):
        _, resumo = rl.refresh([row(1)], {'shopee-1'}, ApiFalsa(precos={'1': '3.00'}), AGORA, pause=0)
        self.assertEqual(resumo['novos']['1']['price_min_brl'], '3.00')

    def test_preco_invalido_tira_o_preco(self):
        api = ApiFalsa(precos={'1': '0'})
        rows, _ = rl.refresh([row(1)], {'shopee-1'}, api, AGORA, pause=0)
        self.assertIsNone(rows[0]['price_min_brl'])
        self.assertEqual(rows[0]['checked_at'], AGORA.isoformat())


if __name__ == '__main__':
    unittest.main()
