"""Converter for the five result bases (scripts/quality/notion_linhas.py, 0.1.9): the queue keeps only orientation and
component items, references end the way the panel looks for them, and a clean check marks the bases for notion-entregar.

Synthetic sources only: no real request, document or credential is used.
"""
import contextlib
import io
import json
import re
import sys
from pathlib import Path
from unittest import mock

from test.quality.test_q18_revisao_enxuta import CC, OA, QR, TF, Tmp, base_run, cli, nao, sim  # noqa: E402
from test.quality import q17_fixtures as FX  # noqa: E402

import notion_linhas as NL  # noqa: E402  (QROOT is already on sys.path through the import above)
import notion_results as NR  # noqa: E402
from test.quality.test_q19_notion_saida import REQUEST  # noqa: E402

EXEC_URL = "https://www.notion.so/Execucao-0123456789abcdef0123456789abcdef"


def run_main(*argv) -> tuple[int, dict]:
    buf = io.StringIO()
    code = 0
    with mock.patch.object(sys, "argv", ["notion_linhas.py", *argv]), contextlib.redirect_stdout(buf), \
            mock.patch.object(sys.stdout, "reconfigure", create=True):
        try:
            NL.main()
        except SystemExit as e:
            code = e.code or 0
    return code, json.loads(buf.getvalue())


