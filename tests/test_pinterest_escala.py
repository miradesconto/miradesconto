import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integracoes/pinterest"))
from escala.candidatos import candidatos, rotulo, titulo_regra, vendas_txt
from escala.gemini import gemini_json, palavras_validas, titulo_curto
import io
import json as _json
from urllib.error import URLError


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fake_http_raw(texto, chamadas=None):
    corpo = _json.dumps({"candidates": [{"content": {"parts": [{"text": texto}]}}]}).encode()

    def http(req, timeout=None):
        if chamadas is not None:
            chamadas.append(req)
        return _Resp(corpo)
    return http


def fake_http(obj, chamadas=None):
    return fake_http_raw(_json.dumps(obj), chamadas)


def fake_http_error():
    def http(req, timeout=None):
        raise URLError("fora do ar")
    return http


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


class GeminiTests(unittest.TestCase):
    ORIGINAL = "Mini Jesus Sentado Decorativo Para Mesa Monitor"

    def test_aceita_titulo_com_palavras_do_original(self):
        ok = fake_http({"linha1": "Mini Jesus", "linha2": "Decorativo", "subtitulo": "Para mesa e monitor"})
        self.assertEqual(titulo_curto(self.ORIGINAL, "k", http=ok), ("Mini Jesus", "Decorativo", "Para mesa e monitor"))

    def test_rejeita_palavra_inventada(self):
        inventado = fake_http({"linha1": "Mini Jesus", "linha2": "Promoção Imperdível", "subtitulo": ""})
        self.assertEqual(titulo_curto(self.ORIGINAL, "k", http=inventado), titulo_regra(self.ORIGINAL))

    def test_rejeita_linha_longa(self):
        longo = fake_http({"linha1": "Mini Jesus Sentado Decorativo", "linha2": "", "subtitulo": ""})
        self.assertEqual(titulo_curto(self.ORIGINAL, "k", http=longo), titulo_regra(self.ORIGINAL))

    def test_erro_sem_chave_ou_json_ruim_usa_regra(self):
        self.assertEqual(titulo_curto("Mouse Gamer", "k", http=fake_http_error()), titulo_regra("Mouse Gamer"))
        self.assertEqual(titulo_curto("Mouse Gamer", None), titulo_regra("Mouse Gamer"))
        self.assertEqual(titulo_curto("Mouse Gamer", "k", http=fake_http_raw("não é json")), titulo_regra("Mouse Gamer"))
        self.assertEqual(titulo_curto("Mouse Gamer", "k", http=fake_http(["lista"])), titulo_regra("Mouse Gamer"))

    def test_palavras_validas_ignora_acento_e_caixa(self):
        self.assertTrue(palavras_validas("Suporte Dobrável", "SUPORTE DOBRAVEL para celular"))
        self.assertFalse(palavras_validas("Suporte Premium", "Suporte dobrável"))
        self.assertTrue(palavras_validas("Mesa de PC", "mesa pc"))  # palavras com menos de 3 letras não contam
        self.assertFalse(palavras_validas("Para mesa", "mesa"))  # "para" tem 4 letras: precisa existir

    def test_requisicao_usa_cabecalho_e_imagem(self):
        chamadas = []
        gemini_json("chave-secreta", "oi", imagem_png=b"PNG", http=fake_http({"a": 1}, chamadas))
        req = chamadas[0]
        self.assertEqual(req.get_header("X-goog-api-key"), "chave-secreta")
        self.assertNotIn("chave-secreta", req.full_url)
        corpo = _json.loads(req.data)
        self.assertEqual(corpo["contents"][0]["parts"][1]["inline_data"]["mime_type"], "image/png")
        self.assertIn("gemini-3.5-flash-lite", req.full_url)


try:
    from PIL import Image
    from escala.arte import imagem_ok, render
    import playwright  # noqa: F401
    TEM_ARTE = True
except ImportError:
    TEM_ARTE = False


def _img_bytes(w, h, fmt):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (200, 60, 60)).save(buf, fmt)
    return buf.getvalue()


ITEM_FIXTURE = {"linha1": "Mini Jesus Sentado", "linha2": "Decorativo Oratório", "subtitulo": "Para Monitor Mesa e Nicho",
                "pilulas": ["+9 mil vendidos", "Bem avaliado na Shopee", "Decoração de setup"]}


@unittest.skipUnless(TEM_ARTE, "Pillow/Playwright ausentes")
class ArteTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_imagem_ok_exige_700px_e_formato_de_imagem(self):
        self.assertFalse(imagem_ok(_img_bytes(300, 300, "PNG")))
        self.assertFalse(imagem_ok(_img_bytes(1024, 600, "JPEG")))
        self.assertTrue(imagem_ok(_img_bytes(1024, 1024, "JPEG")))
        self.assertFalse(imagem_ok(b"<html>nao e imagem</html>"))
        self.assertFalse(imagem_ok(_img_bytes(1024, 1024, "GIF")))

    def test_render_gera_png_1000x1500(self):
        p = render(ITEM_FIXTURE, _img_bytes(1024, 1024, "JPEG"), self.dir / "a.png")
        self.assertEqual(Image.open(p).size, (1000, 1500))
        self.assertEqual(Image.open(p).format, "PNG")

    def test_render_escapa_html_nos_textos(self):
        item = {**ITEM_FIXTURE, "linha1": "<script>x</script>", "pilulas": ["<b>oi</b>"]}
        p = render(item, _img_bytes(1024, 1024, "JPEG"), self.dir / "b.png")
        self.assertEqual(Image.open(p).size, (1000, 1500))


if __name__ == "__main__":
    unittest.main()
