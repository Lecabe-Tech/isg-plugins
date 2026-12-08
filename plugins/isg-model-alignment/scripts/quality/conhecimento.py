"""Knowledge base of the agent (decision of 07/12/2026): decisions that change an orientation or the matrix live there.

The Notion base "Base de conhecimento do agente" (collection 4223eb42-d128-8137-af15-000b5c17f5f3) holds rules, corrections
and lessons written and approved by the analysts (the panel's Conhecimento tab). Only records with Status "Aprovado"
guide the agent. The review queue no longer opens "general decisions" (types decisao / conflito): before deciding, the
agent reads the approved records; when one settles a question it applies it here, citing it; when none does, the doubt
stays in the affected orientation or component, and the analyst records the rule in the knowledge base afterwards.

Like the rest of the engine this module never talks to Notion. The flow is:

  1. `conhecimento-consulta`   prints the read-only SQL (approved records of the UF and year, or of every UF/year);
                               the agent runs it with the Notion connector (notion-query-data-sources).
  2. `conhecimento-registrar`  saves what the query returned as `conhecimento.json` in the run folder. Records that are
                               not "Aprovado", or are of another UF or year, are dropped and counted.
  3. `conhecimento-aplicar`    records that ONE approved record settles ONE question (a typed `tema`), citing it.

The analysis modules read the applications (`applications`) when they build the result: matrix in force
(matriz_vigente), applicable orientation codes (codigos_aplicaveis), the value inside a range printed by the source
(valor_faixa) and "the ICE requires it, the matrix does not offer it" (normativo_vs_oferta). Nothing is applied from a
record that is not in the saved snapshot. Standard library only.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import quality_run as RUN
import source_resolver as SR

FILE = "conhecimento.json"
DATA_SOURCE_ID = "4223eb42-d128-8137-af15-000b5c17f5f3"
APPROVED = "Aprovado"
PREFIX = "Base de conhecimento"
TEMAS = {
    "matriz_vigente": "a matriz selecionada é a propedêutica de 9h vigente para a UF e o ano",
    "codigos_aplicaveis": "quais códigos de orientação se aplicam (valor JSON: {\"pedagogicas\": [...], \"gestao\": [...], \"exclusoes\": [{\"codigo\", \"motivo\"}]})",
    "valor_faixa": "valor a usar quando a fonte imprime uma faixa (alvo: id ou nome do componente, ou *; valor: maximo, minimo ou o número)",
    "normativo_vs_oferta": "como tratar 'o ICE prevê, a matriz não oferece' (alvo: nome do componente do ICE, ou *; valor: o tratamento)",
}
FIELDS = {  # snapshot key: names accepted in what the connector returned (SQL alias or Notion property)
    "url": ("url", "id"),
    "conhecimento": ("conhecimento", "Conhecimento"),
    "status": ("status", "Status"),
    "categoria": ("categoria", "Categoria"),
    "etapa": ("etapa", "Etapa"),
    "uf": ("uf", "UF"),
    "ano": ("ano", "Ano"),
    "orientacao": ("orientacao", "Orientação ao agente"),
    "contexto": ("contexto", "Contexto e evidência"),
    "fonte": ("fonte", "Fonte"),
    "atualizado_em": ("atualizado_em", "Atualizado em"),
}


class KnowledgeError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def query(uf: str, ano: int) -> dict:
    """Read-only SQL for notion-query-data-sources: approved records of this UF and year plus those valid for every UF/year."""
    src = f"collection://{DATA_SOURCE_ID}"
    q = (f'SELECT url, "Conhecimento" AS conhecimento, "Status" AS status, "Categoria" AS categoria, "Etapa" AS etapa, "UF" AS uf, '
         f'CAST("Ano" AS INTEGER) AS ano, "Orientação ao agente" AS orientacao, "Contexto e evidência" AS contexto, "Fonte" AS fonte, '
         f'"Atualizado em" AS atualizado_em FROM "{src}" WHERE "Status" = \'{APPROVED}\' '
         f'AND (COALESCE("UF", \'\') = \'\' OR "UF" = \'{uf}\') AND ("Ano" IS NULL OR CAST("Ano" AS INTEGER) = {int(ano)}) '
         'ORDER BY "Atualizado em" DESC')
    return {"data_source_urls": [src], "query": q}


def _rows(raw) -> list:
    if isinstance(raw, str):
        p = Path(raw)
        raw = json.loads(p.read_text(encoding="utf-8") if p.exists() else raw)
    if isinstance(raw, dict):
        for key in ("results", "rows", "registros"):
            if isinstance(raw.get(key), list):
                return raw[key]
        return [raw]
    if isinstance(raw, list):
        return raw
    raise KnowledgeError("CONHECIMENTO_INVALIDO", "A resposta da consulta não é uma lista de registros.")


def _pick(row: dict, names) -> object:
    for n in names:
        if n in row and row[n] not in (None, ""):
            return row[n]
    return None


def _year(v):
    if v in (None, ""):
        return None
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def _norm(row: dict) -> dict:
    rec = {k: _pick(row, names) for k, names in FIELDS.items()}
    rec["ano"] = _year(rec["ano"])
    rec["uf"] = (str(rec["uf"]).strip().upper() or None) if rec["uf"] else None
    for k in ("url", "conhecimento", "status", "categoria", "etapa", "orientacao", "contexto", "fonte", "atualizado_em"):
        rec[k] = str(rec[k]).strip() if rec[k] is not None else None
    return rec


def load(run_dir: Path) -> dict | None:
    return SR.read_json(Path(run_dir) / FILE)


def register(run_dir: Path, raw, unavailable: str = "") -> dict:
    """Saves the approved records of the run's UF and year. Applications whose record is no longer approved are dropped.
    `unavailable` (the reason) records that the base could not be read: the run goes on without it, and says so."""
    run_dir = Path(run_dir)
    manifest = RUN.load_manifest(run_dir)
    uf, ano = manifest["uf"], int(manifest["ano"])
    kept, dropped = [], []
    if unavailable.strip():
        raw = []
    for row in _rows(raw):
        if not isinstance(row, dict):
            continue
        rec = _norm(row)
        why = None
        if not rec["url"] or not rec["conhecimento"]:
            why = "registro sem url ou sem título"
        elif rec["status"] != APPROVED:
            why = f"status {rec['status'] or 'vazio'} (só '{APPROVED}' orienta o agente)"
        elif rec["uf"] not in (None, uf):
            why = f"de outra UF ({rec['uf']})"
        elif rec["ano"] not in (None, ano):
            why = f"de outro ano ({rec['ano']})"
        (dropped if why else kept).append({**rec, "motivo": why} if why else rec)
    prev = load(run_dir) or {}
    urls = {r["url"] for r in kept}
    apps = [a for a in prev.get("aplicacoes") or [] if a["registro"] in urls]
    lost = [a for a in prev.get("aplicacoes") or [] if a["registro"] not in urls]
    if unavailable.strip():
        apps, lost = [], list(prev.get("aplicacoes") or [])
    data = {"versao": 1, "fonte": f"collection://{DATA_SOURCE_ID}", "uf": uf, "ano": ano, "consultada_em": RUN.now(),
            "indisponivel": unavailable.strip() or None, "registros": kept, "descartados": len(dropped), "aplicacoes": apps}
    SR.write_json(run_dir / FILE, data)
    return {"registros": len(kept), "descartados": [{"conhecimento": d["conhecimento"], "motivo": d["motivo"]} for d in dropped],
            "aplicacoes_mantidas": len(apps), "aplicacoes_removidas": [f"{a['tema']} ({a['titulo']})" for a in lost]}


def _parse_value(tema: str, valor):
    if tema == "matriz_vigente":
        return (str(valor).strip() or None) if valor is not None else None
    if tema == "codigos_aplicaveis":
        v = json.loads(valor) if isinstance(valor, str) else valor
        if not isinstance(v, dict) or not all(isinstance(v.get(k), list) for k in ("pedagogicas", "gestao")):
            raise KnowledgeError("VALOR_INVALIDO", 'Para codigos_aplicaveis informe {"pedagogicas": [...], "gestao": [...]} (exclusoes opcional).')
        codes = [str(c).strip().upper() for k in ("pedagogicas", "gestao") for c in v[k]]
        if not codes or any(not re.fullmatch(r"[A-Z]{1,4}\d+", c) for c in codes):
            raise KnowledgeError("VALOR_INVALIDO", "Códigos de orientação inválidos ou vazios.")
        excl = [{"codigo": str(e["codigo"]).strip().upper(), "motivo": str(e.get("motivo") or "").strip() or "excluído pela base de conhecimento"}
                for e in v.get("exclusoes") or []]
        return {"pedagogicas": [str(c).strip().upper() for c in v["pedagogicas"]], "gestao": [str(c).strip().upper() for c in v["gestao"]], "exclusoes": excl}
    if tema == "valor_faixa":
        s = str(valor if valor is not None else "").strip().lower().replace("á", "a").replace("í", "i")
        if s in ("maximo", "max", "minimo", "min"):
            return "maximo" if s.startswith("max") else "minimo"
        try:
            n = float(s.replace(",", "."))
        except ValueError:
            raise KnowledgeError("VALOR_INVALIDO", "Para valor_faixa use maximo, minimo ou um número.") from None
        if n < 0:
            raise KnowledgeError("VALOR_INVALIDO", "O valor não pode ser negativo.")
        return int(n) if n.is_integer() else n
    if tema == "normativo_vs_oferta":
        s = str(valor or "").strip()
        if len(s) < 10:
            raise KnowledgeError("VALOR_INVALIDO", "Descreva o tratamento definido no registro (pelo menos 10 caracteres).")
        return s
    raise KnowledgeError("TEMA_DESCONHECIDO", f"Tema desconhecido: {tema}. Use: {', '.join(TEMAS)}.")


def apply(run_dir: Path, registro: str, tema: str, alvo: str | None = None, valor=None) -> dict:
    """Records that the approved record `registro` (url) settles the question `tema` (for `alvo`)."""
    run_dir = Path(run_dir)
    data = load(run_dir)
    if not data:
        raise KnowledgeError("CONHECIMENTO_NAO_CONSULTADO", "Consulte a base de conhecimento e registre o resultado (conhecimento-registrar) antes de aplicar um registro.")
    if tema not in TEMAS:
        raise KnowledgeError("TEMA_DESCONHECIDO", f"Tema desconhecido: {tema}. Use: {', '.join(TEMAS)}.")
    key = _url_key(registro)
    rec = next((r for r in data["registros"] if _url_key(r["url"]) == key), None)
    if not rec:
        raise KnowledgeError("REGISTRO_NAO_APROVADO", "Este registro não está entre os aprovados consultados para esta UF e ano: "
                             "só um registro 'Aprovado' da base de conhecimento decide. Sem registro, deixe a dúvida no item.")
    alvo = (alvo or "").strip() or None
    if tema in ("valor_faixa", "normativo_vs_oferta") and not alvo:
        raise KnowledgeError("ALVO_OBRIGATORIO", "Informe o alvo (componente, ou * para todos).")
    if tema in ("matriz_vigente", "codigos_aplicaveis"):
        alvo = None
    app = {"tema": tema, "alvo": alvo, "valor": _parse_value(tema, valor), "registro": rec["url"], "titulo": rec["conhecimento"], "aplicado_em": RUN.now()}
    data["aplicacoes"] = [a for a in data["aplicacoes"] if not (a["tema"] == tema and a["alvo"] == alvo)] + [app]
    SR.write_json(run_dir / FILE, data)
    return app


def _url_key(u: str) -> str:
    m = re.findall(r"[0-9a-fA-F]{32}", (u or "").replace("-", ""))
    return m[-1].lower() if m else (u or "").strip()


def applications(run_dir: Path, tema: str) -> list:
    data = load(run_dir) or {}
    return [a for a in data.get("aplicacoes") or [] if a["tema"] == tema]


def cite(app: dict) -> str:
    return f"{PREFIX}: “{app['titulo']}” ({app['registro']})"


def fold(s: str) -> str:
    import unicodedata

    return re.sub(r"\s+", " ", "".join(ch for ch in unicodedata.normalize("NFD", str(s or "")) if unicodedata.category(ch) != "Mn")).strip().lower()


def for_target(apps: list, *names) -> dict | None:
    """The application for this component (by id or name), or the general one (alvo *)."""
    keys = {fold(n) for n in names if n}
    exact = next((a for a in apps if fold(a["alvo"]) in keys), None)
    return exact or next((a for a in apps if a["alvo"] == "*"), None)


def summary(run_dir: Path) -> dict:
    data = load(run_dir)
    if not data:
        return {"consultada": False, "registros": 0, "aplicacoes": []}
    return {"consultada": not data.get("indisponivel"), "indisponivel": data.get("indisponivel"), "consultada_em": data["consultada_em"],
            "registros": len(data["registros"]), "descartados": data.get("descartados", 0),
            "aplicacoes": [{"tema": a["tema"], "alvo": a["alvo"], "valor": a["valor"], "titulo": a["titulo"], "registro": a["registro"]} for a in data["aplicacoes"]]}
