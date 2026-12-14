"""Filled copy of the cluster template from the validated result (lesson of the CE 2026 pilot).

The analysts work in the cluster template: one line per orientation with Sim or Não and an observation, and the matrix
tab of the UF. Counts in a summary do not replace that view. This module writes a COPY of the template the analyst sent
(the bytes kept in the run folder), changing only:
  * tabs 1.1 and 1.2: the whole block of the UF and year (the value column and EVERY observation column after it, found
    from the headers, never from fixed letters): Sim / Não / Pendente per line and the observation
    'Pág. X (documento): "trecho"' / '[Revisar: confiança X%]' in the first observation column; the other observation
    columns of the block are emptied;
  * the UF matrix tab: the component table (name, 1ª-3ª série, classification), the class-hour minutes, the validity year
    and the general observation cell (below "Observações"), which receives the plugin notes. A range stays as text
    ('3 ou 4'); lines with the same name and classification are added up, the way the analysts fill the template.
    Every typed value of the analysts in the table area is emptied; the template formulas (element totals and the
    "Observações" column of the element block) are kept;
  * A template that arrives already filled for the UF and year (lesson of the MG 2026 rerun: comments of the analysts
    survived next to the plugin answers) is reported: nothing of that fill stays in the copy, and it can be compared
    with the result by the `paridade` command;
  * cells that need a human decision are highlighted in yellow, from the review state recorded in the result (`revisar`,
    pending, not verified), never from the confidence alone; formulas are recalculated when Excel opens the file;
  * a current field without a result (class-hour minutes, validity year, an orientation without a decision) is written
    empty and yellow: it never keeps the previous cycle's value;
  * a new cycle (lesson of MG 2027, QUA-18): the cluster template never brings the column of a year that has not been
    analysed yet. The copy always shows TWO years of the UF, the analysed one and the one before it, as the analysts
    keep the template (rule of 14/12/2026: a template with 2025 and 2026, asked for 2027, comes out with 2026 and 2027):
      - the tab has two or more years of the UF: the blocks are REUSED. The most recent year moves to the block of the
        year before it (answers and observations copied as they are), its own block receives the new year, and the
        results of the oldest year leave the copy. Only headers and values change: no column is created or shifted.
        Blocks of still older years are emptied and hidden. The record lists it in `blocos_reaproveitados`;
      - the tab has a single year of the UF: the block of the new year is CREATED after the last used column (nothing
        is shifted, so no formula, merge or validation of the template moves): the UF label, the year and one
        observation column, with the styles, width, list validation and conditional format of that year. The record
        lists it in `blocos_criados`.
    Both are valid deliveries and are told in the warnings;
  * when the UF itself is missing in tab 1.1 or 1.2 (template of another cluster) or the UF matrix layout is missing, the
    copy is still written for inspection, but it is NOT a valid delivery: `template_preenchido.json` records
    `entrega_valida: false` and the reasons, and the Notion publication refuses it.
Everything else (other UFs, styles, lists, drawings, formulas) is copied byte for byte. Standard library only: the
workbook is a zip of XML and only the touched parts are rewritten. Nothing is written to the central base or SharePoint.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import document_normalizer as DN
import quality_policy as QP
import quality_result as QR
import source_resolver as SR
import template_rules as TR

YELLOW = "FFFFE699"
MIN_CONF = QP.QUALITY_MIN_CONFIDENCE
RECORD_FILE = "template_preenchido.json"


class FillError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# ---------------- workbook parts ----------------

def _sheet_paths(z: zipfile.ZipFile) -> dict:
    """{sheet name: part path inside the zip}."""
    wb = z.read("xl/workbook.xml").decode("utf-8")
    rels = z.read("xl/_rels/workbook.xml.rels").decode("utf-8")
    targets = {m.group(1): m.group(2) for m in re.finditer(r'<Relationship\b[^>]*?Id="([^"]+)"[^>]*?Target="([^"]+)"', rels)}
    targets.update({m.group(2): m.group(1) for m in re.finditer(r'<Relationship\b[^>]*?Target="([^"]+)"[^>]*?Id="([^"]+)"', rels)})
    out = {}
    for m in re.finditer(r"<sheet\b([^>]*)/?>", wb):
        attrs = m.group(1)
        name = re.search(r'name="([^"]*)"', attrs)
        rid = re.search(r'r:id="([^"]*)"', attrs) or re.search(r'\bid="([^"]*)"', attrs)
        if not (name and rid and rid.group(1) in targets):
            continue
        t = targets[rid.group(1)]
        path = t.lstrip("/") if t.startswith("/") else "xl/" + t
        out[_unescape(name.group(1))] = path
    return out


def _hide_other_matrix_tabs(wbx: str, parts: dict, paths: dict, changed: dict, keep: str) -> str:
    """Hides the matrix tabs of the other UFs and opens the workbook on the analysed UF's matrix tab."""
    names = [_unescape(m.group(1)) for m in re.finditer(r'<sheet\b[^>]*?name="([^"]*)"', wbx)]
    hidden = [n for n in names if re.match(r"^\s*2\.\d+\s+revis", DN.fold(n)) and n != keep]

    def mark(m):
        name = _unescape(re.search(r'name="([^"]*)"', m.group(0)).group(1))
        if name not in hidden or 'state="' in m.group(0):
            return m.group(0)
        return m.group(0).replace("<sheet ", '<sheet state="hidden" ', 1)
    wbx = re.sub(r"<sheet\b[^>]*/>", mark, wbx)
    if keep in names:
        idx = names.index(keep)
        wbx = re.sub(r"<workbookView\b[^>]*?/>", lambda m: re.sub(r'\s(activeTab|firstSheet)="\d+"', "", m.group(0)).replace(
            "<workbookView", f'<workbookView activeTab="{idx}"', 1), wbx)
    for n in names:  # only the active tab may be selected
        part = paths.get(n)
        if not part or part not in parts:
            continue
        x = changed.get(part) or parts[part].decode("utf-8")
        y = re.sub(r'\stabSelected="1"', "", x)
        if n == keep:
            y = re.sub(r"<sheetView\b", '<sheetView tabSelected="1"', y, count=1)
        if y != x:
            changed[part] = y
    return wbx


