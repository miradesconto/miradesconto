import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def citados(folder):
    import re
    return {i for p in folder.glob('*.md')
            for i in re.findall(r'achado-shopee\.html\s+id="(\d+)"', p.read_text(encoding='utf-8'))}


class GuiasTest(unittest.TestCase):
    def test_todo_produto_citado_em_guia_existe_no_catalogo(self):
        rows = json.loads((ROOT / '_data/shopee_gamer_publicados.json').read_text(encoding='utf-8'))
        self.assertTrue(citados(ROOT / '_artigos'))
        self.assertEqual(citados(ROOT / '_artigos') - {str(r['item_id']) for r in rows}, set())

    def test_minerador_reconhece_produtos_dos_guias(self):
        sys.path.insert(0, str(ROOT / 'integracoes/automacao'))
        try:
            import minerador_ofertas as minerador
        except ImportError:
            self.skipTest('dependências do minerador ausentes')
        self.assertEqual(minerador.guide_item_ids(ROOT / '_artigos'), citados(ROOT / '_artigos'))
        with tempfile.TemporaryDirectory() as pasta:
            self.assertEqual(minerador.guide_item_ids(Path(pasta)), set())


if __name__ == '__main__':
    unittest.main()
