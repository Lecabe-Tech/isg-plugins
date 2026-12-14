"""Check of the downloaded inputs before the analysis starts (lesson of MG 2027, QUA-18).

A request stayed three days in "Analisando Orientações" because its main document (8.7 MB) did not come through the
connector, and the signed link answered "sem acesso". A download that fails does not always fail loudly: the file can be
missing, empty, cut short or be the error page of the link saved under the document's name. This module looks at the
BYTES in the inputs folder and answers, per file, whether there is a real document there, and, for the whole request,
whether the analysis has what it needs to start. It never opens the content as evidence and never changes a file.

Expected files (optional, written from the request): [{"nome", "papel": estado | matriz | template | ice, "tamanho"?}].
Standard library only.
"""
from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

ROLES = ("estado", "matriz", "template", "ice")
IGNORED = {"origem.json", "esperados.json"}
ZIP_EXT = {".xlsx", ".docx", ".pptx", ".xlsm"}
OLE_EXT = {".doc", ".xls", ".ppt"}
TEXT_EXT = {".txt", ".csv", ".html", ".htm", ".md", ".json"}
MAGIC = {".pdf": (b"%PDF-",), ".png": (b"\x89PNG\r\n\x1a\n",), ".jpg": (b"\xff\xd8\xff",), ".jpeg": (b"\xff\xd8\xff",)}
ERROR_PAGE = (b"<!doctype", b"<html", b"<?xml", b"{", b"<error", b"accessdenied", b"access denied", b"sem acesso")


class InputCheckError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _looks_like_error_page(head: bytes) -> bool:
    start = head.lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    return any(start.startswith(mark) for mark in ERROR_PAGE)


def check_file(path: Path) -> dict:
    """{'nome', 'tamanho', 'sha256', 'ok', 'problemas': [{'codigo', 'detalhe'}]} for one downloaded file."""
    path = Path(path)
    size = path.stat().st_size
    out = {"nome": path.name, "tamanho": size, "sha256": _sha256(path), "ok": True, "problemas": []}

    def problem(code: str, detail: str) -> None:
        out["ok"] = False
        out["problemas"].append({"codigo": code, "detalhe": detail})
    if size == 0:
        problem("ARQUIVO_VAZIO", "O arquivo tem 0 bytes: o download não trouxe conteúdo.")
        return out
    ext = path.suffix.lower()
    with open(path, "rb") as fh:
        head = fh.read(2048)
        fh.seek(max(0, size - 2048))
        tail = fh.read()
    binary = ext in MAGIC or ext in ZIP_EXT or ext in OLE_EXT
    if binary and _looks_like_error_page(head):
        problem("NAO_E_O_DOCUMENTO", f"O arquivo tem nome de {ext} mas o conteúdo é texto (página ou mensagem de erro do download, "
                                     f"{size} bytes): o documento não foi baixado.")
        return out
    if ext in MAGIC and not head.startswith(MAGIC[ext]):
        problem("NAO_E_O_DOCUMENTO", f"O conteúdo não começa como um arquivo {ext}: o download não trouxe o documento.")
    elif ext == ".pdf" and b"%%EOF" not in tail:
        problem("ARQUIVO_CORTADO", "O PDF não tem o fim do arquivo (%%EOF): o download foi interrompido antes de terminar.")
    elif ext in ZIP_EXT:
        try:
            with zipfile.ZipFile(path) as z:
                bad = z.testzip()
            if bad:
                problem("ARQUIVO_CORTADO", f"O arquivo está corrompido (parte '{bad}'): baixe de novo.")
        except (zipfile.BadZipFile, OSError):
            problem("NAO_E_O_DOCUMENTO" if not head.startswith(b"PK") else "ARQUIVO_CORTADO",
                    f"O arquivo não abre como {ext}: o download não trouxe o documento inteiro.")
    elif ext in OLE_EXT and not head.startswith(b"\xd0\xcf\x11\xe0"):
        problem("NAO_E_O_DOCUMENTO", f"O conteúdo não começa como um arquivo {ext}: o download não trouxe o documento.")
    elif ext in TEXT_EXT and not head.strip():
        problem("ARQUIVO_VAZIO", "O arquivo só tem espaços em branco.")
    return out


