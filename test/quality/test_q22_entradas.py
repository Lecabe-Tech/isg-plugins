"""Check of the downloaded inputs before the analysis (lesson of MG 2027, QUA-18): missing, empty, cut or error-page files."""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "plugins" / "isg-model-alignment" / "scripts" / "quality"))

import input_check as IC  # noqa: E402
import resultado_qualidade as CLI  # noqa: E402
from test.quality import q17_fixtures as FX  # noqa: E402


def cli(*argv) -> dict:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        CLI.main(list(argv) + ["--json"])
    return json.loads(buf.getvalue())


class InputCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name) / "entradas"
        self.dir.mkdir()
        FX.orientations_pdf(self.dir / "Documento Orientador 2027.pdf")
        FX.template_xlsx(self.dir / "Template Cluster 2.xlsx")
        self.expected = [{"nome": "Documento Orientador 2027.pdf", "papel": "estado"}, {"nome": "Template Cluster 2.xlsx", "papel": "template"}]

    def tearDown(self):
        self.tmp.cleanup()

    def codes(self, name, expected=None):
        r = IC.check(self.dir, expected)
        return [p["codigo"] for c in r["arquivos"] if c["nome"] == name for p in c["problemas"]]

    def test_good_inputs_can_start(self):
        r = IC.check(self.dir, self.expected)
        self.assertTrue(all(c["ok"] and len(c["sha256"]) == 64 for c in r["arquivos"]))
        self.assertEqual((r["pode_iniciar"], r["faltando"], r["o_que_falta"]), (True, [], []))
        self.assertEqual(r["essenciais"]["estado"], 1)

    def test_error_page_saved_under_the_document_name(self):
        # what the signed link of QUA-18 returned: a text answer ("sem acesso"), saved as the PDF
        (self.dir / "Documento Orientador 2027.pdf").write_text('{"error": "sem acesso"}', encoding="utf-8")
        self.assertEqual(self.codes("Documento Orientador 2027.pdf"), ["NAO_E_O_DOCUMENTO"])
        (self.dir / "Documento Orientador 2027.pdf").write_text("<!DOCTYPE html><html><body>Access Denied</body></html>", encoding="utf-8")
        r = IC.check(self.dir, self.expected)
        self.assertFalse(r["pode_iniciar"])
        self.assertIn("nenhum documento do estado", r["o_que_falta"][0])

    def test_empty_and_cut_files(self):
        pdf = self.dir / "Documento Orientador 2027.pdf"
        whole = pdf.read_bytes()
        pdf.write_bytes(whole[: len(whole) // 2])
        self.assertEqual(self.codes(pdf.name), ["ARQUIVO_CORTADO"])
        pdf.write_bytes(b"")
        self.assertEqual(self.codes(pdf.name), ["ARQUIVO_VAZIO"])
        xlsx = self.dir / "Template Cluster 2.xlsx"
        data = xlsx.read_bytes()
        xlsx.write_bytes(data[: len(data) // 2])
        self.assertEqual(self.codes(xlsx.name), ["ARQUIVO_CORTADO"])

    def test_missing_file_and_wrong_size(self):
        size = (self.dir / "Documento Orientador 2027.pdf").stat().st_size
        expected = [{"nome": "Documento Orientador 2027.pdf", "papel": "estado", "tamanho": size + 10},
                    {"nome": "Anexo XVII.pdf", "papel": "matriz"}, {"nome": "Template Cluster 2.xlsx", "papel": "template"}]
        r = IC.check(self.dir, expected)
        self.assertEqual([m["nome"] for m in r["faltando"]], ["Anexo XVII.pdf"])
        self.assertEqual(self.codes("Documento Orientador 2027.pdf", expected), ["TAMANHO_DIFERENTE"])
        self.assertFalse(r["pode_iniciar"])  # the only state document is not whole

    def test_a_secondary_file_missing_does_not_stop_the_analysis(self):
        expected = self.expected + [{"nome": "Anexo XVII.pdf", "papel": "matriz"}]
        out = cli("entradas-conferir", "--entradas", str(self.dir), "--esperados", self._write(expected))
        self.assertEqual((out["ok"], out["code"]), (True, "ENTRADAS_COM_PENDENCIA"))
        self.assertTrue(out["data"]["pode_iniciar"])
        self.assertIn("Anexo XVII.pdf", out["message"])

    def test_cli_blocks_without_the_state_document(self):
        (self.dir / "Documento Orientador 2027.pdf").unlink()
        out = cli("entradas-conferir", "--entradas", str(self.dir), "--esperados", self._write(self.expected))
        self.assertEqual((out["ok"], out["code"]), (False, "ENTRADAS_INSUFICIENTES"))
        self.assertIn("NÃO pode começar", out["message"])
        ok = cli("entradas-conferir", "--entradas", str(self.dir))
        self.assertEqual((ok["ok"], ok["code"]), (True, "ENTRADAS_CONFERIDAS"))  # without the list only the bytes are checked
        self.assertIn("Sem a lista de esperados", ok["message"])

    def test_hash_recorded_at_download_must_match(self):
        pdf = self.dir / "Documento Orientador 2027.pdf"
        (self.dir / "origem.json").write_text(json.dumps([{"nome": pdf.name, "origem": "notion", "sha256": "0" * 64}]), encoding="utf-8")
        self.assertEqual(self.codes(pdf.name), ["HASH_DIFERENTE"])
        self.assertNotIn("origem.json", [c["nome"] for c in IC.check(self.dir)["arquivos"]])

    def test_invalid_expected_list(self):
        out = cli("entradas-conferir", "--entradas", str(self.dir), "--esperados", self._write([{"nome": "x.pdf", "papel": "outro"}]))
        self.assertEqual((out["ok"], out["code"]), (False, "ESPERADOS_INVALIDOS"))

    def _write(self, expected) -> str:
        p = Path(self.tmp.name) / "esperados.json"
        p.write_text(json.dumps(expected, ensure_ascii=False), encoding="utf-8")
        return str(p)


if __name__ == "__main__":
    unittest.main()
