import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integracoes/pinterest"))
from escala.candidatos import candidatos, rotulo, titulo_regra, vendas_txt


def linha(item_id, sales, url="https://s.shopee.com.br/abc", img="https://cf.shopee.com.br/file/x",
          title="Mini Jesus Sentado", keyword="prateleira decorativa"):
    return dict(item_id=item_id, sales=sales, affiliate_url=url, image_url=img, title=title, keyword=keyword)


class TextosTests(unittest.TestCase):
    def test_vendas_txt_arredonda_para_baixo(self):
        self.assertEqual(vendas_txt(9272), "+9 mil vendidos")
        self.assertEqual(vendas_txt(1000), "+1 mil vendidos")
        self.assertEqual(vendas_txt(640), "+600 vendidos")
        self.assertEqual(vendas_txt(80), "")

    def test_rotulo_por_palavra_chave(self):
        self.assertEqual(rotulo("prateleira decorativa"), "Decoração de setup")
        self.assertEqual(rotulo("organizador de cabos"), "Organização")
        self.assertEqual(rotulo("mousepad gamer"), "Periféricos")
        self.assertEqual(rotulo("controle dualsense"), "Games")
        self.assertEqual(rotulo("xyz"), "Achado Shopee")

    def test_titulo_corta_no_conector_e_gera_subtitulo(self):
        l1, l2, sub = titulo_regra("Mini Jesus Sentado Decorativo Oratório Para Monitor Mesa Prateleira Nicho Carro Kit")
        self.assertEqual((l1, l2), ("Mini Jesus Sentado", "Decorativo Oratório"))
        self.assertTrue(sub.startswith("Para Monitor"))

    def test_titulo_remove_promocao_e_emoji(self):
        l1, l2, sub = titulo_regra("PROMOÇÃO! Atualizar! Suporte Para Celular e Tablet Dobrável 🔥")
        self.assertEqual(l1, "Suporte")
        texto = (l1 + l2 + sub).lower()
        self.assertNotIn("promo", texto)
        self.assertNotIn("atualizar", texto)
        self.assertNotIn("🔥", sub)

    def test_titulo_respeita_limites(self):
        for t in ["X" * 140, "KIT 2 MOUSEPAD GAMER RGB | 80x30 – USB 😀", "palavra " * 30]:
            a, b, c = titulo_regra(t)
            self.assertLessEqual(len(a), 22, t)
            self.assertLessEqual(len(b), 22, t)
            self.assertLessEqual(len(c), 40, t)
            self.assertTrue(a, t)

    def test_linha_nao_termina_em_conector(self):
        for t in ["Kit 10/50 Clips Fixador Organizador de Fios e Cabos Autoadesivo",
                  "Kit 3/6/9 Enrolador De Fio De Armazenamento De Cozinha"]:
            for linha_ in titulo_regra(t)[:2]:
                self.assertNotRegex(linha_, r"(?i)\s(de|do|da|e)$", t)

    def test_preposicao_em_minuscula_e_3d_em_maiuscula(self):
        texto = " ".join(titulo_regra("Mini Jesus Sentado Impressão 3D Decorativo"))
        self.assertIn("3D", texto)
        self.assertIn("Enrolador de Fio", " ".join(titulo_regra("Enrolador De Fio Grande")))
        self.assertIn("4cm", " ".join(titulo_regra("Mini Jesus Cristo Sentado 4cm")))

    def test_titulo_mantem_siglas(self):
        self.assertIn("RGB", " ".join(titulo_regra("mousepad gamer rgb grande")))
        self.assertIn("USB", " ".join(titulo_regra("HUB USB 4 PORTAS")))


class CandidatosTests(unittest.TestCase):
    def test_filtra_vendas_link_e_ordena(self):
        rows = [linha("1", 9272),
                linha("2", 100, title="Mouse", keyword="mouse gamer sem fio"),
                linha("3", 5000, url="https://evil.com/x", title="Hub", keyword="hub usb"),
                linha("4", 20000, img="https://outro.com/x.jpg", title="Hub", keyword="hub usb"),
                linha("5", 12000, title="Suporte Para Headset", keyword="suporte headset")]
        c = candidatos(rows, usados=set())
        self.assertEqual([x["item_id"] for x in c], ["5", "1"])
        self.assertEqual(c[1]["pilulas"], ["+9 mil vendidos", "Bem avaliado na Shopee", "Decoração de setup"])
        self.assertEqual(c[1]["linha1"], "Mini Jesus Sentado")

    def test_ignora_usados(self):
        self.assertEqual(candidatos([linha("1", 9272)], usados={"1"}), [])

    def test_vendas_invalidas_sao_ignoradas(self):
        self.assertEqual(candidatos([linha("1", "9272"), linha("2", None), linha("3", True)], usados=set()), [])


if __name__ == "__main__":
    unittest.main()