def _unescape(s: str) -> str:
    return s.replace("&quot;", '"').replace("&apos;", "'").replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")


class Styles:
    """Adds a yellow copy of a cell style when a cell needs a decision."""

    def __init__(self, xml: str | None):
        self.xml = xml
        self.new: list = []
        self.cache: dict = {}
        fills = re.search(r'<fills count="(\d+)">(.*?)</fills>', xml or "", re.S)
        xfs = re.search(r'<cellXfs count="(\d+)">(.*?)</cellXfs>', xml or "", re.S)
        self.enabled = bool(fills and xfs)
        if not self.enabled:  # a workbook without a style sheet: the values are written, without the yellow mark
            return
        self.fill_id = int(fills.group(1))
        self.xml = xml.replace(fills.group(0), f'<fills count="{self.fill_id + 1}">{fills.group(2)}'
                               f'<fill><patternFill patternType="solid"><fgColor rgb="{YELLOW}"/><bgColor indexed="64"/></patternFill></fill></fills>')
        xfs = re.search(r'<cellXfs count="(\d+)">(.*?)</cellXfs>', self.xml, re.S)
        self.xfs = re.findall(r"<xf\b[^>]*/>|<xf\b[^>]*>.*?</xf>", xfs.group(2), re.S)
        self.new: list = []
        self.cache: dict = {}

    def yellow(self, s: str | None) -> str | None:
        if not self.enabled or not self.xfs:
            return s
        k = int(s or 0)
        if k not in self.cache:
            x = self.xfs[k] if k < len(self.xfs) else self.xfs[0]
            x = re.sub(r'fillId="\d+"', f'fillId="{self.fill_id}"', x) if "fillId=" in x else x.replace("<xf ", f'<xf fillId="{self.fill_id}" ', 1)
            x = re.sub(r'applyFill="\d"', 'applyFill="1"', x) if "applyFill=" in x else x.replace("<xf ", '<xf applyFill="1" ', 1)
            self.new.append(x)
            self.cache[k] = str(len(self.xfs) + len(self.new) - 1)
        return self.cache[k]

    def output(self) -> str | None:
        if not self.enabled or not self.new:
            return self.xml
        xfs = re.search(r'<cellXfs count="(\d+)">(.*?)</cellXfs>', self.xml, re.S)
        return self.xml.replace(xfs.group(0), f'<cellXfs count="{len(self.xfs) + len(self.new)}">{xfs.group(2)}{"".join(self.new)}</cellXfs>')


