"""Carga da malha pela linha de comando.

Uso: python carregar_malha.py CKS_W26_20261221.csv [--aeroporto CKS] [--utc]
"""
import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path

from otp import db
from otp.malha import aeroporto_do_nome, ler_malha

p = argparse.ArgumentParser()
p.add_argument("arquivos", nargs="+")
p.add_argument("--aeroporto", help="IATA (se não der para tirar do nome do arquivo)")
p.add_argument("--utc", action="store_true", help="horários do arquivo estão em UTC (padrão: hora local)")
a = p.parse_args()

sb = db.conectar()
aeros = db.aeroportos(sb)
hoje = datetime.now(timezone(timedelta(hours=-3))).date()
for arq in a.arquivos:
    aero = (a.aeroporto or aeroporto_do_nome(Path(arq).name) or "").upper()
    if aero not in aeros:
        raise SystemExit(f"{arq}: aeroporto '{aero}' não está ativo na tabela aeroportos")
    df = ler_malha(arq, aero, "utc" if a.utc else "local", tz=aeros[aero]["tz"])
    r = db.carregar_malha(sb, df, Path(arq).name, hoje)
    print(f"{arq}: {r['inseridos']} movimentos ({r['removidos']} futuros substituídos)")