class ConverterTest(Tmp):
    def setUp(self):
        super().setUp()
        self.pasta = self.dir / "analise"
        self.run = base_run(self.pasta, "execucao")  # low confidence on EL1 puts an orientation in the queue
        OA.register(self.run, [sim("EL1", conf=60), nao("EL2"), sim("AC1", quote=FX.ORIENT_P2), sim("PA1", "DOC-2:par2", FX.GESTAO_P1), nao("PA2")])
        CC.run(self.run)
        assert QR.write(self.run)["ok"]
        TF.fill(self.run)

    def filhas(self):
        return NL.fase_filhas(self.pasta, EXEC_URL, 25)

    def test_queue_reference_ends_the_way_the_panel_looks_for_it(self):
        self.assertEqual(NL.chave_fila({"tipo": "componente", "referencia": "C001 Robótica"}), "C001")
        self.assertEqual(NL.chave_fila({"tipo": "componente", "referencia": QR.MATRIX_REF}), "MATRIZ")
        self.assertEqual(NL.chave_fila({"tipo": "componente", "referencia": "ICE Práticas Experimentais"}), "ICE-PRATICAS-EXPERIMENTAIS")
        self.assertEqual(NL.chave_fila({"tipo": "orientacao", "referencia": "EL2"}), "EL2")
        self.assertEqual(NL.titulo_fila({"tipo": "componente", "referencia": QR.MATRIX_REF}), "Matriz curricular (seleção, hora-aula e totais)")

    def test_general_decisions_never_reach_the_queue(self):
        fila = [{"tipo": "decisao", "referencia": "X", "ordem": 1}, {"tipo": "orientacao", "referencia": "EL2", "ordem": 2},
                {"tipo": "conflito", "referencia": "Y", "ordem": 3}, {"tipo": "componente", "referencia": "C001 A", "ordem": 4}]
        dentro, fora = NL.separar_fila(fila)
        self.assertEqual([(f["tipo"], f["ordem"]) for f in dentro], [("orientacao", 1), ("componente", 2)])
        self.assertEqual([f["tipo"] for f in fora], ["decisao", "conflito"])
        with self.assertRaises(SystemExit):
            NL.linhas_fila([{"tipo": "decisao", "referencia": "X", "ordem": 1, "prioridade": 1}], {"execucao": {"uf": "MG", "ano": 2026}}, "P", EXEC_URL)

    def test_batches_carry_only_orientation_and_component_items(self):
        ind = self.filhas()
        fila = cli("revisao-fila", str(self.run / "resultado_qualidade.v1.json"))["data"]["fila"]
        self.assertEqual(ind["esperado"]["fila"], len(fila))
        self.assertEqual(ind["fora_da_fila"], [])
        rows = [p["properties"] for lote in ind["lotes"] if lote["base"] == "fila"
                for p in json.loads((self.pasta / "notion" / lote["arquivo"]).read_text(encoding="utf-8"))["pages"]]
        self.assertEqual(len(rows), len(fila))
        self.assertTrue(rows)
        self.assertEqual({r["Tipo"] for r in rows} - {"orientacao", "componente"}, set())
        refs = [r["Referência"] for r in rows]
        self.assertEqual(len(refs), len(set(refs)))
        for r in refs:
            self.assertRegex(r, r"-G-(ORIENTACAO-[A-Z]+\d+|COMPONENTE-(C\d{3}|MATRIZ|ICE-[A-Z0-9-]+))$")
        self.assertEqual([r["Ordem"] for r in rows], list(range(1, len(rows) + 1)))

    def check_files(self, ind, text_problems=None):
        nd = self.pasta / "notion"
        (nd / "res_totais.json").write_text(json.dumps([ind["conferencia"]]), encoding="utf-8")
        args = ["conferir", "--pasta", str(self.pasta), "--notion", str(nd / "res_totais.json")]
        for b in NL.CAMPOS_TEXTO:
            f = nd / f"res_texto_{b}.json"
            f.write_text(json.dumps((text_problems or {}).get(b, [])), encoding="utf-8")
            args += [f"--texto-{b}", str(f)]
        return run_main(*args)

    def test_clean_check_marks_the_five_bases_for_delivery(self):
        NR.start(self.run, REQUEST)
        ind = self.filhas()
        code, out = self.check_files(ind)
        self.assertEqual(code, 0)
        self.assertTrue(out["ok"])
        self.assertEqual(out["estado_notion"], "bases marcadas como conferidas")
        est = json.loads((self.run / "notion_saida.json").read_text(encoding="utf-8"))
        self.assertEqual({b: v["status"] for b, v in est["bases"].items()}, {b: "confirmada" for b in NR.BASES})
        self.assertEqual(est["bases"]["fila"]["linhas"], ind["esperado"]["fila"])
        self.assertEqual(est["execucao_page_id"], "01234567-89ab-cdef-0123-456789abcdef")
        d = NR.delivery(self.run)
        self.assertEqual(d["bases_pendentes"], [])
        self.assertFalse(d["pronta"])  # the filled template is still to be published on the request

    def test_a_text_difference_marks_nothing(self):
        NR.start(self.run, REQUEST)
        ind = self.filhas()
        code, out = self.check_files(ind, {"fila": [{"chave": "X", "problema": "texto"}]})
        self.assertEqual(code, 1)
        self.assertFalse(out["ok"])
        self.assertNotIn("estado_notion", out)
        est = json.loads((self.run / "notion_saida.json").read_text(encoding="utf-8"))
        self.assertNotEqual(est["bases"]["fila"]["status"], "confirmada")

    def test_without_start_or_with_a_changed_result_nothing_is_marked(self):
        ind = self.filhas()
        self.assertIn("rode notion-iniciar", NL.marcar_conferidas(self.pasta))
        NR.start(self.run, REQUEST)
        st = json.loads((self.run / "notion_saida.json").read_text(encoding="utf-8"))
        st["resultado_sha256"] = "0" * 64
        (self.run / "notion_saida.json").write_text(json.dumps(st), encoding="utf-8")
        self.assertIn("nada marcado", NL.marcar_conferidas(self.pasta))
        self.assertTrue(ind["sql_texto"])

    def test_plugin_version_comes_from_the_manifest(self):
        manifest = json.loads((NL.HERE.parents[1] / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(NL.versao_plugin(), manifest["version"])
        self.assertTrue(re.fullmatch(r"\d+\.\d+\.\d+", NL.versao_plugin()))
