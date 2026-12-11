"""Monta site/dados.json, o arquivo que o site público do projeto lê.

Uso:
  python ferramentas/montar_site.py [DADOS_DIR] [SAIDA_JSON]

Usa só o que a coleta grava em dados/ e a configuração em config/: cotações, médias de 6 anos,
proventos e lucros por ano e os documentos recentes da CVM. O consenso de lucro (privado) não entra;
o site calcula o preço teto pelo método de Bazin com o dividendo médio dos 6 últimos anos.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def ler_csv(caminho: Path) -> list[dict]:
    with caminho.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def montar(dados: Path) -> dict:
    base = json.loads((dados / "base.json").read_text(encoding="utf-8"))
    cot = json.loads((dados / "cotacoes.json").read_text(encoding="utf-8"))
    nots = json.loads((dados / "noticias.json").read_text(encoding="utf-8"))
    empresas = {e["emissor"]: e["nome"] for e in ler_csv(RAIZ / "config" / "empresas.csv")}
    ativos = []
    for linha in ler_csv(RAIZ / "config" / "ativos.csv"):
        tk = linha["ticker"]
        a = base["ativos"].get(tk)
        if not a:
            continue
        c = cot["cotacoes"].get(tk) or {}
        d = a.get("detalhe") or {}
        ativos.append({
            "tk": tk, "emissor": linha["emissor"], "nome": empresas.get(linha["emissor"], linha["emissor"]),
            "grupo": linha["grupo"], "classe": linha["classe"],
            "preco": c.get("preco"), "var": c.get("var"),
            "div6": a.get("div_medio6"), "dy6": a.get("dy_medio"), "payout": a.get("payout"),
            "payout12": a.get("payout_12m"), "jcp": a.get("pct_jcp"), "pl": a.get("pl_medio"),
            "vpa": a.get("vpa"), "lucro12": a.get("lucro12m_mi"), "lucro12_ate": a.get("lucro12m_ate"),
            "qtd": a.get("qtd_mi"), "janela": a.get("janela"), "avisos": a.get("avisos") or [],
            "prov": d.get("proventos_por_ano") or {}, "lucro": d.get("lucro_anual_mi") or {},
            "pm": d.get("preco_medio_ano") or {},
        })
    docs = {em: [{k: n.get(k) for k in ("data", "categoria", "assunto", "link")} for n in lst[:6]]
            for em, lst in (nots.get("por_emissor") or {}).items()}
    return {
        "gerado_em": base.get("gerado_em"), "cotacoes_ref": cot.get("ref"), "janela_anos": base.get("janela_anos"),
        "macro": {k: (cot.get("macro") or {}).get(k) for k in ("selic", "ipca12m")}, "ptax": cot.get("ptax"),
        "docs_ate": nots.get("ultimo_documento"), "ativos": ativos, "docs": docs,
    }


if __name__ == "__main__":
    dados = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ / "dados"
    saida = Path(sys.argv[2]) if len(sys.argv) > 2 else RAIZ / "site" / "dados.json"
    doc = montar(dados)
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{saida}: {len(doc['ativos'])} papéis, {saida.stat().st_size // 1024} KB")