class Sheet:
    """Minimal cell editor on the worksheet XML (keeps every other cell and attribute)."""

    def __init__(self, xml: str, styles: Styles):
        self.xml = xml
        self.styles = styles
        self.touched: set = set()

    @staticmethod
    def _cell_re(ref: str):
        return re.compile(r'<c r="%s"(?:\s[^>]*?)?(?:/>|>.*?</c>)' % ref, re.S)

    def style(self, ref: str) -> str | None:
        m = self._cell_re(ref).search(self.xml)
        s = re.search(r'\ss="(\d+)"', m.group(0)) if m else None
        return s.group(1) if s else None

    def set(self, ref: str, value, yellow: bool = False, style_from: str | None = None) -> None:
        self.touched.add(ref)
        m = self._cell_re(ref).search(self.xml)
        s = self.style(ref) or (self.style(style_from) if style_from else None)
        if yellow:
            s = self.styles.yellow(s)
        sa = f' s="{s}"' if s is not None else ""
        if value is None or value == "":
            new = f'<c r="{ref}"{sa}/>'
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            new = f'<c r="{ref}"{sa}><v>{int(value) if float(value).is_integer() else value}</v></c>'
        else:
            new = f'<c r="{ref}"{sa} t="inlineStr"><is><t xml:space="preserve">{escape(str(value))}</t></is></c>'
        if m:
            self.xml = self.xml[:m.start()] + new + self.xml[m.end():]
            return
        col, row = re.match(r"([A-Z]+)(\d+)", ref).groups()
        rm = re.search(r'<row r="%s"(?:\s[^>]*?)?(?:/>|>(.*?)</row>)' % row, self.xml, re.S)
        if rm is None:
            self._add_row(int(row), new)
            return
        if rm.group(0).endswith("/>") and rm.group(1) is None:
            self.xml = self.xml[:rm.start()] + rm.group(0)[:-2] + ">" + new + "</row>" + self.xml[rm.end():]
            return
        inner = rm.group(1)
        pos = len(inner)
        for c in re.finditer(r'<c r="([A-Z]+)\d+"', inner):
            if DN.col_to_num(c.group(1)) > DN.col_to_num(col):
                pos = c.start()
                break
        self.xml = self.xml[:rm.start(1)] + inner[:pos] + new + inner[pos:] + self.xml[rm.end(1):]

    def _add_row(self, row: int, cell: str) -> None:
        new = f'<row r="{row}">{cell}</row>'
        for m in re.finditer(r'<row r="(\d+)"', self.xml):
            if int(m.group(1)) > row:
                self.xml = self.xml[:m.start()] + new + self.xml[m.start():]
                return
        if "<sheetData/>" in self.xml:
            self.xml = self.xml.replace("<sheetData/>", f"<sheetData>{new}</sheetData>", 1)
        else:
            self.xml = self.xml.replace("</sheetData>", new + "</sheetData>", 1)

    def last_merged_column(self) -> int:
        """Last column covered by a merged range (0 when the sheet has none)."""
        return max((DN.col_to_num(m.group(1)) for m in re.finditer(r'<mergeCell ref="[A-Z]+\d+:([A-Z]+)\d+"', self.xml)), default=0)

    def merge_from(self, ref: str) -> str | None:
        """The merged range that starts at `ref`, if any."""
        m = re.search(r'<mergeCell ref="(%s:[A-Z]+\d+)"' % ref, self.xml)
        return m.group(1) if m else None

    def add_merge(self, ref: str) -> None:
        m = re.search(r'<mergeCells\b([^>]*)>(.*?)</mergeCells>', self.xml, re.S)
        if not m:
            return
        n = len(re.findall(r"<mergeCell\b", m.group(2))) + 1
        attrs = re.sub(r'\scount="\d+"', "", m.group(1))
        self.xml = self.xml[:m.start()] + f'<mergeCells{attrs} count="{n}">{m.group(2)}<mergeCell ref="{ref}"/></mergeCells>' + self.xml[m.end():]

    def copy_column_format(self, src: int, dst: int) -> None:
        """Gives column `dst` the width and style of column `src`, always visible (a new block must be seen)."""
        m = re.search(r"<cols>(.*?)</cols>", self.xml, re.S)
        if not m:
            return
        spans = [(int(a.group(1)), int(a.group(2)), a.group(0))
                 for a in re.finditer(r'<col\b[^>]*?min="(\d+)"[^>]*?max="(\d+)"[^>]*/>', m.group(1))]
        model = next((el for lo, hi, el in spans if lo <= src <= hi), None)
        if model is None:
            return

        def span(el, lo, hi):
            return re.sub(r'\bmin="\d+"', f'min="{lo}"', re.sub(r'\bmax="\d+"', f'max="{hi}"', el))
        out = []
        for lo, hi, el in spans:  # a span that covers the new column is split around it
            if lo <= dst <= hi:
                if lo < dst:
                    out.append((lo, span(el, lo, dst - 1)))
                if dst < hi:
                    out.append((dst + 1, span(el, dst + 1, hi)))
            else:
                out.append((lo, el))
        out.append((dst, re.sub(r'\shidden="\w+"', "", span(model, dst, dst))))
        self.xml = self.xml.replace(m.group(0), "<cols>" + "".join(p for _, p in sorted(out)) + "</cols>", 1)

    def clone_ranges(self, src: int, dst: int) -> None:
        """List validations and conditional formats that apply to column `src` only also apply to column `dst`
        (the Sim/Não list of the year column, for example). Ranges that span other columns are left alone."""
        s, d = DN.num_to_col(src), DN.num_to_col(dst)

        def grow(text: str) -> str:
            refs = text.split()
            extra = [re.sub(r"[A-Z]+", d, r) for r in refs if set(re.findall(r"[A-Z]+", r)) == {s}]
            extra = [e for e in extra if e not in refs]
            return " ".join(refs + extra)
        self.xml = re.sub(r'(<(?:dataValidation|conditionalFormatting)\b[^>]*?\bsqref=")([^"]*)(")',
                          lambda m: m.group(1) + grow(m.group(2)) + m.group(3), self.xml)
        self.xml = re.sub(r"(<xm:sqref>)([^<]*)(</xm:sqref>)", lambda m: m.group(1) + grow(m.group(2)) + m.group(3), self.xml)

    def grow_to(self, col: int) -> None:
        """The sheet now goes as far as column `col`: the dimension is widened and the row span hints, which would
        exclude the new cells, are dropped (Excel rebuilds them)."""
        def dim(m):
            return m.group(0) if DN.col_to_num(m.group(2)) >= col else f'{m.group(1)}{DN.num_to_col(col)}{m.group(3)}'
        self.xml = re.sub(r'(<dimension ref="[A-Z]+\d+:)([A-Z]+)(\d+"/>)', dim, self.xml, count=1)
        self.xml = re.sub(r'(<row\b[^>]*?)\sspans="[^"]*"', r"\1", self.xml)

    def hidden_columns(self) -> set:
        """Columns already hidden in the template."""
        out = set()
        for a in re.finditer(r'<col\b[^>]*?/>', self.xml):
            if re.search(r'\shidden="(1|true)"', a.group(0)):
                lo, hi = re.search(r'min="(\d+)"', a.group(0)), re.search(r'max="(\d+)"', a.group(0))
                out.update(range(int(lo.group(1)), int(hi.group(1)) + 1))
        return out

    def hide_columns(self, cols: set) -> None:
        """Hides columns (the copy shows only the analysed UF; nothing is deleted and Excel can show them again)."""
        if not cols:
            return
        m = re.search(r"<cols>(.*?)</cols>", self.xml, re.S)
        spans = [] if not m else [(int(a.group(1)), int(a.group(2)), a.group(0))
                                  for a in re.finditer(r'<col\b[^>]*?min="(\d+)"[^>]*?max="(\d+)"[^>]*/>', m.group(1))]
        out, covered = [], set()
        for lo, hi, el in spans:
            covered.update(range(lo, hi + 1))
            seg_lo = lo
            for c in range(lo, hi + 2):  # split the span where the hidden state changes
                if c == hi + 1 or ((c in cols) != (seg_lo in cols)):
                    piece = re.sub(r'\bmin="\d+"', f'min="{seg_lo}"', re.sub(r'\bmax="\d+"', f'max="{c - 1}"', el))
                    if seg_lo in cols:
                        piece = re.sub(r'\shidden="\w+"', "", piece).replace("<col ", '<col hidden="1" ', 1)
                    out.append((seg_lo, piece))
                    seg_lo = c
        for c in sorted(cols - covered):
            out.append((c, f'<col min="{c}" max="{c}" width="9.140625" hidden="1" customWidth="1"/>'))
        body = "<cols>" + "".join(p for _, p in sorted(out)) + "</cols>"
        self.xml = self.xml.replace(m.group(0), body, 1) if m else self.xml.replace("<sheetData", body + "<sheetData", 1)

    def finish(self, drop_formula_cache: bool = False) -> str:
        """Removes hyperlinks on the touched cells and, for the matrix tab, the cached formula results."""
        def keep(m):
            ref = re.search(r'ref="([A-Z]+\d+)"', m.group(0))
            return "" if ref and ref.group(1) in self.touched else m.group(0)
        x = re.sub(r"<hyperlink\b[^>]*/>", keep, self.xml)
        x = re.sub(r"<hyperlinks>\s*</hyperlinks>", "", x)
        if drop_formula_cache:
            # cached results of the template formulas would still show the analysts' old fill in viewers that do not
            # recalculate (for example a text formula listing their components): numeric caches are removed and text
            # caches (t="str", "e", "b") become empty strings; Excel recalculates everything on open (fullCalcOnLoad)
            x = re.sub(r'(<c\b(?![^>]*\bt=)[^>]*>(?:<f\b[^>]*/>|<f\b[^>]*>.*?</f>))<v>.*?</v>', r"\1", x, flags=re.S)
            x = re.sub(r'(<c\b[^>]*)\bt="(?:str|e|b)"([^>]*>(?:<f\b[^>]*/>|<f\b[^>]*>.*?</f>))<v\b[^>]*>.*?</v>', r'\1t="str"\2<v></v>', x, flags=re.S)
        return x


