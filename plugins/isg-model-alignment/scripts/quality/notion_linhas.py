"""Converte o resultado de uma análise de Qualidade nas linhas das bases de resultados do Notion.

Regra de trabalho do plugin (07/12/2026, vale para toda análise, agendada ou não): o resultado é gravado nas cinco bases
de resultados do Notion (o painel só lê delas) e conferido caractere por caractere. O procedimento está em
skills/analisar/REGRAS-DE-TRABALHO.md. Este conversor monta as linhas; quem grava é o agente, com o conector do Notion.

Uso (Python 3.11+, só biblioteca padrão; <plugin> = pasta do plugin instalado):

  Fase 1 — linha da execução (crie esta página primeiro e guarde a URL):
    py -3 -I <plugin>/scripts/quality/notion_linhas.py execucao --pasta <Qualidade-UF-ANO> --solicitacao <url da solicitação> [--obs-agente <arquivo.txt>]

  Fase 2 — linhas filhas, em lotes prontos para notion-create-pages:
    py -3 -I <plugin>/scripts/quality/notion_linhas.py filhas --pasta <Qualidade-UF-ANO> --exec-url <url da execução criada> [--lote 25]

  Conferência: `sql --qual totais|orientacoes|componentes|fila` imprime cada SQL; `conferir` compara o que o Notion devolveu.

A fase 1 grava <pasta>/notion/execucao.json. A fase 2 grava <pasta>/notion/lote_NN_<base>.json,
cada um com {"data_source_id": ..., "pages": [{"properties": {...}}, ...]} e um indice.json com as contagens
esperadas. O agente só envia os lotes; nenhum valor é decidido por ele.

Fila de revisão (decisão de 07/12/2026): só itens de orientação ou de componente. Decisões que mudam uma orientação ou a
matriz vão para a base de conhecimento do agente, não para "decisões gerais"; por isso este conversor NUNCA grava linhas
do tipo decisao ou conflito. Se a fila vier de um plugin antigo com esses tipos, eles ficam fora dos lotes e são
listados em indice.json["fora_da_fila"] (e no aviso impresso), para não se perderem em silêncio.


Formatos seguem a execução do CE 2026 já gravada (QUA-15-r1), que o painel lê:
  Execução "<UF> <ano> — <id>", chaves "<UF>-<ano>-<QUA16r1>-<código>",
  Referência da fila "<UF>-<ano>-<QUA16r1>-G-<TIPO>-<referência>" (o painel procura os sufixos
  "-ORIENTACAO-<código>" e "-COMPONENTE-<id>").
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
import re
import subprocess
import sys
from pathlib import Path

EXEC = "4223eb42-d128-8159-8ae8-000bce611135"
ORI = "4223eb42-d128-815a-8326-000b67ed8ea4"
COMP = "4223eb42-d128-81aa-b28d-000b401ab464"
FILA = "4223eb42-d128-81c3-aa1d-000b87020c35"
MAT = "4223eb42-d128-817c-8ea1-000b7c746d43"

HERE = Path(__file__).resolve().parent
MAX_TXT = 1900  # limite seguro por propriedade de texto do Notion (2000)


def corta(s: str | None, n: int = MAX_TXT) -> str:
    s = (s or "").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def ler_resultado(pasta: Path) -> dict:
    return json.loads((pasta / "execucao" / "resultado_qualidade.v1.json").read_text(encoding="utf-8"))


def prefixo(r: dict) -> str:
    e = r["execucao"]
    return f"{e['uf']}-{e['ano']}-{e['id'].replace('-r', 'r').replace('-', '')}"  # QUA-16-r1 -> QUA16r1


def cli_plugin() -> Path:
    """O programa da análise deste mesmo plugin (a fila sai da mesma versão que gerou o resultado)."""
    return HERE / "resultado_qualidade.py"


def versao_plugin() -> str:
    try:
        return json.loads((HERE.parents[1] / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")).get("version") or "desconhecida"
    except (OSError, ValueError):
        return "desconhecida"


TIPOS_FILA = ("orientacao", "componente")  # 07/12/2026: sem decisao/conflito (vão para a base de conhecimento)


def ler_revisao(pasta: Path) -> dict:
    res = pasta / "execucao" / "resultado_qualidade.v1.json"
    out = subprocess.run([sys.executable, str(cli_plugin()), "revisao-fila", str(res), "--json"], capture_output=True)
    d = json.loads(out.stdout.decode("utf-8"))
    if not d.get("ok"):
        raise SystemExit(f"revisao-fila falhou: {d.get('message')}")
    return d["data"]


def separar_fila(fila: list[dict]) -> tuple[list[dict], list[dict]]:
    """(itens gravados, itens de tipo decisao/conflito que ficam fora da fila). A ordem é refeita sem lacunas."""
    dentro = [dict(f) for f in fila if f["tipo"] in TIPOS_FILA]
    fora = [f for f in fila if f["tipo"] not in TIPOS_FILA]
    for n, f in enumerate(dentro, start=1):
        f["ordem"] = n
    return dentro, fora


def ler_fila(pasta: Path) -> list[dict]:
    dentro, fora = separar_fila(ler_revisao(pasta)["fila"])
    if fora:
        print(f"AVISO: {len(fora)} item(ns) de decisão geral (decisao/conflito) ficaram fora da fila: atualize o plugin; "
              "a decisão vai para a base de conhecimento ou para a orientação/componente afetado. "
              + "; ".join(f"{f['tipo']}: {f['referencia']}" for f in fora), file=sys.stderr)
    return dentro


def iniciada_em(pasta: Path) -> str | None:
    inv = pasta / "execucao" / "inventario.json"
    if inv.exists():
        return json.loads(inv.read_text(encoding="utf-8")).get("iniciada_em")
    return None


def fase_execucao(pasta: Path, solicitacao: str, obs_agente: str) -> dict:
    r = ler_resultado(pasta)
    e = r["execucao"]
    comp = r["orientacoes"]["completude"]
    sim = comp["pedagogicas"]["sim"] + comp["gestao"]["sim"]
    nao = comp["pedagogicas"]["nao"] + comp["gestao"]["nao"]
    pend = comp["pedagogicas"]["pendentes"] + comp["gestao"]["pendentes"]
    fila = ler_fila(pasta)
    min_aula = r["matriz"].get("minutos_aula") or {}
    pendencias = sorted({p["codigo"] for p in r.get("pendencias", []) if p.get("bloqueia_completude")})
    obs = f"Fila: {len(fila)} item(ns). Pendências que impedem o status completo: {', '.join(pendencias) or 'nenhuma'}."
    revisao = ler_revisao(pasta)
    if revisao.get("configuracao"):
        obs += " Configuração da Qualidade (uma vez, fora da fila): " + ", ".join(c["codigo"] for c in revisao["configuracao"]) + "."
    if revisao.get("entradas"):
        obs += " Arquivos de entrada com problema: " + ", ".join(c["codigo"] + (f" ({c['fonte_id']})" if c.get("fonte_id") else "") for c in revisao["entradas"]) + "."
    props = {
        "Execução": f"{e['uf']} {e['ano']} — {e['id']}",
        "UF": e["uf"],
        "Ano": e["ano"],
        "Revisão": e["revisao"],
        "Modalidade": "propedêutico 9h",
        "Status Claude": e["status"],
        "Validação humana": "Aguardando",
        "Sim (Claude)": sim,
        "Não (Claude)": nao,
        "Pendentes (Claude)": pend,
        "Itens na fila": len(fila),
        "Motor": f"{e['motor_versao']} · plugin {versao_plugin()}",
        "SHA-256 conteúdo": e["conteudo_sha256"],
        "Observações": corta(obs),
        "Observações do agente": corta(obs_agente),
        "Solicitação": [solicitacao],
        "date:Gerado em:start": e["gerado_em"],
        "date:Gerado em:is_datetime": 1,
    }
    if min_aula.get("status") == "verificado" and min_aula.get("valor"):
        props["Hora-aula (min)"] = min_aula["valor"]
    ini = iniciada_em(pasta)
    if ini:
        props["date:Iniciada em:start"] = ini
        props["date:Iniciada em:is_datetime"] = 1
    return {"data_source_id": EXEC, "pages": [{"properties": props}],
            "conferencia": {"sim": sim, "nao": nao, "pendentes": pend, "fila": len(fila)}}


def evid(evs: list[dict]) -> tuple[str, str]:
    unidades = list(dict.fromkeys(x.get("unidade") or x.get("fonte_id") or "" for x in evs))
    trechos = [x.get("trecho_literal") or "" for x in evs if x.get("trecho_literal")]
    return corta("; ".join(u for u in unidades if u)), corta(" | ".join(trechos))


def linhas_orientacoes(r: dict, pre: str, exec_url: str) -> list[dict]:
    e = r["execucao"]
    out = []
    for tipo_chave, tipo in (("pedagogicas", "pedagógica"), ("gestao", "gestão")):
        for o in r["orientacoes"][tipo_chave]:
            onde, trecho = evid(o.get("evidencias") or [])
            just = o.get("justificativa") or "; ".join(o.get("motivos") or [])
            p = {
                "Chave": f"{pre}-{o['codigo']}",
                "Código": o["codigo"],
                "Grupo": re.match(r"[A-Z]+", o["codigo"]).group(0),
                "Tipo": tipo,
                "Presença (Claude)": o.get("presenca") or "Pendente",
                "Status Claude": o["status"],
                "Revisar": "__YES__" if o.get("revisar") else "__NO__",
                "Justificativa": corta(just),
                "Orientação (referência)": corta(o.get("texto_referencia")),
                "Evidência (doc:pág)": onde,
                "Trecho": trecho,
                "UF": e["uf"],
                "Ano": e["ano"],
                "Execução": [exec_url],
            }
            if o.get("confianca") is not None and o.get("presenca"):
                p["Confiança"] = o["confianca"]
            out.append(p)
    return out


def linhas_componentes(r: dict, pre: str, exec_url: str) -> list[dict]:
    e = r["execucao"]
    out = []
    for c in r["matriz"]["componentes"]:
        a = c.get("aulas_semanais") or {}
        evs = [a[s]["evidencia"] for s in ("serie1", "serie2", "serie3") if (a.get(s) or {}).get("evidencia")] + (c.get("evidencias") or [])
        onde, _ = evid(evs)
        just = c.get("justificativa_classificacao") or ""
        if c.get("motivos"):
            just += " | Motivos: " + "; ".join(c["motivos"])
        p = {
            "Chave": f"{pre}-{c['id']}",
            "ID componente": c["id"],
            "Componente": corta(c["nome_original"]),
            "Classificação (Claude)": c.get("classificacao"),
            "Status classificação": "revisar" if c.get("classificacao_status") != "aceita" or c.get("revisar") else "aceita",
            "Revisar": "__YES__" if c.get("revisar") else "__NO__",
            "Justificativa": corta(just),
            "Evidência (doc:pág)": onde,
            "UF": e["uf"],
            "Ano": e["ano"],
            "Execução": [exec_url],
        }
        for i in (1, 2, 3):
            v = (a.get(f"serie{i}") or {}).get("valor")
            if isinstance(v, (int, float)):
                p[f"Aulas {i}ª série"] = v
        out.append({k: v for k, v in p.items() if v is not None})
    return out


TITULO = {"orientacao": "Orientação {}", "componente": "Componente {}"}


def titulo_fila(f: dict) -> str:
    ref = f["referencia"]
    if f["tipo"] == "componente" and ref.startswith("MATRIZ "):  # questões da matriz como um todo (seleção, hora-aula, totais)
        return ref.split(" ", 1)[1]
    return TITULO[f["tipo"]].format(ref)


def chave_fila(f: dict) -> str:
    """Final da Referência que o painel procura (endsWith): '-ORIENTACAO-<código>' ou '-COMPONENTE-<id>'. O nome do
    componente fica só no Item. Itens da matriz inteira: '-COMPONENTE-MATRIZ'; componente do ICE fora da matriz:
    '-COMPONENTE-ICE-<NOME>'."""
    ref = f["referencia"]
    if f["tipo"] == "orientacao":
        return ref
    head, _, rest = ref.partition(" ")
    if re.fullmatch(r"C\d{3}", head) or head == "MATRIZ":
        return head
    import unicodedata
    nome = "".join(ch for ch in unicodedata.normalize("NFD", rest) if unicodedata.category(ch) != "Mn")
    return head + "-" + "-".join(re.findall(r"[A-Za-z0-9]+", nome)).upper()


def linhas_fila(fila: list[dict], r: dict, pre: str, exec_url: str) -> list[dict]:
    e = r["execucao"]
    out = []
    for f in fila:
        if f["tipo"] not in TIPOS_FILA:
            raise SystemExit(f"Item de fila com tipo {f['tipo']!r}: a fila não grava decisões gerais (decisao/conflito).")
        ref = f["referencia"]
        onde = "; ".join(x if isinstance(x, str) else json.dumps(x, ensure_ascii=False) for x in (f.get("onde") or []))
        out.append({
            "Item": corta(f"{f['ordem']:02d} · " + titulo_fila(f), 200),
            "Tipo": f["tipo"],
            "Status": "Aberta",
            "Prioridade": f["prioridade"],
            "Ordem": f["ordem"],
            "Referência": f"{pre}-G-{f['tipo'].upper()}-{chave_fila(f)}",
            "O que decidir": corta(f.get("decisao")),
            "Motivos": corta("; ".join(f.get("motivos") or [])),
            "Onde (evidência)": corta(onde),
            "UF": e["uf"],
            "Ano": e["ano"],
            "Execução": [exec_url],
        })
    return out


def linhas_elementos(r: dict, pre: str, exec_url: str) -> list[dict]:
    e = r["execucao"]
    res = r["matriz"].get("resumo_por_elemento") or {}
    min_aula = (r["matriz"].get("minutos_aula") or {}).get("valor")
    out = []
    for i, el in enumerate(res.get("elementos") or [], 1):
        p = {
            "Chave": f"{pre}-E{i:02d}",
            "Elemento": el.get("elemento") or el.get("nome"),
            "Ordem": i,
            "Modelo do Integral": "Propedêutico 9h",
            "Base de cálculo": "plugin (sem decisão humana)",
            "UF": e["uf"],
            "Ano": e["ano"],
            "Execução": [exec_url],
        }
        if el.get("regra"):
            p["Regra"] = el["regra"]
        if min_aula:
            p["Hora-aula (min)"] = min_aula
        for s in (1, 2, 3):
            v = el.get(f"serie{s}", el.get(f"aulas_{s}"))
            if isinstance(v, (int, float)):
                p[f"Aulas {s}ª série"] = v
        out.append(p)
    return out


def fase_filhas(pasta: Path, exec_url: str, lote: int) -> dict:
    r = ler_resultado(pasta)
    pre = prefixo(r)
    dentro, fora = separar_fila(ler_revisao(pasta)["fila"])
    bases = {
        "orientacoes": (ORI, linhas_orientacoes(r, pre, exec_url)),
        "componentes": (COMP, linhas_componentes(r, pre, exec_url)),
        "fila": (FILA, linhas_fila(dentro, r, pre, exec_url)),
        "elementos": (MAT, linhas_elementos(r, pre, exec_url)),
    }
    dest = pasta / "notion"
    dest.mkdir(exist_ok=True)
    for velho in dest.glob("lote_*.json"):
        velho.unlink()
    indice = {"exec_url": exec_url, "prefixo": pre, "esperado": {}, "lotes": [],
              "fora_da_fila": [{"tipo": f["tipo"], "referencia": f["referencia"], "decisao": f.get("decisao")} for f in fora]}
    if fora:
        print(f"AVISO: {len(fora)} item(ns) decisao/conflito fora dos lotes (plugin antigo?); veja indice.json[fora_da_fila].", file=sys.stderr)
    n = 0
    for nome, (ds, linhas) in bases.items():
        indice["esperado"][nome] = len(linhas)
        for i in range(0, len(linhas), lote):
            n += 1
            arq = dest / f"lote_{n:02d}_{nome}.json"
            arq.write_text(json.dumps({"data_source_id": ds, "pages": [{"properties": p} for p in linhas[i:i + lote]]}, ensure_ascii=False, indent=1), encoding="utf-8")
            indice["lotes"].append({"arquivo": arq.name, "base": nome, "data_source_id": ds, "linhas": len(linhas[i:i + lote])})
    indice["conferencia"] = totais(bases["orientacoes"][1], bases["componentes"][1], bases["fila"][1], bases["elementos"][1])
    indice["sql_conferencia"] = sql_conferencia(exec_url)
    indice["sql_texto"] = {b: sql_texto(exec_url, b, esperado_texto(pasta, b)) for b in CAMPOS_TEXTO}
    (dest / "indice.json").write_text(json.dumps(indice, ensure_ascii=False, indent=1), encoding="utf-8")
    return indice


def totais(ori: list[dict], comp: list[dict], fila: list[dict], ele: list[dict]) -> dict:
    """Totais que o Notion tem de devolver depois da gravação (mesma ordem de colunas do SQL)."""
    def soma(rows, campo):
        return sum(r.get(campo) or 0 for r in rows)
    return {
        "ori_n": len(ori),
        "ori_sim": sum(r["Presença (Claude)"] == "Sim" for r in ori),
        "ori_nao": sum(r["Presença (Claude)"] == "Não" for r in ori),
        "ori_pend": sum(r["Presença (Claude)"] == "Pendente" for r in ori),
        "ori_revisar": sum(r["Revisar"] == "__YES__" for r in ori),
        "ori_chaves_distintas": len({r["Chave"] for r in ori}),
        "comp_n": len(comp),
        "comp_a1": soma(comp, "Aulas 1ª série"),
        "comp_a2": soma(comp, "Aulas 2ª série"),
        "comp_a3": soma(comp, "Aulas 3ª série"),
        "comp_revisar": sum(r["Revisar"] == "__YES__" for r in comp),
        "fila_n": len(fila),
        "fila_ordem_soma": sum(r["Ordem"] for r in fila),
        "fila_orientacao": sum(r["Tipo"] == "orientacao" for r in fila),
        "fila_componente": sum(r["Tipo"] == "componente" for r in fila),
        "ele_n": len(ele),
    }


def sql_conferencia(exec_url: str) -> dict:
    """Consulta única (notion-query-data-sources, modo sql) que devolve os mesmos totais de `totais`."""
    u = re.sub(r"^https?://[^/]+/(p/)?", "", exec_url.split("?")[0])  # só o id da página (sem endereço do site)
    ex = f"'%{u}%'"
    q = (
        f'SELECT (SELECT COUNT(*) FROM "collection://{ORI}" WHERE "Execução" LIKE {ex}) AS ori_n, '
        f'(SELECT COUNT(*) FROM "collection://{ORI}" WHERE "Execução" LIKE {ex} AND "Presença (Claude)"=\'Sim\') AS ori_sim, '
        f'(SELECT COUNT(*) FROM "collection://{ORI}" WHERE "Execução" LIKE {ex} AND "Presença (Claude)"=\'Não\') AS ori_nao, '
        f'(SELECT COUNT(*) FROM "collection://{ORI}" WHERE "Execução" LIKE {ex} AND "Presença (Claude)"=\'Pendente\') AS ori_pend, '
        f'(SELECT COUNT(*) FROM "collection://{ORI}" WHERE "Execução" LIKE {ex} AND "Revisar"=\'__YES__\') AS ori_revisar, '
        f'(SELECT COUNT(DISTINCT "Chave") FROM "collection://{ORI}" WHERE "Execução" LIKE {ex}) AS ori_chaves_distintas, '
        f'(SELECT COUNT(*) FROM "collection://{COMP}" WHERE "Execução" LIKE {ex}) AS comp_n, '
        f'(SELECT COALESCE(SUM("Aulas 1ª série"),0) FROM "collection://{COMP}" WHERE "Execução" LIKE {ex}) AS comp_a1, '
        f'(SELECT COALESCE(SUM("Aulas 2ª série"),0) FROM "collection://{COMP}" WHERE "Execução" LIKE {ex}) AS comp_a2, '
        f'(SELECT COALESCE(SUM("Aulas 3ª série"),0) FROM "collection://{COMP}" WHERE "Execução" LIKE {ex}) AS comp_a3, '
        f'(SELECT COUNT(*) FROM "collection://{COMP}" WHERE "Execução" LIKE {ex} AND "Revisar"=\'__YES__\') AS comp_revisar, '
        f'(SELECT COUNT(*) FROM "collection://{FILA}" WHERE "Execução" LIKE {ex}) AS fila_n, '
        f'(SELECT COALESCE(SUM("Ordem"),0) FROM "collection://{FILA}" WHERE "Execução" LIKE {ex}) AS fila_ordem_soma, '
        f'(SELECT COUNT(*) FROM "collection://{FILA}" WHERE "Execução" LIKE {ex} AND "Tipo"=\'orientacao\') AS fila_orientacao, '
        f'(SELECT COUNT(*) FROM "collection://{FILA}" WHERE "Execução" LIKE {ex} AND "Tipo"=\'componente\') AS fila_componente, '
        f'(SELECT COUNT(*) FROM "collection://{MAT}" WHERE "Execução" LIKE {ex}) AS ele_n'
    )
    return {"data_source_urls": [f"collection://{x}" for x in (ORI, COMP, FILA, MAT)], "query": q}


# Campos de texto conferidos letra a letra (checksum calculado no SQL do Notion e aqui, do mesmo jeito).
CAMPOS_TEXTO = {
    "orientacoes": (ORI, ["Código", "Presença (Claude)", "Status Claude", "Evidência (doc:pág)", "Trecho", "Justificativa", "Orientação (referência)"]),
    "componentes": (COMP, ["Componente", "Classificação (Claude)", "Status classificação", "Evidência (doc:pág)", "Justificativa"]),
    "fila": (FILA, ["Item", "Tipo", "Referência", "O que decidir", "Motivos", "Onde (evidência)"]),
}
TITULO_BASE = {"orientacoes": "Chave", "componentes": "Chave", "fila": "Referência"}


def assinatura(texto: str) -> tuple[int, int]:
    return len(texto), sum(ord(ch) * ((i % 97) + 1) for i, ch in enumerate(texto))


def como_notion_guarda(texto: str) -> str:
    """O Notion apaga espaços e tabulações logo antes de uma quebra de linha; a conferência faz o mesmo."""
    return re.sub(r"[ \t]+\n", "\n", texto)


def texto_linha(props: dict, campos: list[str]) -> str:
    return "¦".join(como_notion_guarda(str(props.get(c) or "")) for c in campos)


def sql_texto(exec_url: str, base: str, esperado: dict[str, tuple[int, int]]) -> dict:
    """SQL que já leva as assinaturas esperadas e devolve SÓ os problemas (vazio = tudo certo).

    problema: 'falta' (linha não está no Notion), 'sobra' (está no Notion e não no lote),
    'duplicada' (mesma chave mais de uma vez), 'texto' (algum campo de texto diferente).
    """
    ds, campos = CAMPOS_TEXTO[base]
    u = re.sub(r"^https?://[^/]+/(p/)?", "", exec_url.split("?")[0])  # só o id da página (sem endereço do site)
    junta = " || '¦' || ".join(f'COALESCE("{c}", \'\')' for c in campos)
    chave = TITULO_BASE[base]
    lit = " UNION ALL ".join(f"SELECT '{k.replace(chr(39), chr(39) * 2)}', {n}, {s}" for k, (n, s) in sorted(esperado.items()))
    q = ("WITH d(x) AS (SELECT 0 UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4 "
         "UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7 UNION ALL SELECT 8 UNION ALL SELECT 9), "
         "p(n) AS (SELECT a.x*1000+b.x*100+c.x*10+e.x FROM d a, d b, d c, d e), "
         f'r AS (SELECT url AS u, "{chave}" AS k, {junta} AS t FROM "collection://{ds}" WHERE "Execução" LIKE \'%{u}%\'), '
         "g AS (SELECT r.k, r.u, length(r.t) AS n, SUM(unicode(substr(r.t, p.n+1, 1)) * ((p.n % 97) + 1)) AS s "
         "FROM r JOIN p ON p.n < length(r.t) GROUP BY r.u), "
         f"esp(k, n, s) AS ({lit}) "
         "SELECT 'falta' AS problema, esp.k AS k, NULL AS u FROM esp WHERE esp.k NOT IN (SELECT k FROM g) "
         "UNION ALL SELECT 'sobra', g.k, g.u FROM g WHERE g.k NOT IN (SELECT k FROM esp) "
         "UNION ALL SELECT 'duplicada', g.k, g.u FROM g WHERE g.k IN (SELECT k FROM g GROUP BY k HAVING COUNT(*) > 1) "
         "UNION ALL SELECT 'texto', g.k, g.u FROM g JOIN esp ON esp.k = g.k WHERE g.n <> esp.n OR g.s <> esp.s "
         "ORDER BY 1, 2")
    return {"data_source_urls": [f"collection://{ds}"], "query": q}


def esperado_texto(pasta: Path, base: str) -> dict[str, tuple[int, int]]:
    _, campos = CAMPOS_TEXTO[base]
    out = {}
    for f in sorted((pasta / "notion").glob(f"lote_*_{base}.json")):
        for pg in json.loads(f.read_text(encoding="utf-8"))["pages"]:
            pr = pg["properties"]
            out[pr[TITULO_BASE[base]]] = assinatura(texto_linha(pr, campos))
    return out


def _linhas(arq: str) -> list[dict]:
    p = Path(arq)
    d = json.loads(p.read_text(encoding="utf-8") if p.exists() else arq)
    return d["results"] if isinstance(d, dict) and "results" in d else (d if isinstance(d, list) else [d])


def conferir(pasta: Path, devolvido: str, textos: dict[str, str]) -> dict:
    """Compara os totais e, por base, a assinatura do texto de cada linha (o resultado de cada SQL vai num arquivo)."""
    esperado = json.loads((pasta / "notion" / "indice.json").read_text(encoding="utf-8"))["conferencia"]
    linha = _linhas(devolvido)[0]
    dif = {k: {"esperado": v, "notion": linha.get(k)} for k, v in esperado.items() if float(linha.get(k) or 0) != float(v)}
    texto = {}
    for base, arq in textos.items():
        if not arq:
            texto[base] = {"ok": False, "motivo": "SQL de texto desta base não foi rodado"}
            continue
        problemas = [r for r in _linhas(arq) if r]
        texto[base] = {"ok": not problemas, "problemas": problemas}
    ok = not dif and all(v["ok"] for v in texto.values())
    return {"ok": ok, "diferencas_totais": dif, "texto": texto}


def marcar_conferidas(pasta: Path) -> str:
    """Com a conferência ok, marca as cinco bases como conferidas no estado da saída no Notion (notion_saida.json, criado
    por notion-iniciar), para `notion-entregar` e a `esteira` saberem que as bases estão gravadas. Só vale para o mesmo
    resultado: se o resultado mudou depois de notion-iniciar, nada é marcado."""
    est_arq = pasta / "execucao" / "notion_saida.json"
    if not est_arq.exists():
        return "sem notion_saida.json (rode notion-iniciar): nada marcado"
    est = json.loads(est_arq.read_text(encoding="utf-8"))
    r = ler_resultado(pasta)
    if est.get("resultado_sha256") != r["execucao"]["conteudo_sha256"]:
        return "o resultado mudou depois de notion-iniciar: nada marcado"
    ind = json.loads((pasta / "notion" / "indice.json").read_text(encoding="utf-8"))
    m = re.findall(r"[0-9a-fA-F]{32}", ind["exec_url"].replace("-", ""))
    if m:
        h = m[-1].lower()
        est["execucao_page_id"] = f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:]}"
    agora = datetime.now().astimezone().isoformat(timespec="seconds")
    linhas = {"execucao": 1, **ind["esperado"]}
    for b in ("execucao", "orientacoes", "componentes", "elementos", "fila"):
        est["bases"][b] = {"status": "confirmada", "linhas": linhas.get(b), "conferida_em": agora, "erro": None}
    est_arq.write_text(json.dumps(est, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return "bases marcadas como conferidas"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # -I ignora PYTHONIOENCODING; sem isto o Windows grava cp1252
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("execucao")
    a.add_argument("--pasta", required=True)
    a.add_argument("--solicitacao", required=True)
    a.add_argument("--obs-agente", default="")
    b = sub.add_parser("filhas")
    b.add_argument("--pasta", required=True)
    b.add_argument("--exec-url", required=True)
    b.add_argument("--lote", type=int, default=50)
    c = sub.add_parser("conferir")
    c.add_argument("--pasta", required=True)
    c.add_argument("--notion", required=True, help="resultado do SQL de indice.json[sql_conferencia] (arquivo ou JSON)")
    for b in CAMPOS_TEXTO:
        c.add_argument(f"--texto-{b}", default="", help=f"resultado do SQL de indice.json[sql_texto][{b}]")
    s = sub.add_parser("sql")
    s.add_argument("--pasta", required=True)
    s.add_argument("--qual", required=True, choices=["totais", *CAMPOS_TEXTO])
    args = ap.parse_args()
    if args.cmd == "sql":
        ind = json.loads((Path(args.pasta) / "notion" / "indice.json").read_text(encoding="utf-8"))
        print(json.dumps(ind["sql_conferencia"] if args.qual == "totais" else ind["sql_texto"][args.qual], ensure_ascii=False))
        return
    if args.cmd == "conferir":
        r = conferir(Path(args.pasta), args.notion, {b: getattr(args, f"texto_{b}") for b in CAMPOS_TEXTO})
        if r["ok"]:
            r["estado_notion"] = marcar_conferidas(Path(args.pasta))
        print(json.dumps(r, ensure_ascii=False))
        sys.exit(0 if r["ok"] else 1)
    pasta = Path(args.pasta)
    if args.cmd == "execucao":
        obs = Path(args.obs_agente).read_text(encoding="utf-8") if args.obs_agente and Path(args.obs_agente).exists() else args.obs_agente
        d = fase_execucao(pasta, args.solicitacao, obs)
        (pasta / "notion").mkdir(exist_ok=True)
        (pasta / "notion" / "execucao.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps({"ok": True, "arquivo": str(pasta / "notion" / "execucao.json"), "execucao": d["pages"][0]["properties"]["Execução"], "conferencia": d["conferencia"]}, ensure_ascii=False))
    else:
        d = fase_filhas(pasta, args.exec_url, args.lote)
        print(json.dumps({"ok": True, "esperado": d["esperado"], "lotes": len(d["lotes"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
