"""Leitura do arquivo de malha (layout AAA_Wxx_YYYYMMDD.csv) -> movimentos com horário UTC."""
from __future__ import annotations

import re
from zoneinfo import ZoneInfo

import pandas as pd

from .config import AEROPORTOS

COLUNAS_OBRIGATORIAS = ["N_Voo", "Tipo_Voo", "data_op", "Hora", "Arr_Dep"]


def aeroporto_do_nome(nome_arquivo: str) -> str | None:
    """'CKS_W26_20261221.csv' (com ou sem prefixo) -> 'CKS'."""
    m = re.search(r"([A-Z]{3})_[WS]\d{2}", nome_arquivo.upper())
    return m.group(1) if m else None


def ler_malha(arquivo, aeroporto: str, horario: str = "local", tz: str | None = None) -> pd.DataFrame:
    """Lê o CSV da malha e devolve um DataFrame pronto para gravar na tabela `malha`.

    horario: 'local' (hora do aeroporto) ou 'utc'.
    """
    try:
        df = pd.read_csv(arquivo, dtype=str, sep=None, engine="python", encoding="utf-8-sig")
    except UnicodeDecodeError:
        if hasattr(arquivo, "seek"):
            arquivo.seek(0)
        df = pd.read_csv(arquivo, dtype=str, sep=None, engine="python", encoding="latin-1")
    df.columns = [c.strip().lstrip("\ufeff") for c in df.columns]
    faltando = [c for c in COLUNAS_OBRIGATORIAS if c not in df.columns]
    if faltando:
        raise ValueError(f"Colunas ausentes na malha: {', '.join(faltando)}")

    aeroporto = aeroporto.upper()
    tz = tz or AEROPORTOS.get(aeroporto, {}).get("tz")
    if horario == "local" and not tz:
        raise ValueError(f"Fuso desconhecido para {aeroporto}")

    df = df.dropna(subset=["N_Voo", "data_op", "Hora"]).copy()
    df["n_voo"] = df["N_Voo"].str.strip().str.upper()
    df["hora_prog"] = df["Hora"].str.strip().str.zfill(5)
    local = pd.to_datetime(df["data_op"].str.strip() + " " + df["hora_prog"], format="%Y-%m-%d %H:%M")
    if horario == "local":
        prog = local.dt.tz_localize(ZoneInfo(tz)).dt.tz_convert("UTC")
    else:
        prog = local.dt.tz_localize("UTC")

    def col(nome):
        return df[nome].str.strip() if nome in df.columns else None

    out = pd.DataFrame({
        "aeroporto": aeroporto,
        "data_op": df["data_op"].str.strip(),
        "n_voo": df["n_voo"],
        "cia_iata": df["n_voo"].str[:2],
        "cia_nome": col("Cia"),
        "tipo_voo": col("Tipo_Voo"),
        "arr_dep": df["Arr_Dep"].str.strip().str.upper().str[0],
        "hora_prog": df["hora_prog"],
        "prog_utc": prog.dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "orig_dest": col("Orig_Dest"),
        "escala": col("Escala"),
        "equipamento": col("Equipamento"),
        "assentos": pd.to_numeric(col("Assentos"), errors="coerce") if "Assentos" in df.columns else None,
    })
    out = out[out["arr_dep"].isin(["A", "D"])]
    out = out.drop_duplicates(subset=["aeroporto", "data_op", "n_voo", "arr_dep", "hora_prog"])
    return out.reset_index(drop=True)