def _norm(name: str) -> str:
    return " ".join(str(name).split()).casefold()


def check(folder: Path, expected: list | None = None) -> dict:
    """Every file of the inputs folder (subfolders included) and, when the expected list is given, what is missing and
    whether the analysis can start: at least one good state document and a good template."""
    folder = Path(folder)
    if not folder.is_dir():
        raise InputCheckError("PASTA_AUSENTE", f"A pasta de entradas não existe: {folder}")
    files = sorted(p for p in folder.rglob("*") if p.is_file() and p.name not in IGNORED and not p.name.startswith(("~$", ".")))
    checked = []
    for p in files:
        c = check_file(p)
        c["caminho"] = str(p.relative_to(folder))
        checked.append(c)
    origin = {}
    for o in folder.rglob("origem.json"):
        try:
            data = json.loads(o.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for item in data if isinstance(data, list) else data.get("arquivos", []) if isinstance(data, dict) else []:
            if isinstance(item, dict) and item.get("nome") and item.get("sha256"):
                origin[_norm(item["nome"])] = str(item["sha256"]).lower()
    for c in checked:
        declared = origin.get(_norm(c["nome"]))
        if declared and declared != c["sha256"]:
            c["ok"] = False
            c["problemas"].append({"codigo": "HASH_DIFERENTE", "detalhe": "O sha256 do arquivo não é o registrado em origem.json: a cópia mudou depois do download."})
    out = {"pasta": str(folder), "arquivos": checked, "faltando": [], "essenciais": None, "pode_iniciar": None, "o_que_falta": []}
    if expected is None:
        return out
    if not isinstance(expected, list) or any(not isinstance(e, dict) or not e.get("nome") or e.get("papel") not in ROLES for e in expected):
        raise InputCheckError("ESPERADOS_INVALIDOS", 'A lista de esperados é [{"nome", "papel": estado | matriz | template | ice, "tamanho" (opcional)}].')
    by_name = {_norm(c["nome"]): c for c in checked}
    good = {role: 0 for role in ROLES}
    for e in expected:
        c = by_name.get(_norm(e["nome"]))
        if c is None:
            out["faltando"].append({"nome": e["nome"], "papel": e["papel"], "codigo": "ARQUIVO_AUSENTE", "detalhe": "O arquivo da solicitação não está na pasta de entradas: não foi baixado."})
            continue
        c["papel"] = e["papel"]
        size = e.get("tamanho")
        if isinstance(size, int) and not isinstance(size, bool) and size > 0 and size != c["tamanho"]:
            c["ok"] = False
            c["problemas"].append({"codigo": "TAMANHO_DIFERENTE", "detalhe": f"A solicitação informa {size} bytes e o arquivo baixado tem {c['tamanho']}: o download veio incompleto ou é outro arquivo."})
        if c["ok"]:
            good[e["papel"]] += 1
    asked = {role: sum(1 for e in expected if e["papel"] == role) for role in ROLES}
    missing = []
    if good["estado"] == 0:
        missing.append("nenhum documento do estado (orientações) foi baixado inteiro" if asked["estado"] else "a solicitação não traz documento do estado (orientações)")
    if good["template"] == 0:
        missing.append("o template do cluster não foi baixado inteiro" if asked["template"] else "a solicitação não traz o template do cluster")
    out["essenciais"] = {"estado": good["estado"], "template": good["template"], "matriz": good["matriz"], "ice": good["ice"]}
    out["pode_iniciar"] = not missing
    out["o_que_falta"] = missing
    return out


def summary(r: dict) -> str:
    bad = [c for c in r["arquivos"] if not c["ok"]]
    parts = [f"{len(r['arquivos']) - len(bad)} de {len(r['arquivos'])} arquivo(s) conferido(s) sem problema"]
    for c in bad:
        parts.append(f"{c['nome']}: " + "; ".join(p["codigo"] + " (" + p["detalhe"] + ")" for p in c["problemas"]))
    for m in r["faltando"]:
        parts.append(f"{m['nome']}: {m['codigo']} ({m['detalhe']})")
    return ". ".join(parts) + "."
