"""Ranking comercial: sem rede, sem dado inventado e sem comissão publicada."""
import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "integracoes/shopee"))
import ranking  # noqa: E402
from afiliados import ApiError  # noqa: E402

AGORA = datetime(2026, 12, 17, 12, tzinfo=timezone.utc)


def linha(item, preco="20.00", kw="comedouro pet", vendas=1000, checked="2026-12-17T10:00:00+00:00"):
    return {"item_id": item, "shop_id": "9", "keyword": kw, "price_min_brl": preco, "price_max_brl": preco,
            "sales": vendas, "checked_at": checked, "affiliate_url": "https://s.shopee.com.br/a" + item}


class Api:
    def __init__(self, conversao=True):
        self.conversao, self.links = conversao, []

    def call(self, op, campos, mutation=False, **args):
        if op == "conversionReport":
            if not self.conversao:
                raise ApiError("falhou")
            return {"nodes": [{"orders": [
                {"orderStatus": "COMPLETED", "items": [{"itemId": 1, "qty": 3}]},
                {"orderStatus": "CANCELLED", "items": [{"itemId": 2, "qty": 9}]}]}], "pageInfo": {}}
        if op == "generateShortLink":
            self.links.append(args["input"])
            return {"shortLink": "https://s.shopee.com.br/novo"}
        if args["itemId"] == 3:
            return {"nodes": []}
        return {"nodes": [{"itemId": args["itemId"], "shopId": 9, "priceMin": "18", "priceMax": "22", "sales": 50,
                           "ratingStar": "4.9", "commission": "7.77", "shopType": [1]}]}


class RankingTest(unittest.TestCase):
    def test_pesos_somam_100_e_dado_ausente_vale_zero(self):
        self.assertEqual(sum(ranking.PESOS.values()), 100)
        self.assertEqual(ranking.nota({"idade_h": 1}, None), 0)
        cheio = {"preco": 5, "vendas": 20000, "avaliacao": 5, "oficial": True, "comissao_rs": 50,
                 "conversoes": 5, "idade_h": 1}
        self.assertEqual(ranking.nota(cheio, 20), 100)
        self.assertEqual(ranking.nota({**cheio, "idade_h": 40}, 20), 50)

    def test_cada_criterio_melhora_a_nota(self):
        base = {"preco": 20, "vendas": 100, "avaliacao": 4.5, "comissao_rs": 2, "conversoes": 0, "idade_h": 1}
        for melhora in ({"preco": 12}, {"vendas": 5000}, {"avaliacao": 4.9}, {"comissao_rs": 9}, {"conversoes": 2}):
            self.assertGreater(ranking.nota({**base, **melhora}, 20), ranking.nota(base, 20), melhora)

    def test_coleta_nao_expoe_comissao_nem_conversao(self):
        api, linhas = Api(), [linha("1"), linha("2"), linha("3")]
        coleta = ranking.coletar(api, linhas, {"2": "https://s.shopee.com.br/antigo"}, pausa=0)
        novas, publico = ranking.montar(linhas, coleta, {}, AGORA)
        texto = json.dumps([coleta, novas, publico])
        for proibido in ("7.77", "comissao\": 7", "_comissao", "_conversoes"):
            self.assertNotIn(proibido, texto)
        self.assertEqual(len(api.links), 1)  # o link existente é preservado
        self.assertIn('subIds: ["site", "comedouropet"]', api.links[0])
        self.assertEqual(novas[0]["price_min_brl"], "18.00")
        self.assertEqual(novas[2], linhas[2])  # sem confirmação, nada muda
        self.assertGreater(publico["itens"]["1"]["nota"], publico["itens"]["2"]["nota"])  # conversão real

    def test_relatorio_indisponivel_nao_derruba_ranking(self):
        coleta = ranking.coletar(Api(conversao=False), [linha("1")], {}, pausa=0)
        self.assertEqual(list(coleta["itens"]), ["1"])

    def test_sem_nenhuma_confirmacao_preserva_o_anterior(self):
        with self.assertRaises(ApiError):
            ranking.coletar(Api(), [linha("3")], {}, pausa=0)

    def test_destaque_exige_preco_valido_e_um_por_grupo(self):
        linhas = [linha("1"), linha("2"), linha("4", kw="bolsa feminina", checked="2026-11-10T00:00:00+00:00")]
        _, publico = ranking.montar(linhas, {"itens": {}}, {}, AGORA)
        self.assertEqual(len(publico["destaques"]), 1)
        self.assertEqual(set(publico["ordem"]), {"comedouro pet", "bolsa feminina"})

    def test_arquivo_publicado(self):
        dados = json.loads((ROOT / "_data/shopee_ranking.json").read_text(encoding="utf-8"))
        for item in dados["itens"].values():
            self.assertLessEqual(set(item), {"nota", "avaliacao", "oficial", "link_site"})
            self.assertTrue(0 <= item["nota"] <= 100)
            self.assertNotEqual(item.get("avaliacao"), 0, "produto sem avaliações não pode exibir nota zero")


class CategoriasTest(unittest.TestCase):
    def test_toda_palavra_coletada_tem_categoria(self):
        deps = json.loads((ROOT / "_data/shopee_categorias.json").read_text(encoding="utf-8"))
        chaves = [g["keyword"] for d in deps for g in d["grupos"]]
        self.assertEqual(len(chaves), len(set(chaves)))
        publicados = {r["keyword"] for r in json.loads((ROOT / "_data/shopee_gamer_publicados.json").read_text(encoding="utf-8"))}
        coleta = (ROOT / ".github/workflows/shopee-afiliados.yml").read_text(encoding="utf-8")
        agendadas = {k.strip() for k in coleta.split("KEYWORDS: ")[1].split("\n")[0].split(",")}
        self.assertEqual((publicados | agendadas) - set(chaves), set())

    def test_interface_nao_assume_gaming(self):
        js = (ROOT / "interface.js").read_text(encoding="utf-8")
        self.assertNotIn("|| 'Gaming'", js)
        self.assertIn("p.siteCategory || SHOPEE_UNMAPPED", js)

    def test_filtro_nao_esconde_bebedouro_nem_organizador(self):
        js = (ROOT / "interface.js").read_text(encoding="utf-8")
        self.assertNotIn("|bebe|", js)
        self.assertNotIn("shampoo", js)


if __name__ == "__main__":
    unittest.main()
