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


class TermosComerciaisTests(unittest.TestCase):
    def test_detecta_preco_desconto_e_promocao(self):
        from escala.candidatos import tem_termo_comercial
        for t in ["R$ 9,90 -50%", "50% OFF", "Desconto", "Cupom R$10", "Frete Grátis", "Últimas Unidades",
                  "Queima de Estoque", "Black Friday", "Liquidação", "Menor Preço", "Barato", "$ 20"]:
            self.assertTrue(tem_termo_comercial(t), t)
        for t in ["Mouse Gamer Sem Fio", "Hub USB 4 Portas", "Monitor 24 Polegadas", "Mini Jesus Sentado 4cm"]:
            self.assertFalse(tem_termo_comercial(t), t)

    def test_regra_remove_termos_comerciais(self):
        from escala.candidatos import tem_termo_comercial
        for t in ["Fone Bluetooth TWS 50% OFF Desconto Queima de Estoque", "BLACK FRIDAY Mouse Gamer Cupom R$10",
                  "Suporte Articulado ÚLTIMAS UNIDADES Monitor"]:
            self.assertFalse(tem_termo_comercial(" ".join(titulo_regra(t))), titulo_regra(t))

    def test_gemini_com_preco_cai_na_regra(self):
        r = fake_http({"linha1": "Mouse Gamer", "linha2": "R$ 9,90 -50%", "subtitulo": ""})
        self.assertEqual(titulo_curto("Mouse Gamer Sem Fio", "k", http=r), titulo_regra("Mouse Gamer Sem Fio"))

    def test_siglas_em_caixa_alta_mantidas(self):
        self.assertIn("JBL", " ".join(titulo_regra("Fone JBL Tune 520BT")))
        self.assertIn("AMD", " ".join(titulo_regra("PROCESSADOR AMD RYZEN")))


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

    def test_render_recusa_titulo_que_nao_cabe(self):
        item = {**ITEM_FIXTURE, "linha1": "W" * 22}
        with self.assertRaises(RuntimeError):
            render(item, _img_bytes(1024, 1024, "JPEG"), self.dir / "c.png")

    def test_titulo_ajustado_depois_da_fonte_carregar(self):
        from escala.arte import medir_titulo
        self.assertLessEqual(medir_titulo({**ITEM_FIXTURE, "linha1": "Suporte Para Monitor", "linha2": "Articulado 13 a 32"}), 900)

    def test_render_escapa_html_nos_textos(self):
        item = {**ITEM_FIXTURE, "linha1": "<script>x</script>", "pilulas": ["<b>oi</b>"]}
        p = render(item, _img_bytes(1024, 1024, "JPEG"), self.dir / "b.png")
        self.assertEqual(Image.open(p).size, (1000, 1500))


class RevisaoTests(unittest.TestCase):
    def test_sem_chave_ou_erro_reprova(self):
        from escala.gemini import revisar
        self.assertFalse(revisar(None, b"x", "t")["aprovado"])
        self.assertFalse(revisar("k", b"x", "t", http=fake_http_error())["aprovado"])
        self.assertFalse(revisar("k", b"x", "t", http=fake_http({"aprovado": "sim"}))["aprovado"])

    def test_indisponivel_e_sinalizado(self):
        from escala.gemini import revisar
        self.assertTrue(revisar(None, b"x", "t")["indisponivel"])
        self.assertTrue(revisar("k", b"x", "t", http=fake_http_error())["indisponivel"])
        self.assertFalse(revisar("k", b"x", "t", http=fake_http({"aprovado": False, "motivos": ["x"]})).get("indisponivel", False))

    def test_aprova_so_com_true_explicito(self):
        from escala.gemini import revisar
        r = revisar("k", b"x", "t", http=fake_http({"aprovado": True, "motivos": []}))
        self.assertEqual((r["aprovado"], r["motivos"]), (True, []))
        r = revisar("k", b"x", "t", http=fake_http({"aprovado": False, "motivos": ["foto borrada"]}))
        self.assertEqual((r["aprovado"], r["motivos"]), (False, ["foto borrada"]))