# ---------------- what goes into the cells ----------------

def _where(ev: dict, names: dict) -> str:
    loc = ev.get("localizacao") or {}
    doc = names.get(ev.get("fonte_id"), ev.get("fonte_id") or "")
    if loc.get("tipo") in ("pdf_page", "image_region"):
        place = f"Pág. {loc.get('pagina')}" + (" (imagem)" if loc.get("tipo") == "image_region" else "")
    elif loc.get("tipo") == "sheet_cell":
        place = f"{loc.get('aba')}!{loc.get('celula')}"
    elif loc.get("tipo") == "paragraph":
        place = f"Parágrafo {loc.get('paragrafo')}"
    else:
        place = ev.get("unidade") or ""
    return f"{place} ({doc})"


def orientation_cells(o: dict, names: dict) -> tuple:
    """(value, observation, needs_decision) of one orientation line. The yellow mark follows the review state of the
    result (`revisar`, pending): a confidence below the floor already sets `revisar` in the engine."""
    conf = o.get("confianca")
    tail = f" [Revisar: confiança {conf}%]" if (o.get("revisar") and conf is not None) else (" [Revisar]" if o.get("revisar") else "")
    if o["presenca"] == "Sim":
        evs = [e for e in o["evidencias"] if e.get("verificacao") == "conferida"] or o["evidencias"]
        txt = " | ".join(f'{_where(e, names)}: "{e.get("trecho_literal", "").strip()}"' for e in evs[:3])
        return "Sim", (txt or (o.get("justificativa") or "")) + tail, bool(o.get("revisar"))
    if o["presenca"] == "Não":
        docs = ", ".join(names.get(d, d) for d in o.get("fontes_verificadas") or [])
        return "Não", f"{(o.get('justificativa') or '').strip()} [Ausência verificada em: {docs}]".strip() + tail, bool(o.get("revisar"))
    why = (o.get("justificativa") or "") or "; ".join(o.get("motivos") or [])
    return "Pendente", f"PENDENTE (sem prova suficiente para Sim ou Não): {why}".strip(), True


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def matrix_lines(comps: list) -> list:
    """Template lines: components with the same name and classification added up, per grade:
    {'nome', 'classificacao', 'valores': [v1, v2, v3], 'amarelo': [b1, b2, b3], 'amarelo_classe', 'obs'}."""
    groups: dict = {}
    order = []
    for c in comps:
        key = (DN.squash(c["nome_original"]), c["classificacao"] or "")
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(c)
    lines = []
    for key in order:
        cs = groups[key]
        vals, yel, notes = [], [], []
        for s in QR.SERIES:
            lo = hi = 0
            text_range, unknown, image = False, False, False
            for c in cs:
                cell = c["aulas_semanais"][s]
                if cell["status"] == "verificado":
                    lo += cell["valor"]
                    hi += cell["valor"]
                elif cell.get("faixa"):
                    lo += cell["faixa"]["min"]
                    hi += cell["faixa"]["max"]
                    text_range = True
                elif cell["status"] == "ausente_na_fonte" or (cell.get("motivo") or "").startswith("Ausência lida em imagem"):
                    pass
                elif _num(cell.get("valor_proposto")):
                    lo += cell["valor_proposto"]
                    hi += cell["valor_proposto"]
                    image = True
                else:
                    unknown = True
            if unknown:
                vals.append(None)
                yel.append(True)
            elif text_range:
                vals.append(f"{_fmt(lo)} ou {_fmt(hi)}" if len(cs) == 1 else f"{_fmt(lo)} a {_fmt(hi)}")
                yel.append(True)
            else:
                vals.append(lo)
                yel.append(False)
            if image:
                notes.append("valores lidos de imagem (IA)")
        c0 = cs[0]
        obs = []
        if len(cs) > 1:
            obs.append(f"Soma de {len(cs)} linhas da fonte com este nome")
        if any(y and isinstance(v, str) for v, y in zip(vals, yel)):
            obs.append("faixa na fonte: valor exato pendente")
        if any(v is None for v in vals):
            obs.append("valor não verificado: conferir na fonte")
        if notes:
            obs.append(notes[0])
        cls_pend = any(c["classificacao_status"] != "aceita" for c in cs)
        conf = next((m for c in cs for m in c["motivos"] if m.startswith("confiança da classificação")), None)
        if cls_pend:
            obs.append("classificação pendente")
        elif conf:
            obs.append("revisar " + conf)
        pages = sorted({c["aulas_semanais"][s]["evidencia"]["localizacao"].get("pagina") for c in cs for s in QR.SERIES
                        if c["aulas_semanais"][s]["evidencia"] and c["aulas_semanais"][s]["status"] != "ausente_na_fonte"
                        and not (c["aulas_semanais"][s].get("motivo") or "").startswith("Ausência lida em imagem")} - {None})
        if pages:
            obs.append("fonte: pág. " + ", ".join(str(p) for p in pages))
        text = "; ".join(obs)
        lines.append({"nome": c0["nome_original"], "classificacao": c0["classificacao"], "valores": vals, "amarelo": yel,
                      "amarelo_classe": cls_pend or bool(conf), "obs": (text[:1].upper() + text[1:]) if text else None,
                      "soma": len(cs), "faixa": any(y and isinstance(v, str) for v, y in zip(vals, yel)), "imagem": bool(notes),
                      "classe_pendente": cls_pend, "confianca": conf, "paginas": pages})
    return lines


def _fmt(v):
    return int(v) if _num(v) and float(v).is_integer() else v


def _uf_block(wb: dict, tab: dict, col: dict) -> list:
    """Columns of the UF and year block in an orientation tab: the value column and every observation column right after
    it (the Cluster 2 template has two for MG 2026: I, J and K)."""
    sheet = next(s for s in wb["abas"] if s["nome"] == tab["nome"])
    cells = TR._cells(sheet)
    hrow = tab["linha_cabecalho"]
    start = DN.col_to_num(col["valor"])
    block, c = [col["valor"]], start + 1
    while DN.fold(TR._text(cells.get((c, hrow)))).startswith("observac"):
        block.append(DN.num_to_col(c))
        c += 1
    return block


