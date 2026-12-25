"""Acesso ao Supabase (usado pelo coletor e pelo painel)."""
from __future__ import annotations

import os
from datetime import date

import pandas as pd
from supabase import Client, create_client

CONFLITO_MALHA = "aeroporto,data_op,n_voo,arr_dep,hora_prog"


def conectar(url: str | None = None, chave: str | None = None) -> Client:
    url = url or os.environ["SUPABASE_URL"]
    chave = chave or os.environ["SUPABASE_SERVICE_KEY"]
    return create_client(url, chave)


def buscar_tudo(consulta, passo: int = 1000) -> list[dict]:
    """O Supabase devolve no máximo 1000 linhas por vez; pagina até o fim."""
    linhas, i = [], 0
    while True:
        lote = consulta.range(i, i + passo - 1).execute().data or []
        linhas.extend(lote)
        if len(lote) < passo:
            return linhas
        i += passo


def aeroportos(sb: Client) -> dict[str, dict]:
    dados = sb.table("aeroportos").select("*").eq("ativo", True).execute().data
    return {a["iata"]: a for a in dados}


def parametros(sb: Client) -> dict[str, str]:
    return {p["chave"]: p["valor"] for p in sb.table("parametros").select("*").execute().data}


FONTE_SIROS = "SIROS"


def carregar_malha(sb: Client, df, arquivo: str, hoje: date) -> dict:
    """Grava a malha sem apagar resultados já obtidos.

    - Remove movimentos FUTUROS ainda 'programado' do mesmo aeroporto no intervalo dos dados e da
      mesma origem (SIROS substitui SIROS; arquivo de malha substitui arquivo de malha).
    - Insere os movimentos novos; os que já existem (inclusive já casados) ficam intactos.
    """
    if not isinstance(df, pd.DataFrame):
        df = pd.DataFrame(df)
    if df.empty:
        return {"inseridos": 0, "removidos": 0}
    removidos = 0
    for aero, g in df.groupby("aeroporto"):
        ini = max(g["data_op"].min(), hoje.isoformat())
        fim = g["data_op"].max()
        if ini <= fim:
            q = (sb.table("malha").delete()
                 .eq("aeroporto", aero).eq("status", "programado")
                 .gte("data_op", ini).lte("data_op", fim))
            q = q.eq("arquivo", FONTE_SIROS) if arquivo == FONTE_SIROS else q.neq("arquivo", FONTE_SIROS)
            r = q.execute()
            removidos += len(r.data or [])
    d = df.assign(arquivo=arquivo)
    registros = d.astype(object).where(d.notna(), None).to_dict("records")
    for r in registros:
        if r.get("assentos") is not None and not pd.isna(r["assentos"]):
            r["assentos"] = int(r["assentos"])
        else:
            r["assentos"] = None
    for i in range(0, len(registros), 500):
        (sb.table("malha")
         .upsert(registros[i:i + 500], on_conflict=CONFLITO_MALHA, ignore_duplicates=True)
         .execute())
    return {"inseridos": len(registros), "removidos": removidos}


def definir_parametro(sb: Client, chave: str, valor: str):
    sb.table("parametros").upsert({"chave": chave, "valor": valor}, on_conflict="chave").execute()