class ApiFalsa:
    def __init__(self, existentes=None):
        self.posts, self.existentes = [], existentes or {}

    def existing_pins(self, token):
        return dict(self.existentes)

    def find_board(self, token, nome):
        return "B1"

    def request(self, token, path, payload=None):
        if path == "/pins" and payload is not None:
            self.posts.append(payload)
            return {"id": "111"}
        if path == "/pins/111":
            return {"id": "111", "link": self.posts[-1]["link"], "board_id": "B1"}
        raise AssertionError(path)


@unittest.skipUnless(TEM_ARTE, "Pillow/Playwright ausentes")
class PublicadorTests(unittest.TestCase):
    AGORA = __import__("datetime").datetime(2026, 11, 30, 12, tzinfo=__import__("datetime").timezone.utc)

    def setUp(self):
        import tempfile
        from escala import publicar
        self.publicar = publicar
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.rows = [linha("1", 9272), linha("2", 3000, url="https://s.shopee.com.br/def", title="Hub USB 4 Portas", keyword="hub usb")]
        self.saves, self.api = [], ApiFalsa()

    def _run(self, estado=None, **kw):
        import copy
        base = dict(publish=True, save=lambda s: self.saves.append(copy.deepcopy(s)), baixar=lambda url: _img_bytes(1024, 1024, "JPEG"),
                    render_fn=lambda item, foto, saida: (Path(saida).write_bytes(b"PNG-" + item["item_id"].encode()), Path(saida))[1],
                    revisar_fn=lambda key, png, titulo: {"aprovado": True, "motivos": []}, agora=self.AGORA,
                    api=self.api, saida_dir=Path(self.tmp.name))
        base.update(kw)
        return self.publicar.run(self.rows, estado or {"schemaVersion": 1, "posts": {}}, "tok", None, **base)

    def test_publica_o_mais_vendido_com_link_original(self):
        r = self._run()
        self.assertEqual(r["publicado"], "1")
        self.assertEqual(self.saves[0]["posts"]["1"]["status"], "uncertain")
        self.assertEqual(self.saves[-1]["posts"]["1"]["status"], "published")
        self.assertEqual(self.saves[-1]["posts"]["1"]["pinId"], "111")
        post = self.api.posts[0]
        self.assertEqual(post["link"], "https://s.shopee.com.br/abc")
        self.assertEqual(post["board_id"], "B1")
        self.assertLessEqual(len(post["title"]), 100)
        self.assertNotRegex(post["description"], r"R\$|%|desconto")
        self.assertIn("afiliado", post["description"])
        self.assertEqual(len(self.api.posts), 1)

    LISTA1 = "https://miradesconto.com.br/lista/setup-gamer-barato/?item=shopee-1#p-shopee-1"
    LISTA2 = "https://miradesconto.com.br/lista/organizar-mesa/?item=shopee-2#p-shopee-2"

    def _destinos(self, *ids):
        urls = {"1": self.LISTA1, "2": self.LISTA2}
        return {f"shopee-{i}": {"slug": "x", "url": urls[i]} for i in ids}

    def test_link_do_pin_e_a_lista(self):
        r = self._run(destinos=self._destinos("1", "2"), check_live=lambda url, item: None)
        self.assertEqual(r["publicado"], "1")
        self.assertEqual(self.api.posts[0]["link"], self.LISTA1)
        final = self.saves[-1]["posts"]["1"]
        self.assertEqual(final["link"], self.LISTA1)
        self.assertEqual(final["affiliate"], "https://s.shopee.com.br/abc")

    def test_item_fora_das_listas_nao_vira_pin(self):
        r = self._run(destinos=self._destinos("2"), check_live=lambda url, item: None)
        self.assertEqual(r["publicado"], "2")
        self.assertEqual(self.api.posts[0]["link"], self.LISTA2)

    def test_pula_item_se_lista_no_ar_nao_tem_o_cartao(self):
        def check(url, item):
            if item == "1":
                raise RuntimeError("cartão ausente")
        r = self._run(destinos=self._destinos("1", "2"), check_live=check)
        self.assertEqual(r["publicado"], "2")
        self.assertNotIn("1", self.saves[-1]["posts"])

    def test_duplicata_pelo_link_de_afiliado(self):
        from escala import publicar
        self.api = ApiFalsa(existentes={publicar.normalize("https://s.shopee.com.br/abc"): "999"})
        r = self._run(destinos=self._destinos("1"), check_live=lambda url, item: None)
        self.assertIsNone(r.get("publicado"))
        self.assertEqual(self.api.posts, [])

    def test_descricao_menciona_lista(self):
        self._run(destinos=self._destinos("1"), check_live=lambda url, item: None)
        descricao = self.api.posts[0]["description"]
        self.assertIn("lista do MiraDesconto", descricao)
        self.assertIn("afiliad", descricao.lower())

    def test_envio_incerto_bloqueia(self):
        estado = {"schemaVersion": 1, "posts": {"9": {"status": "uncertain", "link": "x"}}}
        with self.assertRaises(RuntimeError):
            self._run(estado)
        self.assertEqual(self.api.posts, [])

    def test_limite_diario(self):
        hoje = self.AGORA.isoformat()
        estado = {"schemaVersion": 1, "posts": {str(i): {"status": "published", "at": hoje} for i in range(10, 15)}}
        r = self._run(estado)
        self.assertIsNone(r["publicado"])
        self.assertIn("limite", r["motivo"])
        self.assertEqual(self.api.posts, [])

    def test_publicados_ha_mais_de_24h_nao_contam(self):
        velho = (self.AGORA - __import__("datetime").timedelta(hours=25)).isoformat()
        estado = {"schemaVersion": 1, "posts": {str(i): {"status": "published", "at": velho} for i in range(10, 15)}}
        self.assertEqual(self._run(estado)["publicado"], "1")

    def test_reprovado_nao_publica_e_segue_para_o_proximo(self):
        r = self._run(revisar_fn=lambda k, png, t: {"aprovado": png.endswith(b"2"), "motivos": ["foto borrada"]})
        self.assertEqual(r["publicado"], "2")
        estados = self.saves[-1]["posts"]
        self.assertEqual(estados["1"]["status"], "reprovado")
        self.assertEqual(estados["1"]["motivos"], ["foto borrada"])
        self.assertEqual([p["link"] for p in self.api.posts], ["https://s.shopee.com.br/def"])

    def test_arte_que_falha_pula_para_o_proximo(self):
        def render_falha(item, foto, saida):
            if item["item_id"] == "1":
                raise RuntimeError("Título não coube na arte.")
            Path(saida).write_bytes(b"PNG")
            return Path(saida)
        r = self._run(render_fn=render_falha)
        self.assertEqual(r["publicado"], "2")
        self.assertEqual(self.saves[0]["posts"]["1"]["status"], "reprovado")

    def test_gemini_indisponivel_para_sem_marcar_nada(self):
        with self.assertRaises(RuntimeError):
            self._run(revisar_fn=lambda k, png, t: {"aprovado": False, "motivos": ["revisão indisponível"], "indisponivel": True})
        self.assertEqual(self.saves, [])
        self.assertEqual(self.api.posts, [])

    def test_titulo_com_termo_comercial_e_reprovado(self):
        import escala.publicar as pub
        from unittest.mock import patch
        with patch.object(pub, "titulo_curto", lambda t, k: ("Mouse 50% OFF", "", "")):
            r = self._run()
        self.assertIsNone(r["publicado"])
        self.assertEqual(self.api.posts, [])
        self.assertEqual(self.saves[-1]["posts"]["1"]["status"], "reprovado")

    def test_erro_qualquer_na_arte_nao_trava_a_fila(self):
        def render_falha(item, foto, saida):
            if item["item_id"] == "1":
                raise ValueError("Foto do produto inválida.")
            Path(saida).write_bytes(b"PNG")
            return Path(saida)
        self.assertEqual(self._run(render_fn=render_falha)["publicado"], "2")

    def test_foto_fora_do_ar_vira_imagem_ruim(self):
        def baixar(url):
            if url.endswith("x"):
                raise OSError("offline")
            return _img_bytes(1024, 1024, "JPEG")
        self.rows[1]["image_url"] = "https://cf.shopee.com.br/file/y"
        self.assertEqual(self._run(baixar=baixar)["publicado"], "2")
        self.assertEqual(self.saves[0]["posts"]["1"]["status"], "imagem_ruim")

    def test_registros_vao_junto_com_o_uncertain(self):
        self.rows[1]["image_url"] = "https://cf.shopee.com.br/file/y"
        self._run(baixar=lambda url: _img_bytes(300, 300, "JPEG") if url.endswith("x") else _img_bytes(1024, 1024, "JPEG"))
        self.assertEqual(len(self.saves), 2)  # 1 gravação com imagem_ruim + uncertain, 1 com published
        self.assertEqual(self.saves[0]["posts"]["1"]["status"], "imagem_ruim")
        self.assertEqual(self.saves[0]["posts"]["2"]["status"], "uncertain")

    def test_sem_publicacao_grava_uma_vez_no_fim(self):
        self._run(revisar_fn=lambda k, png, t: {"aprovado": False, "motivos": ["x"]})
        self.assertEqual(len(self.saves), 1)
        self.assertEqual({p["status"] for p in self.saves[0]["posts"].values()}, {"reprovado"})

    def test_post_que_falha_deixa_uncertain(self):
        def explode(token, path, payload=None):
            raise RuntimeError("Pinterest respondeu HTTP 500.")
        self.api.request = explode
        with self.assertRaises(RuntimeError):
            self._run()
        self.assertEqual(self.saves[-1]["posts"]["1"]["status"], "uncertain")

    def test_post_recusado_pelo_pinterest_nao_trava(self):
        from api import PinterestHTTPError

        def recusa(token, path, payload=None):
            raise PinterestHTTPError(429)
        self.api.request = recusa
        with self.assertRaises(RuntimeError):
            self._run()
        self.assertNotIn("1", self.saves[-1]["posts"])  # recusa definitiva: o pin não existe, nada fica incerto

    def test_estado_limpo_depois_de_recusa_volta_a_publicar(self):
        from api import PinterestHTTPError
        self.api.request = lambda token, path, payload=None: (_ for _ in ()).throw(PinterestHTTPError(429))
        with self.assertRaises(RuntimeError):
            self._run()
        self.api = ApiFalsa()
        r = self._run(estado=self.saves[-1])
        self.assertEqual(r["publicado"], "1")

    def test_conferencia_falha_deixa_uncertain(self):
        original = self.api.request

        def outro_destino(token, path, payload=None):
            r = original(token, path, payload)
            return {**r, "link": "https://s.shopee.com.br/outro"} if path == "/pins/111" else r
        self.api.request = outro_destino
        with self.assertRaises(RuntimeError):
            self._run()
        self.assertEqual(self.saves[-1]["posts"]["1"]["status"], "uncertain")

    def test_limite_por_dia_de_brasilia(self):
        from datetime import datetime, timedelta, timezone
        brt = timezone(timedelta(hours=-3))
        ontem_21h10 = datetime(2026, 11, 29, 21, 10, tzinfo=brt)
        hoje_20h50 = datetime(2026, 11, 30, 20, 50, tzinfo=brt)
        estado = {"schemaVersion": 1, "posts": {f"p{i}": {"status": "published", "at": (ontem_21h10 - timedelta(hours=3 * i)).isoformat()} for i in range(5)}}
        self.assertEqual(self._run(estado, agora=hoje_20h50)["publicado"], "1")
        hoje_cedo = datetime(2026, 11, 30, 9, 5, tzinfo=brt)
        estado = {"schemaVersion": 1, "posts": {f"p{i}": {"status": "published", "at": (hoje_cedo + timedelta(minutes=i)).isoformat()} for i in range(5)}}
        self.assertIsNone(self._run(estado, agora=hoje_20h50)["publicado"])

    def test_salvar_estado_tenta_de_novo_se_main_andou_sem_mexer_no_estado(self):
        chamadas = []

        def git(*args):
            chamadas.append(args)
            if args[0] == "push" and sum(1 for c in chamadas if c[0] == "push") == 1:
                raise RuntimeError("non-fast-forward")
            if args[0] == "rev-parse":
                return "blob-igual"
            return ""
        caminho = Path(self.tmp.name) / "estado.json"
        geracoes = []
        gerar = lambda raiz: geracoes.append(raiz) or ["_data/listas_site.json"]
        self.publicar.salvar_estado({"schemaVersion": 1, "posts": {}}, path=caminho, git=git, raiz=Path(self.tmp.name),
                                    gerar=gerar)
        nomes = [c[0] for c in chamadas]
        self.assertEqual(nomes.count("push"), 2)
        self.assertNotIn("rebase", nomes)
        self.assertIn(("reset", "--hard", "origin/main"), chamadas)
        self.assertEqual(len(geracoes), 2)  # lista regenerada também depois de alinhar com a main
        commits = [c for c in chamadas if c[0] == "commit"]
        self.assertEqual(len(commits), 2)
        self.assertTrue(all("_data/listas_site.json" in c and "estado.json" in c for c in commits))

    def test_salvar_estado_desiste_se_outro_mexeu_no_estado(self):
        blobs = iter(["blob-novo", "blob-antigo"])

        def git(*args):
            if args[0] == "push":
                raise RuntimeError("non-fast-forward")
            if args[0] == "rev-parse":
                return next(blobs)
            return ""
        with self.assertRaises(RuntimeError):
            self.publicar.salvar_estado({"schemaVersion": 1, "posts": {}}, path=Path(self.tmp.name) / "e.json", git=git, raiz=Path(self.tmp.name))

    def test_previa_gera_tres_artes(self):
        self.rows.append(linha("6", 2000, url="https://s.shopee.com.br/ghi", title="Mousepad Gamer", keyword="mousepad gamer"))
        r = self._run(publish=False)
        self.assertEqual(r["previas"], ["1", "2", "6"])
        self.assertEqual(sorted(p.name for p in Path(self.tmp.name).glob("pin-*.png")), ["pin-1.png", "pin-2.png", "pin-6.png"])

    def test_imagem_ruim_pula(self):
        self.rows[1]["image_url"] = "https://cf.shopee.com.br/file/y"
        r = self._run(baixar=lambda url: _img_bytes(300, 300, "JPEG") if url.endswith("x") else _img_bytes(1024, 1024, "JPEG"))
        self.assertEqual(self.saves[0]["posts"]["1"]["status"], "imagem_ruim")
        self.assertEqual(r["publicado"], "2")

    def test_link_ja_no_pinterest_nao_duplica(self):
        self.api.existentes = {"https://s.shopee.com.br/abc": "999"}
        r = self._run()
        self.assertEqual(r["publicado"], "2")
        self.assertEqual(self.saves[0]["posts"]["1"], {"status": "existing", "pinId": "999", "link": "https://s.shopee.com.br/abc", "at": self.AGORA.isoformat()})

    def test_previa_nao_publica_nem_salva(self):
        r = self._run(publish=False)
        self.assertEqual(r["previas"][0], "1")
        self.assertEqual(self.api.posts, [])
        self.assertEqual(self.saves, [])
        self.assertTrue((Path(self.tmp.name) / "pin-1.png").exists())

    def test_publish_exige_main_e_variavel_ligada(self):
        import os
        from unittest.mock import patch
        env = {"GITHUB_ACTIONS": "true", "GITHUB_REF": "refs/heads/main", "MIRA_PINTEREST_ESCALA_ENABLED": "false"}
        with patch.dict(os.environ, env, clear=False), patch.object(sys, "argv", ["publicar.py", "--publish"]):
            with self.assertRaises(RuntimeError):
                self.publicar.main()


if __name__ == "__main__":
    unittest.main()