def matrix_note(result: dict, lines: list, names: dict) -> str:
    """Text of the general observation cell of the matrix tab (the cell the analysts use for notes such as
    'NTPPS = Projeto de Vida'): provenance, source, name-to-classification mappings and what to review."""
    e, m = result["execucao"], result["matriz"]
    parts = [f"Preenchido pelo plugin de Qualidade (execução {e['id']}, conteúdo {e['conteudo_sha256'][:8]}); aguarda revisão."]
    sel = m["selecao"]
    if sel.get("fonte_id"):
        pages = sorted({p for ln in lines for p in ln["paginas"]})
        parts.append(f"Fonte: {names.get(sel['fonte_id'], sel['fonte_id'])}" + (f", pág. {', '.join(str(p) for p in pages)}" if pages else "") + ".")
    fold = DN.fold
    maps = [f"{ln['nome']} = {ln['classificacao']}" for ln in lines if ln["classificacao"] and ln["classificacao"] != "Formação Geral Básica"
            and fold(ln["classificacao"]) not in fold(ln["nome"]) and fold(ln["nome"]) not in fold(ln["classificacao"])]
    if maps:
        parts.append("Classificação pela função educacional: " + "; ".join(maps[:20]) + ("; ..." if len(maps) > 20 else "") + ".")
    rng = [ln["nome"] for ln in lines if ln["faixa"]]
    if rng:
        parts.append("Faixas da fonte mantidas como texto (valor exato pendente): " + ", ".join(rng) + ".")
    summed = [f"{ln['nome']} (soma de {ln['soma']} linhas)" for ln in lines if ln["soma"] > 1]
    if summed:
        parts.append("Linhas somadas: " + ", ".join(summed) + ".")
    rev = [ln["nome"] + (" (" + ln["confianca"].split(" ")[3] + ")" if ln["confianca"] else " (pendente)") for ln in lines if ln["classe_pendente"] or ln["confianca"]]
    if rev:
        parts.append("Revisar classificação: " + ", ".join(rev) + ".")
    if any(ln["imagem"] for ln in lines):
        parts.append("Valores lidos de imagem (IA): conferir na fonte.")
    return " ".join(parts)


# ---------------- the whole fill ----------------

def default_path(run_dir: Path) -> Path | None:
    """Where the filled copy goes by default: next to the run folder, named after the template. None = no XLSX template."""
    run_dir = Path(run_dir)
    refs = SR.read_json(run_dir / "referencias.json") or {}
    inv = SR.read_json(run_dir / "inventario.json") or {}
    tid = (refs.get("template") or {}).get("fonte_id")
    f = next((x for x in inv.get("fontes", []) if x["id"] == tid), None)
    if not f or not (f.get("media_type") or "").endswith("spreadsheetml.sheet"):
        return None
    return run_dir.parent / f"{Path(f['nome']).stem} - preenchido {inv['uf']} {inv['ano']} (resultado do plugin).xlsx"


def _other_uf_columns(wb: dict, tab: dict, uf: str) -> set:
    """Columns of the other UFs in an orientation tab (from the UF/year column map of the template reader)."""
    starts: dict = {}
    for key, col in tab["colunas"].items():
        u = key.split("-")[0]
        starts[u] = min(starts.get(u, 10 ** 6), DN.col_to_num(col["valor"]))
    sheet = next(s for s in wb["abas"] if s["nome"] == tab["nome"])
    last = max((c for (c, r) in TR._cells(sheet) if r == tab["linha_cabecalho"]), default=0)
    order = sorted(starts.items(), key=lambda kv: kv[1])
    hide = set()
    for i, (u, start) in enumerate(order):
        end = order[i + 1][1] - 1 if i + 1 < len(order) else last
        if u != uf:
            hide.update(range(start, end + 1))
    return hide


def _years_of_uf(tab: dict, uf: str) -> list:
    """[(year, column map)] of the years the tab already has for the UF, oldest first (empty: the UF is not there)."""
    return sorted(((int(k.split("-")[1]), col) for k, col in tab["colunas"].items() if k.split("-")[0] == uf), key=lambda t: t[0])


def _visible_obs(block: list, hidden: set) -> str | None:
    """The observation column of a block the analysts see (the first one that is not hidden)."""
    return next((c for c in block[1:] if DN.col_to_num(c) not in hidden), block[1] if len(block) > 1 else None)


def _roll_years(sh: Sheet, wb: dict, tab: dict, uf: str, ano: int, years: list) -> dict:
    """The tab has two or more years of the UF and the analysed year is not one of them: the copy keeps the analysed
    year and the one before it. The most recent year of the template moves to the block of the year before it (the
    analysts' answers and observations, as they are), the block it leaves receives the analysed year, and the oldest
    results leave the copy. Only headers and values change: no column is created or shifted. Blocks of still older
    years are emptied and hidden. Returns the column map the fill writes the analysed year into."""
    cells = TR._cells(next(s for s in wb["abas"] if s["nome"] == tab["nome"]))
    hrow = tab["linha_cabecalho"]
    hidden = sh.hidden_columns()
    (prev_year, prev_col), (last_year, last_col) = years[-2], years[-1]
    dst, src = _uf_block(wb, tab, prev_col), _uf_block(wb, tab, last_col)
    dst_obs, src_obs = _visible_obs(dst, hidden), _visible_obs(src, hidden)

    def raw(col: str, row: int):
        c = cells.get((DN.col_to_num(col), row))
        return None if c is None or c.get("formula") else c.get("valor")

    def year_cell(ref_col: str, year: int) -> None:  # the year in the same type the template uses (number or text)
        sh.set(f"{ref_col}{hrow}", int(year) if _num(raw(ref_col, hrow)) else str(year))
    for o in tab["orientacoes"]:
        r = o["linha"]
        sh.set(f"{dst[0]}{r}", raw(src[0], r))
        # the observation the analysts see goes to the one they see; text kept in other observation columns comes along
        notes = [str(raw(c, r)).strip() for c in ([src_obs] if src_obs else []) + [c for c in src[1:] if c != src_obs] if raw(c, r) not in (None, "")]
        for c in dst[1:]:
            sh.set(f"{c}{r}", " | ".join(notes) if c == dst_obs and notes else None)
    year_cell(dst[0], last_year)
    year_cell(src[0], ano)
    gone = []
    for old_year, old_col in years[:-2]:  # a third year or older: nothing of it stays in sight
        block = _uf_block(wb, tab, old_col)
        for o in tab["orientacoes"]:
            for c in block:
                sh.set(f"{c}{o['linha']}", None)
        sh.hide_columns({DN.col_to_num(c) for c in block})
        gone.append(old_year)
    return {"col": last_col,
            "registro": {"aba": tab["nome"], "uf": uf, "ano": ano, "colunas": src, "ano_anterior": last_year, "colunas_ano_anterior": dst,
                         "anos_retirados": [prev_year] + gone}}


