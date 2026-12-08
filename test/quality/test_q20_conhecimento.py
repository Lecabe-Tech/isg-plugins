"""Decision of 07/12/2026: no general decisions in the review queue. Decisions that change an orientation or the matrix
live in the agent's knowledge base (Notion); the agent applies an APPROVED record that settles a question, citing it,
and without a record the doubt stays in the affected orientation or component (synthetic sources)."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QROOT = ROOT / "plugins" / "isg-model-alignment" / "scripts" / "quality"
sys.path.insert(0, str(QROOT))
import conhecimento as KB  # noqa: E402
import cross_check as CC  # noqa: E402
import ice_config as ICE  # noqa: E402
import matrix_analysis as MA  # noqa: E402
import notion_results as NR  # noqa: E402
import orientation_analysis as OA  # noqa: E402
import quality_result as QR  # noqa: E402
import quality_run as RUN  # noqa: E402
import source_resolver as SR  # noqa: E402
from test.quality import q17_fixtures as FX  # noqa: E402
from test.quality.test_q17_ce import RangeTest  # noqa: E402
from test.quality.test_q17_result import full_cycle  # noqa: E402

CLI = [sys.executable, str(QROOT / "resultado_qualidade.py")]
URL = "https://app.notion.com/p/%s"


def record(n, titulo, status="Aprovado", uf=None, ano=None):
    return {"url": URL % (f"{n:032x}"), "conhecimento": titulo, "status": status, "categoria": "Regra de processamento", "etapa": "Matriz curricular",
            "uf": uf, "ano": ano, "orientacao": titulo, "contexto": "sintético", "fonte": "analista", "atualizado_em": "2026-12-07"}


def queue_types(r):
    return {i["tipo"] for i in QR.review_queue(r)}


class SnapshotTest(unittest.TestCase):
    def test_only_approved_records_of_the_uf_and_year_are_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = full_cycle(Path(tmp))  # MG 2026
            m = RUN.load_manifest(run)
            rows = {"results": [record(1, "Geral aprovado"), record(2, "Da UF", uf=m["uf"], ano=m["ano"]), record(3, "Em revisão", status="Em revisão"),
                                record(4, "Outra UF", uf="CE"), record(5, "Outro ano", ano=2025), record(6, "Arquivado", status="Arquivado")]}
            r = KB.register(run, rows)
            self.assertEqual(r["registros"], 2)
            self.assertEqual(len(r["descartados"]), 4)
            with self.assertRaises(KB.KnowledgeError) as e:  # a record that is not approved never decides
                KB.apply(run, URL % f"{3:032x}", "matriz_vigente")
            self.assertEqual(e.exception.code, "REGISTRO_NAO_APROVADO")
            KB.apply(run, URL % f"{2:032x}", "matriz_vigente")
            r2 = KB.register(run, {"results": [record(1, "Geral aprovado")]})  # the record was archived since: its application goes away
            self.assertEqual(r2["aplicacoes_removidas"], ["matriz_vigente (Da UF)"])

    def test_query_is_read_only_and_filtered(self):
        q = KB.query("CE", 2026)
        self.assertTrue(q["query"].startswith("SELECT"))
        self.assertIn("\"Status\" = 'Aprovado'", q["query"])
        self.assertIn("'CE'", q["query"])
        self.assertEqual(q["data_source_urls"], ["collection://4223eb42-d128-8137-af15-000b5c17f5f3"])

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = full_cycle(Path(tmp))
            (run / KB.FILE).unlink()  # full_cycle already records an empty consultation
            j = lambda *a: json.loads(subprocess.run(CLI + list(a) + ["--json"], capture_output=True, text=True, encoding="utf-8").stdout)  # noqa: E731
            self.assertEqual(j("conhecimento-status", "--pasta", str(run))["code"], "NAO_CONSULTADA")
            self.assertEqual(j("conhecimento-consulta", "--pasta", str(run))["code"], "CONSULTA_PRONTA")
            resp = Path(tmp) / "kb.json"
            resp.write_text(json.dumps([record(7, "Matriz MG 2026 vigente", uf="MG", ano=2026)]), encoding="utf-8")
            self.assertEqual(j("conhecimento-registrar", "--pasta", str(run), str(resp))["data"]["registros"], 1)
            out = j("conhecimento-aplicar", "--pasta", str(run), "--registro", URL % f"{7:032x}", "--tema", "valor_faixa", "--alvo", "*", "--valor", "3 a 4")
            self.assertEqual(out["code"], "VALOR_INVALIDO")
            out = j("conhecimento-aplicar", "--pasta", str(run), "--registro", URL % f"{7:032x}", "--tema", "matriz_vigente")
            self.assertTrue(out["ok"], out)
            self.assertEqual(len(j("conhecimento-status", "--pasta", str(run))["data"]["aplicacoes"]), 1)


class RangeKnowledgeTest(unittest.TestCase):
    setUp, tearDown, prop = RangeTest.setUp, RangeTest.tearDown, RangeTest.prop

    def _kb(self, *apps):
        KB.register(self.run, {"results": [record(9, "CE: faixa usa o máximo"), record(10, "Matriz vigente")]})
        for a in apps:
            KB.apply(self.run, **a)

    def test_without_record_the_range_stays_in_its_component(self):
        MA.register(self.run, self.prop())
        r = QR.write(self.run)["resultado"]
        q = QR.review_queue(r)
        self.assertEqual(queue_types(r), {"componente"} | ({"orientacao"} & queue_types(r)))
        lp = next(i for i in q if i["referencia"] == "C001 Língua Portuguesa")
        self.assertIn("Matrizes da escola (sintético)", lp["decisao"])  # where to look
        self.assertIn("base de conhecimento", lp["decisao"])
        self.assertTrue(any(i["referencia"].startswith("MATRIZ ") and "vigente" in i["decisao"] for i in q))  # selection doubt: in the matrix item

    def test_approved_record_decides_the_range_and_the_matrix_in_force(self):
        MA.register(self.run, self.prop())
        self._kb({"registro": URL % f"{9:032x}", "tema": "valor_faixa", "alvo": "*", "valor": "maximo"},
                 {"registro": URL % f"{10:032x}", "tema": "matriz_vigente", "valor": "matriz 9h propedêutica"})
        w = QR.write(self.run)
        self.assertTrue(w["ok"], w["validacao"])
        r = w["resultado"]
        cell = r["matriz"]["componentes"][0]["aulas_semanais"]["serie1"]
        self.assertEqual((cell["status"], cell["valor"]), ("verificado", 5))
        self.assertIn("Base de conhecimento", cell["motivo"])
        self.assertIn("CE: faixa usa o máximo", cell["motivo"])
        self.assertEqual(r["matriz"]["completude"]["celulas_em_faixa"], 0)
        codes = {p["codigo"] for p in r["pendencias"]}
        self.assertNotIn("VALOR_EM_FAIXA", codes)
        self.assertNotIn("MATRIZ_NAO_CONFIRMADA", codes)
        sel = r["matriz"]["selecao"]
        self.assertEqual(sel["confirmacao"]["autor"], KB.PREFIX)
        self.assertIn("Matriz vigente", sel["confirmacao"]["motivo"])
        refs = [i["referencia"] for i in QR.review_queue(r)]
        self.assertNotIn("C001 Língua Portuguesa", [x for x in refs if "faixa" in x])
        row = NR._component_row(r, r["matriz"]["componentes"][0], r["referencias"]["template"]["classificacoes"], ["x"])
        self.assertEqual(row["Aulas 1ª série"], 5)
        self.assertIn("base de conhecimento", row["Justificativa"])

    def test_record_value_outside_the_printed_ends_is_not_applied(self):
        MA.register(self.run, self.prop())
        self._kb({"registro": URL % f"{9:032x}", "tema": "valor_faixa", "alvo": "Língua Portuguesa", "valor": "3"})
        sec, _ = MA.section(self.run)
        c = sec["componentes"][0]
        self.assertEqual(c["aulas_semanais"]["serie1"]["status"], "faixa")
        self.assertTrue(any("não é um dos extremos" in m for m in c["motivos"]))


class ConflictAndCodesKnowledgeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.run = full_cycle(Path(self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def test_ice_requires_matrix_does_not_offer(self):
        CC.register(self.run, [{"tipo": "exigencia_normativa", "componente": "Química", "ciclo": {"uf": "MG", "ano": 2026, "modelo": "9h"},
                                "unidade": "DOC-5:matriz_referencial_ICE!A3", "trecho_literal": "Química"}])
        r = QR.build(self.run)
        open_ = [c for c in r["consistencia"]["conflitos"] if c["resolucao_pendente"]]
        self.assertTrue(open_)
        ent = open_[0]["entidade"]
        q = QR.review_queue(r)
        self.assertEqual(queue_types(r), {"componente"} | ({"orientacao"} & queue_types(r)))
        self.assertIn(f"ICE {ent}", [i["referencia"] for i in q])
        KB.register(self.run, {"results": [record(11, "ICE prevê, matriz não oferece: registrar como não ofertado")]})
        KB.apply(self.run, URL % f"{11:032x}", "normativo_vs_oferta", "*", "Registrar como não ofertado; não é conflito da matriz.")
        r = QR.build(self.run)
        closed = [c for c in r["consistencia"]["conflitos"] if c["entidade"] == ent]
        self.assertFalse(closed[0]["resolucao_pendente"])
        self.assertIn("Base de conhecimento", closed[0]["detalhe"])
        self.assertNotIn(f"ICE {ent}", [i["referencia"] for i in QR.review_queue(r)])
        self.assertNotIn("CONFLITO_PENDENTE", {p["codigo"] for p in r["pendencias"]})

    def test_unreconciled_codes_go_to_each_orientation_until_a_record_defines_them(self):
        refs = SR.read_json(self.run / "referencias.json")
        tpl = refs["template"]["codigos"]["pedagogicas"]
        tpl.append({"codigo": "AC9", "texto": "Orientação só do template (sintética)."})
        SR.write_json(self.run / "referencias.json", refs)
        r = QR.build(self.run)
        self.assertEqual(r["orientacoes"]["codigos"]["status"], "nao_reconciliado")
        q = QR.review_queue(r)
        ac9 = next(i for i in q if i["referencia"] == "AC9")
        self.assertEqual(ac9["tipo"], "orientacao")
        self.assertTrue(ac9["motivos"][0].startswith(OA.APPLICABILITY_DOUBT))
        self.assertEqual(queue_types(r) - {"orientacao", "componente"}, set())
        rows = [o for o in r["orientacoes"]["pedagogicas"] if o["codigo"] == "AC9"]
        self.assertTrue(rows[0]["revisar"])
        codes = {o["codigo"] for k in OA.TYPES for o in r["orientacoes"][k]}
        KB.register(self.run, {"results": [record(12, "Códigos aplicáveis MG")]})
        ped = sorted(c for c in codes if any(o["codigo"] == c for o in r["orientacoes"]["pedagogicas"]) and c != "AC9")
        ges = sorted(o["codigo"] for o in r["orientacoes"]["gestao"])
        KB.apply(self.run, URL % f"{12:032x}", "codigos_aplicaveis", None, json.dumps({"pedagogicas": ped, "gestao": ges}))
        r = QR.build(self.run)
        self.assertEqual(r["orientacoes"]["codigos"]["status"], "reconciliado_por_mapeamento_aprovado")
        self.assertIn("Base de conhecimento", r["orientacoes"]["codigos"]["autoridade"])
        self.assertNotIn("AC9", [i["referencia"] for i in QR.review_queue(r)])
        self.assertNotIn("CODIGOS_NAO_RECONCILIADOS", {p["codigo"] for p in r["pendencias"]})


class GovernanceTest(unittest.TestCase):
    def test_governance_checks_are_configuration_not_queue(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = full_cycle(Path(tmp))
            r = QR.build(run)
            r["pendencias"] += [{"codigo": "REFERENCIAL_NAO_HOMOLOGADO", "frente": "geral", "detalhe": "sem homologação", "fonte_id": None, "bloqueia_completude": True},
                                {"codigo": "REGRA_NAO_HOMOLOGADA", "frente": "matriz", "detalhe": "regra x", "fonte_id": None, "bloqueia_completude": True},
                                {"codigo": "FONTE_AUSENTE", "frente": "entradas", "detalhe": "doc y", "fonte_id": "DOC-1", "bloqueia_completude": True}]
            self.assertEqual(QR.review_queue(r), QR.review_queue(QR.build(run)))  # nothing of it in the queue
            g = QR.grouped_review_queue(r)
            self.assertEqual([c["codigo"] for c in g["configuracao"]], ["REFERENCIAL_NAO_HOMOLOGADO", "REGRA_NAO_HOMOLOGADA"])
            self.assertEqual([c["codigo"] for c in g["entradas"]], ["FONTE_AUSENTE"])
            md = QR.summary_md(r)
            self.assertIn("## Configuração da Qualidade (uma vez, fora da fila)", md)
            body = NR.execution_body(r)
            self.assertNotIn("Decisões gerais", body)
            self.assertIn("REGRA_NAO_HOMOLOGADA", body)

    def test_rule_approval_is_a_one_time_configuration(self):
        sha = "1d5535d0b7e7801ef0d3836750f16a6086b7f707e3d04926b91b5c86123fe38d"
        cfg = {"versao": "ICE 2026", "aprovado_por": "Qualidade", "data": "2026-12-07",
               "regras": ICE.approved_rules({"aprovado_por": "Qualidade", "data": "2026-12-07", "regras_homologadas": [{"formula_sha256": sha}]})}
        with unittest.mock.patch.object(ICE, "configured", return_value=True), unittest.mock.patch.object(ICE, "load", return_value=cfg):
            m = ICE.fill_manifest({"entradas": {"referencial_ice": [{"uri": "x"}]}}, "pasta")
        self.assertEqual(m["regras_homologadas"], [{"formula_sha256": sha, "aprovado_por": "Qualidade", "data": "2026-12-07", "observacao": None}])
        self.assertNotIn("configuracao_ice", m)
        with self.assertRaises(ICE.IceConfigError):
            ICE.approved_rules({"regras_homologadas": [{"formula_sha256": "abc"}]})


class NotionQueueTest(unittest.TestCase):
    def test_queue_rows_never_decisao_or_conflito(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = full_cycle(Path(tmp))
            r = QR.build(run)
            r["consistencia"]["conflitos"].append({"codigo": "NORMATIVO_VS_OFERTA", "gravidade": "media", "predicado": "p", "entidade": "Eletivas",
                                                   "valores": [], "fontes": [], "resolucao_pendente": True, "detalhe": "sintético"})
            rows = NR._queue_rows(r, ["exec"])
            self.assertTrue(rows)
            self.assertEqual({x["Tipo"] for x in rows} - set(NR.QUEUE_TYPES), set())
            bad = copy.deepcopy(QR.grouped_review_queue(r)["grupos"][0])
            bad["tipo"] = "decisao"
            with self.assertRaises(NR.NotionOutputError):
                NR._queue_type(bad)


if __name__ == "__main__":
    unittest.main()
