"""Falha na B3 ou na CVM: cada empresa fica com os últimos dados bons, em vez de dados vazios ou incompletos.

A B3 às vezes responde com sucesso e conteúdo vazio, então não basta olhar erros: a coleta nova também é
comparada com a anterior. A empresa é mantida inteira (proventos, preços anuais e indicadores da mesma coleta),
porque misturar proventos de um dia com desdobramentos de outro daria números errados.
"""
from __future__ import annotations

import pandas as pd

from .util import log

# campos que vêm direto das fontes: se o papel tinha e deixou de ter, a fonte falhou.
# Payout e P/L ficam de fora porque podem sumir por motivo real (ex.: ano com prejuízo).
ESSENCIAIS = ("qtd_mi", "lucro12m_mi", "vpa", "div_medio6", "dy_medio")
MIN_PROVENTOS = 0.8  # o histórico de proventos só cresce: menos de 80% do anterior é resposta incompleta


def completar_mapa(mapa: pd.DataFrame, anterior: pd.DataFrame | None) -> pd.DataFrame:
    """Empresa que não foi localizada na CVM nesta coleta fica com o registro (CNPJ e código) da coleta anterior."""
    if anterior is None or anterior.empty:
        return mapa
    mapa = mapa.astype(object)
    ant = anterior[anterior["cnpj"].notna()].drop_duplicates("emissor").set_index("emissor")
    for i in mapa.index[mapa["cnpj"].isna()]:
        em = mapa.at[i, "emissor"]
        if em in ant.index:
            for c in ("cnpj", "cd_cvm", "denom"):
                mapa.at[i, c] = ant.at[em, c]
            mapa.at[i, "candidatos"] = ""
            log.warning("CVM: %s com o cadastro da coleta anterior (%s)", em, ant.at[em, "cnpj"])
    return mapa


def _completos(ativos: dict, tks: list[str]) -> int:
    return sum((ativos.get(tk) or {}).get(c) is not None for tk in tks for c in ESSENCIAIS)


def aplicar(novo: dict, ant: dict, tickers: dict[str, list[str]], falhas: dict[str, list[str]],
            antigos: dict[str, list[str]] | None = None) -> dict[str, list[str]]:
    """Troca em `novo` as empresas com falha pelas da coleta anterior. Devolve {emissor: motivos} das mantidas.

    `novo` e `ant`: {"base": base.json, "proventos": proventos.json, "precos": precos_anuais.json};
    `tickers`: {emissor: papéis}; `antigos`: {emissor: códigos antigos}; `falhas`: erros já vistos na coleta."""
    base, b_ant = novo["base"], ant.get("base") or {}
    a_novo, a_ant = base["ativos"], b_ant.get("ativos") or {}
    mantidas = {}
    for em, tks in tickers.items():
        motivos = list(falhas.get(em, []))
        p_novo, p_ant = novo["proventos"].get(em) or [], (ant.get("proventos") or {}).get(em) or []
        if len(p_novo) < MIN_PROVENTOS * len(p_ant):
            motivos.append(f"proventos incompletos na B3 ({len(p_novo)} de {len(p_ant)})")
        perdidos = sorted({c for tk in tks for c in ESSENCIAIS
                           if (a_ant.get(tk) or {}).get(c) is not None and (a_novo.get(tk) or {}).get(c) is None})
        if perdidos:
            motivos.append("sem " + ", ".join(perdidos))
        if not motivos:
            continue
        # a coleta anterior também pode ter saído incompleta: aí só vale se tiver mais dados que a nova
        n_ant = _completos(a_ant, tks)
        if n_ant < len(tks) * len(ESSENCIAIS) and n_ant <= _completos(a_novo, tks):
            log.warning("%s: falha (%s) e sem dados anteriores melhores para manter", em, "; ".join(motivos))
            continue
        for tk in tks:
            if tk not in a_ant:
                continue
            v = dict(a_ant[tk])
            v["mantido_de"] = v.get("mantido_de") or b_ant.get("gerado_em")
            d = "/".join(reversed(str(v["mantido_de"])[:10].split("-")))
            v["avisos"] = [x for x in v.get("avisos", []) if not x.startswith("mantidos os dados de ")]
            v["avisos"].append(f"mantidos os dados de {d}: falha na coleta da B3 ou da CVM")
            a_novo[tk] = v
        if p_ant:
            novo["proventos"][em] = p_ant
        for tk in tks + (antigos or {}).get(em, []):
            if (ant.get("precos") or {}).get(tk):
                novo["precos"][tk] = ant["precos"][tk]
        mantidas[em] = motivos
        log.warning("%s: mantidos os dados anteriores (%s)", em, "; ".join(motivos))
    base["sites"] = {**(b_ant.get("sites") or {}), **(base.get("sites") or {})}
    if "petrobras" not in base and b_ant.get("petrobras"):
        base["petrobras"] = b_ant["petrobras"]
    return mantidas