def _new_year_block(sh: Sheet, wb: dict, tab: dict, uf: str, ano: int, model_year: int, model: dict) -> dict:
    """Creates the block of a year the template does not have yet for the UF: the UF label, the year column and one
    observation column, AFTER the last used column of the tab. Nothing is shifted: every formula, merged range, list
    and format of the template stays where it is, in this tab and in the others. The headers and every line take the
    style of the most recent year of the same UF. Returns {'block': [value, observation], 'modelo', ...}."""
    cells = TR._cells(next(s for s in wb["abas"] if s["nome"] == tab["nome"]))
    hrow = tab["linha_cabecalho"]
    mblock = _uf_block(wb, tab, model)
    hidden = sh.hidden_columns()
    mval = DN.col_to_num(mblock[0])
    # the observation column the analysts see in the model block (MG 2026 in the Cluster 2 template: J hidden, K visible)
    mobs = next((DN.col_to_num(c) for c in mblock[1:] if DN.col_to_num(c) not in hidden), DN.col_to_num(mblock[1]) if len(mblock) > 1 else None)
    # after the last column with something written (a value or a formula) or merged: cells that only carry a style,
    # which some templates have far to the right, do not push the block away
    used = max((c for (c, _r), v in cells.items() if TR._text(v) or v.get("formula")), default=0)
    val = max(used, sh.last_merged_column()) + 1
    obs = val + 1
    vcol, ocol = DN.num_to_col(val), DN.num_to_col(obs)

    # the UF label: same row and style as the label that governs the model block
    label = None
    for r in range(hrow - 1, max(0, hrow - 5), -1):
        found = [c for (c, rr), v in cells.items() if rr == r and re.fullmatch(r"[A-Z]{2}", TR._text(v))]
        if found:
            own = [c for c in found if c <= mval and TR._text(cells[(c, r)]) == uf]
            label = (max(own), r) if own else None
            break
    if label:
        lref = f"{DN.num_to_col(label[0])}{label[1]}"
        sh.set(f"{vcol}{label[1]}", uf, style_from=lref)
        merged = sh.merge_from(lref)
        if merged and int(re.search(r"(\d+)$", merged).group(1)) == label[1] and not merged.endswith(f":{lref}"):
            sh.set(f"{ocol}{label[1]}", None, style_from=f"{DN.num_to_col(label[0] + 1)}{label[1]}")
            sh.add_merge(f"{vcol}{label[1]}:{ocol}{label[1]}")
    else:  # the reader needs the UF above the year: without the model label, the plain text is written
        sh.set(f"{vcol}{hrow - 1}", uf)

    # the headers: the year in the same type the template uses (number or text) and the observation title
    myear = cells.get((mval, hrow), {}).get("valor")
    sh.set(f"{vcol}{hrow}", int(ano) if _num(myear) else str(ano), style_from=f"{mblock[0]}{hrow}")
    title = TR._text(cells.get((mobs, hrow))) if mobs else ""
    sh.set(f"{ocol}{hrow}", title or "Observações/comentários", style_from=f"{DN.num_to_col(mobs)}{hrow}" if mobs else f"{mblock[0]}{hrow}")

    # every line down to the last orientation takes the look of the model block (group lines included)
    codes = {o["linha"] for o in tab["orientacoes"]}
    for r in range(hrow + 1, max(codes, default=hrow) + 1):
        if r in codes:
            continue  # the orientation lines are written by the fill, with the model style
        for new, src in ((vcol, mval), (ocol, mobs)):
            if src and sh.style(f"{DN.num_to_col(src)}{r}") is not None:
                sh.set(f"{new}{r}", None, style_from=f"{DN.num_to_col(src)}{r}")
    sh.copy_column_format(mval, val)
    if mobs:
        sh.copy_column_format(mobs, obs)
    sh.clone_ranges(mval, val)
    sh.grow_to(obs)
    return {"block": [vcol, ocol], "estilo": {vcol: mblock[0], ocol: DN.num_to_col(mobs) if mobs else mblock[0]},
            "registro": {"aba": tab["nome"], "uf": uf, "ano": ano, "colunas": [vcol, ocol], "modelo": f"{uf}-{model_year}"}}


