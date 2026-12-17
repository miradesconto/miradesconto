import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integracoes/shopee"))
from afiliados import categoria_coerente


class CategoriasTest(unittest.TestCase):
    def test_ignora_acessorio_no_lugar_do_produto(self):
        self.assertFalse(categoria_coerente("headset gamer", "Suporte para headset gamer"))
        self.assertFalse(categoria_coerente("comedouro pet", "Tapete para comedouro pet"))
        self.assertFalse(categoria_coerente("prateleira decorativa", "Miniatura decorativa para prateleira"))
        self.assertFalse(categoria_coerente("mouse gamer sem fio", "Mouse gamer sem fio com fio"))

    def test_aceita_produto_correspondente(self):
        self.assertTrue(categoria_coerente("headset gamer", "Headset gamer USB"))
        self.assertTrue(categoria_coerente("comedouro pet", "Comedouro pet duplo"))
        self.assertTrue(categoria_coerente("prateleira decorativa", "Prateleira decorativa MDF"))


if __name__ == "__main__":
    unittest.main()