def fill(run_dir: Path, out: Path | None = None, somente_uf: bool = True) -> dict:
    """somente_uf: the copy shows only the analysed UF (other UFs' matrix tabs and orientation columns hidden, not deleted)."""
    run_dir = Path(run_dir)
    res_path = run_dir / QR.RESULT_FILE
    if not res_path.exists():
        raise FillError("RESULTADO_AUSENTE", "Gere o resultado antes de preencher o template (comando resultado).")
    result = json.loads(res_path.read_text(encoding="utf-8"))
    if not QR.validate(result)["valido"]:
        raise FillError("RESULTADO_INVALIDO", "O resultado não passa na validação; corrija antes de preencher o template.")
    refs = TR.load_references(run_dir)
    tid = refs["template"]["fonte_id"]
    src = next(iter(sorted((run_dir / "originais").glob(f"{tid}.xlsx"))), None) if tid else None
    if src is None:
        raise FillError("TEMPLATE_AUSENTE", "A execução não tem o template do cluster em XLSX.")
    uf, ano = result["execucao"]["uf"], result["execucao"]["ano"]
    names = {f["id"]: Path(f["nome"]).stem for f in result["fontes"]}
    tname = next(f["nome"] for f in result["fontes"] if f["id"] == tid)
    out = Path(out) if out else (default_path(run_dir) or run_dir.parent / f"{Path(tname).stem} - preenchido {uf} {ano} (resultado do plugin).xlsx")
    T = TR._eqv()
    avisos, bloqueios, counts = [], [], {"pedagogicas": {"Sim": 0, "Não": 0, "Pendente": 0}, "gestao": {"Sim": 0, "Não": 0, "Pendente": 0}}
    prior = {"orientacoes": 0, "matriz_linhas": 0, "observacoes_matriz": 0}  # what the analysts had already filled for this UF and year
    criados: list = []  # blocks of a new year created in the copy (tabs 1.1 and 1.2)
    reusados: list = []  # tabs where the blocks of two years were reused for the year before and the new one
    try:
        tpl = T.read_template(src)
    except T.TemplateError as e:
        tpl = None
        avisos.append("Abas de orientações não preenchidas: " + e.message)
        bloqueios.append("ABAS_ORIENTACOES_ILEGIVEIS: " + e.message)
    wb = DN.read_workbook(src)
    mtab = TR.matrix_tab(wb, uf)
    rule = TR.matrix_rule(mtab, refs["template"]["classificacoes"]) if mtab else None
    with zipfile.ZipFile(src) as z:
        parts = {i.filename: z.read(i.filename) for i in z.infolist()}
        infos = z.infolist()
        paths = _sheet_paths(z)
    styles = Styles(parts["xl/styles.xml"].decode("utf-8") if "xl/styles.xml" in parts else None)
    changed: dict = {}

    if tpl:
        for tab, kind in (("1.1", "pedagogicas"), ("1.2", "gestao")):
            a = tpl["abas"][tab]
            col = a["colunas"].get(f"{uf}-{ano}")
            years = [] if col else _years_of_uf(a, uf)
            latest = years[-1] if years else None
            if not col and not latest:
                avisos.append(f"A aba {a['nome']} não tem nenhuma coluna de {uf}; as orientações dessa aba não foram preenchidas. Confira se este é o template do cluster de {uf}.")
                bloqueios.append(f"BLOCO_UF_AUSENTE: a aba {a['nome']} não tem o bloco de {uf} (em nenhum ano)")
                continue
            sh = Sheet(parts[paths[a["nome"]]].decode("utf-8"), styles)
            by = {o["codigo"]: o for o in result["orientacoes"][kind]}
            style_of: dict = {}
            new_cycle = not col
            if not col and len(years) >= 2:
                # a new cycle in a tab with two years of the UF: the blocks are reused (the copy keeps the year before and the new one)
                rolled = _roll_years(sh, wb, a, uf, ano, years)
                col = rolled["col"]
                reusados.append(rolled["registro"])
                g = rolled["registro"]
                avisos.append(f"A aba {a['nome']} não tinha a coluna de {uf} {ano}: a cópia fica com {uf} {g['ano_anterior']} e {uf} {ano}. As respostas de {g['ano_anterior']} "
                              f"foram para as colunas {', '.join(g['colunas_ano_anterior'])}, as de {ano} estão nas colunas {', '.join(g['colunas'])} e os resultados de "
                              f"{', '.join(str(y) for y in sorted(g['anos_retirados']))} saíram da cópia. O template original não foi alterado.")
            if col:
                block = _uf_block(wb, a, col)
                hidden = sh.hidden_columns()
                # the observation goes to the first VISIBLE observation column of the block (MG 2026 in the Cluster 2 template:
                # J is hidden and the analysts write in K); the other columns of the block are emptied
                target = _visible_obs(block, hidden)
            else:  # a new cycle and a single year of the UF in the tab: the block of the new year is created in the copy
                made = _new_year_block(sh, wb, a, uf, ano, latest[0], latest[1])
                block, target, style_of = made["block"], made["block"][1], made["estilo"]
                criados.append(made["registro"])
                avisos.append(f"A aba {a['nome']} não tinha a coluna de {uf} {ano}: o bloco do ano foi criado nesta cópia (colunas {block[0]} e {block[1]}, "
                              f"depois da última coluna usada), com o formato do bloco de {uf} {latest[0]}. O template original não foi alterado.")
            cells_t = TR._cells(next(s for s in wb["abas"] if s["nome"] == a["nome"]))
            for row in a["orientacoes"]:
                if not new_cycle and any(TR._text(cells_t.get((DN.col_to_num(c), row["linha"]))) for c in block):
                    prior["orientacoes"] += 1
                o = by.get(row["codigo"])
                if o is None or o["status"] == "nao_avaliado":
                    val, obs, decide = None, "Não avaliada pelo plugin nesta execução.", True
                else:
                    val, obs, decide = orientation_cells(o, names)
                    counts[kind][val] += 1

                def like(c):  # a created block borrows, line by line, the style of the model block
                    return f"{style_of[c]}{row['linha']}" if c in style_of else None
                sh.set(f"{block[0]}{row['linha']}", val, yellow=decide, style_from=like(block[0]))
                for c in block[1:]:  # the whole block of the UF and year: nothing of a previous fill stays
                    sh.set(f"{c}{row['linha']}", obs if c == target else None, style_from=like(c))
            if somente_uf:
                sh.hide_columns(_other_uf_columns(wb, a, uf))
            changed[paths[a["nome"]]] = sh.finish()

    matrix_rows = 0
    if rule and rule.get("layout"):
        lay = rule["layout"]
        cells = TR._cells(mtab)
        hrow = lay["linha_cabecalho"]
        name_col, cls_col = lay["coluna_nome"], lay["coluna_classificacao"]
        head = {c: DN.fold(TR._text(v)) for (c, r), v in cells.items() if r == hrow and TR._text(v)}
        elem_label = next((c for c, t in head.items() if t == "elemento"), None)
        scols = [lay["colunas_series"][s] for s in QR.SERIES]
        sh = Sheet(parts[paths[mtab["nome"]]].decode("utf-8"), styles)
        lines = matrix_lines(result["matriz"]["componentes"])
        first = hrow + 1
        prior["matriz_linhas"] = len(rule["preenchimento"])
        end = max(first + len(rule["preenchimento"]), first + len(lines), max((r for (c, r) in cells if elem_label and c == elem_label), default=first) + 1)
        # every value typed by the analysts in the table area goes away (components, notes beside or after the element
        # block); the element labels and every formula of the template stay
        keep = {elem_label} | {c for c, h in head.items() if h.startswith("aulas semanais -")}
        for (c, r), v in sorted(cells.items(), key=lambda kv: (kv[0][1], kv[0][0])):
            if first <= r < end and c >= DN.col_to_num(name_col) and c not in keep and not v.get("formula") and TR._text(v):
                if c > DN.col_to_num(cls_col):
                    prior["observacoes_matriz"] += 1  # notes of the analysts beside the table (for example "Se manteve")
                sh.set(f"{DN.num_to_col(c)}{r}", None)
        model = f"{name_col}{first}"
        for i, ln in enumerate(lines):
            r = first + i
            sh.set(f"{name_col}{r}", ln["nome"], style_from=model)
            for col, v, y in zip(scols, ln["valores"], ln["amarelo"]):
                sh.set(f"{col}{r}", v, yellow=y, style_from=f"{col}{first}")
            sh.set(f"{cls_col}{r}", ln["classificacao"], yellow=ln["amarelo_classe"], style_from=f"{cls_col}{first}")
        pos = next(((c, r) for (c, r), v in sorted(cells.items(), key=lambda kv: (kv[0][1], kv[0][0]))
                    if r < hrow and DN.fold(TR._text(v)).startswith("observac")), None)
        if pos:  # the general observation cell, below the "Observações" label (shown by the template formulas)
            note_ref = f"{DN.num_to_col(pos[0])}{pos[1] + 1}"
            if TR._text(cells.get((pos[0], pos[1] + 1))):
                prior["observacoes_matriz"] += 1
            sh.set(note_ref, matrix_note(result, lines, names))
        matrix_rows = len(lines)
        minutes = result["matriz"]["minutos_aula"]
        mval = minutes["valor"] if minutes["status"] == "verificado" else minutes.get("valor_proposto")
        pos = TR.find_label(cells, "tempo", "hora-aula") or TR.find_label(cells, "hora aula")
        if pos:
            sh.set(f"{DN.num_to_col(pos[0] + 1)}{pos[1]}", mval, yellow=mval is None or minutes["status"] != "verificado")
        pos = TR.find_label(cells, "ano", "vigencia")
        if pos:  # without a validity year in the result the cell is emptied and marked: the previous cycle's year never stays
            v = result["matriz"]["selecao"].get("vigencia")
            sh.set(f"{DN.num_to_col(pos[0] + 1)}{pos[1]}", (int(v) if str(v).isdigit() else v) if v else None, yellow=not v)
        changed[paths[mtab["nome"]]] = sh.finish(drop_formula_cache=True)
    else:
        avisos.append(f"O template não tem a aba de matriz de {uf} com o layout esperado; a matriz não foi preenchida.")
        bloqueios.append(f"LAYOUT_MATRIZ_AUSENTE: a aba de matriz de {uf} não tem o layout esperado")

    if not changed:
        raise FillError("NADA_PREENCHIDO", "Nada pôde ser preenchido no template: " + " ".join(avisos))
    if styles.output() is not None:
        changed["xl/styles.xml"] = styles.output()
    wbx = parts["xl/workbook.xml"].decode("utf-8")
    if "<calcPr" in wbx:
        wbx = re.sub(r"<calcPr\b([^>]*?)/>", lambda m: "<calcPr" + re.sub(r'\s*fullCalcOnLoad="\w+"', "", m.group(1)) + ' fullCalcOnLoad="1"/>', wbx)
    else:  # calcPr comes right after sheets/definedNames in the workbook schema
        anchor = "</definedNames>" if "</definedNames>" in wbx else "</sheets>"
        wbx = wbx.replace(anchor, anchor + '<calcPr fullCalcOnLoad="1"/>', 1)
    if somente_uf and mtab:
        wbx = _hide_other_matrix_tabs(wbx, parts, paths, changed, mtab["nome"])
    changed["xl/workbook.xml"] = wbx
    # calcChain.xml lists every formula cell; a filled cell that held a formula would make Excel repair the file.
    # Without it Excel rebuilds the chain when it opens the workbook.
    drop = {"xl/calcChain.xml"}
    changed["xl/_rels/workbook.xml.rels"] = re.sub(r'<Relationship\b[^>]*calcChain[^>]*/>', "", parts["xl/_rels/workbook.xml.rels"].decode("utf-8"))
    changed["[Content_Types].xml"] = re.sub(r'<Override\b[^>]*calcChain[^>]*/>', "", parts["[Content_Types].xml"].decode("utf-8"))
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w") as zo:
        for info in infos:
            if info.filename in drop:
                continue
            data = changed[info.filename].encode("utf-8") if info.filename in changed else parts[info.filename]
            zo.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    tmp.replace(out)
    if (criados or reusados) and not prior["orientacoes"] and (prior["matriz_linhas"] or prior["observacoes_matriz"]):
        # a new cycle: what the matrix tab held belongs to the previous cycle, so there is no fill of this year to compare
        avisos.append(f"A aba de matriz de {uf} trazia o preenchimento do ciclo anterior ({prior['matriz_linhas']} linha(s), {prior['observacoes_matriz']} observação(ões)). "
                      f"Nada dele ficou na cópia: a aba mostra só a matriz de {ano}.")
    elif any(prior.values()):
        avisos.append(f"O template enviado já tinha preenchimento de {uf} {ano} ({prior['orientacoes']} linha(s) de orientação, {prior['matriz_linhas']} linha(s) de matriz, "
                      f"{prior['observacoes_matriz']} observação(ões) na aba de matriz). Nada desse preenchimento ficou na cópia; para comparar com o resultado, use o comando paridade.")
    record = {"arquivo": str(out), "uf": uf, "ano": ano, "execucao_id": result["execucao"]["id"], "orientacoes": counts, "linhas_matriz": matrix_rows,
              "avisos": avisos, "bloqueios": bloqueios, "entrega_valida": not bloqueios, "blocos_criados": criados, "blocos_reaproveitados": reusados, "preenchimento_anterior": prior,
              "resultado_sha256": result["execucao"]["conteudo_sha256"], "arquivo_sha256": file_sha256(out),
              "gerado_em": _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()}
    SR.write_json(run_dir / RECORD_FILE, record)
    return record


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
