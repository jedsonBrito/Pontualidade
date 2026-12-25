import copy
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import coletor
from otp import db
from otp.config import AEROPORTOS
from otp.malha import aeroporto_do_nome, ler_malha
from otp.matching import escolher, lotes_por_numero, parse_ts
from tests.fakes import FakeFR24, FakeSupabase

UTC = timezone.utc
MALHA = Path(__file__).parent.parent / "exemplos" / "CKS_W26_20261221.csv"


# ------------------------------------------------------------------ malha
def test_le_malha_cks():
    df = ler_malha(MALHA, "CKS", "local")
    assert len(df) == 1020
    assert (df["tipo_voo"] == "C").sum() == 142
    l = df[(df["data_op"] == "2026-12-21") & (df["n_voo"] == "AD9576")].iloc[0]
    assert l["prog_utc"] == "2026-12-21T13:50:00Z"  # 10:50 em Belém (UTC-3)
    assert aeroporto_do_nome("756a5c07-CKS_W26_20261221.csv") == "CKS"


def test_mesmo_numero_chegada_e_partida_nao_colidem():
    df = ler_malha(MALHA, "CKS", "local")
    d = df[(df["data_op"] == "2026-10-30") & (df["n_voo"] == "AD9576")]
    assert set(d["arr_dep"]) == {"A", "D"}


def test_lotes_ate_15_numeros():
    movs = [{"n_voo": f"AD{1000+i}", "prog_utc": "2026-12-21T12:00:00Z"} for i in range(20)]
    lotes = list(lotes_por_numero(movs))
    assert [len(l) for l in lotes] == [15, 5]


# ------------------------------------------------------------------ cenário simulado (21/12, Carajás)
def voo(fid, flight, cs, orig, dest, takeoff=None, landed=None, ended=None, last=None, op="AZU", tipo="A20N", reg="PR-XXX"):
    t = parse_ts(takeoff) if takeoff else parse_ts(landed) - timedelta(hours=2)
    return {"fr24_id": fid, "flight": flight, "callsign": cs, "operating_as": op, "painted_as": op, "type": tipo,
            "reg": reg, "orig_icao": orig, "dest_icao": dest, "dest_icao_actual": dest,
            "first_seen": (t - timedelta(minutes=20)).strftime("%Y-%m-%dT%H:%M:%S"),
            "datetime_takeoff": takeoff, "datetime_landed": landed,
            "last_seen": last or landed, "flight_ended": ended if ended is not None else bool(landed)}


VOOS = [
    voo("a1", "AD4800", "AZU4800", "SBCF", "SBCJ", landed="2026-12-21T15:40:00"),
    voo("a2", "AD4801", "AZU4801", "SBCJ", "SBBE", takeoff="2026-12-21T16:40:00", landed="2026-12-21T17:45:00"),
    voo("g1", "G31960", "GLO1960", "SBCF", "SBCJ", landed="2026-12-21T17:01:00", op="GLO", tipo="B738"),
    voo("g2", "G31961", "GLO1961", "SBCJ", "SBCF", takeoff="2026-12-21T17:58:00", landed="2026-12-21T19:50:00", op="GLO", tipo="B738"),
    # charter com callsign alfanumérico e sem número de voo no FR24
    voo("c1", None, "AZU45T", "SBCF", "SBCJ", landed="2026-12-21T14:02:00"),
    # pouso não captado (cobertura): termina sem 'landed'
    voo("a3", "AD2810", "AZU2810", "SBBE", "SBCJ", takeoff="2026-12-21T18:20:00", ended=True, last="2026-12-21T19:25:00"),
    voo("a4", "AD2811", "AZU2811", "SBCJ", "SBCF", takeoff="2026-12-21T20:15:00", landed="2026-12-21T22:10:00"),
]


class FR24NoTempo(FakeFR24):
    """Mostra cada voo como ele estaria no instante `agora`."""
    agora = None

    def resumo_voos(self, *a, **k):
        res = super().resumo_voos(*a, **k)
        out = []
        for v in res:
            if parse_ts(v["first_seen"]) > self.agora:
                continue
            if v["datetime_takeoff"] and parse_ts(v["datetime_takeoff"]) > self.agora:
                v["datetime_takeoff"] = None
            if v["last_seen"] and parse_ts(v["last_seen"]) > self.agora:
                v["datetime_landed"], v["flight_ended"], v["last_seen"] = None, False, None
            out.append(v)
        return out


@pytest.fixture
def ambiente(monkeypatch):
    sb = FakeSupabase()
    for iata, a in AEROPORTOS.items():
        sb.table("aeroportos").insert({"iata": iata, "ativo": True, **a}).execute()
    for k, v in {"orcamento_mensal": "30000", "creditos_por_item": "8",
                 "janela_retroativa_h": "36", "limite_economico": "0.8", "siros_ativo": "0"}.items():
        sb.table("parametros").insert({"chave": k, "valor": v}).execute()
    df = ler_malha(MALHA, "CKS", "local")
    db.carregar_malha(sb, df[df["data_op"] == "2026-12-21"], "CKS_W26.csv", datetime(2026, 12, 21).date())
    fr = FR24NoTempo(VOOS)
    monkeypatch.setattr(coletor.db, "conectar", lambda *a, **k: sb)
    monkeypatch.setattr(coletor, "FR24", lambda *a, **k: fr)
    monkeypatch.setenv("FR24_API_TOKEN", "teste")
    return sb, fr


def rodar_dia(sb, fr, ini="2026-12-21T12:00:00", fim="2026-12-22T03:00:00"):
    t = parse_ts(ini)
    while t <= parse_ts(fim):
        fr.agora = t
        fr.chamadas = fr.itens = 0
        coletor.executar(t)
        t += timedelta(minutes=20)


def estado(sb):
    return {(m["n_voo"], m["arr_dep"]): m for m in sb.tabelas["malha"]}


def test_cenario_completo(ambiente):
    sb, fr = ambiente
    rodar_dia(sb, fr)
    e = estado(sb)

    # regulares casados pelo número
    assert e[("AD4800", "A")]["status"] == "realizado" and e[("AD4800", "A")]["atraso_min"] == 9
    assert e[("AD4801", "D")]["atraso_min"] == 17 and e[("AD4801", "D")]["pontual"] is False
    assert e[("G31960", "A")]["atraso_min"] == 0
    assert e[("G31961", "D")]["atraso_min"] == 5
    assert e[("AD2811", "D")]["atraso_min"] == -3

    # pouso não captado -> estimado pelo último sinal
    assert e[("AD2810", "A")]["status"] == "estimado" and e[("AD2810", "A")]["atraso_min"] == -1

    # charter com callsign diferente -> casado pela busca por aeroporto/cia
    ch = e[("AD9576", "A")]
    assert ch["status"] == "realizado" and ch["match_metodo"] == "aeroporto" and ch["atraso_min"] == 16

    # não operaram, mas o FR24 viu outros voos no aeroporto -> provável cancelamento
    assert e[("AD9577", "D")]["status"] == "provavel_cancelado"
    assert e[("2F5108", "A")]["status"] == "provavel_cancelado"

    # nada fica pendente no fim do dia
    assert not [m for m in sb.tabelas["malha"] if m["status"] in ("programado", "buscando")]

    # consumo: nenhum voo devolvido mais de ~3 vezes
    logs = sb.tabelas["coleta_log"]
    itens = sum(l["itens"] for l in logs)
    assert itens <= 3 * len(sb.tabelas["malha"]) + 10
    print(f"\nchamadas={sum(l['chamadas'] for l in logs)} itens={itens} creditos~{sum(l['creditos_estimados'] for l in logs)}")


def test_sem_cobertura_vira_sem_dado(ambiente):
    sb, fr = ambiente
    fr.voos = []  # FR24 não viu nada em Carajás
    rodar_dia(sb, fr)
    assert {m["status"] for m in sb.tabelas["malha"]} == {"sem_dado"}


def test_orcamento_pausa_o_coletor(ambiente):
    sb, fr = ambiente
    sb.table("parametros").update({"valor": "60"}).eq("chave", "orcamento_mensal").execute()
    rodar_dia(sb, fr)
    gasto = sum(l["creditos_estimados"] for l in sb.tabelas["coleta_log"])
    cota_dia = 60 / 11  # dias restantes em dezembro a partir do dia 21
    assert gasto <= 60
    assert any(l["modo"] == "pausado" for l in sb.tabelas["coleta_log"])


def test_recarga_de_malha_preserva_medidos(ambiente):
    sb, fr = ambiente
    rodar_dia(sb, fr)
    antes = estado(sb)[("AD4800", "A")]
    df = ler_malha(MALHA, "CKS", "local")
    db.carregar_malha(sb, df[df["data_op"] == "2026-12-21"], "CKS_W26_v2.csv", datetime(2026, 12, 21).date())
    depois = estado(sb)[("AD4800", "A")]
    assert depois["status"] == "realizado" and depois["atraso_min"] == antes["atraso_min"]
    assert len(sb.tabelas["malha"]) == 10


# ------------------------------------------------------------------ SIROS
from otp import siros
from otp.matching import mesmo_voo

SIROS_AMOSTRA = [
    {"dt_referencia": "23/12/2026", "sg_empresa_icao": "AZU", "nr_etapa": "1", "nr_voo": "4800",
     "sg_equipamento_icao": "A20N", "qt_assentos_previstos": "174", "sg_icao_origem": "SBCF",
     "dt_partida_prevista_utc": "23/12/2026 13:35", "sg_icao_destino": "SBCJ",
     "dt_chegada_prevista_utc": "23/12/2026 15:35", "ds_tipo_servico": "REGULAR DE PASSAGEIROS NACIONAL",
     "tx_codeshare": ""},
    {"dt_referencia": "23/12/2026", "sg_empresa_icao": "GLO", "nr_etapa": "1", "nr_voo": "1234",
     "sg_equipamento_icao": "B738", "qt_assentos_previstos": "186", "sg_icao_origem": "SBCG",
     "dt_partida_prevista_utc": "23/12/2026 10:00", "sg_icao_destino": "SBUL",
     "dt_chegada_prevista_utc": "23/12/2026 11:30", "ds_tipo_servico": "REGULAR DE PASSAGEIROS NACIONAL",
     "tx_codeshare": ""},
    {"dt_referencia": "23/12/2026", "sg_empresa_icao": "XYZ", "nr_etapa": "1", "nr_voo": "0077",
     "sg_equipamento_icao": "E195", "qt_assentos_previstos": "", "sg_icao_origem": "SBSN",
     "dt_partida_prevista_utc": "23/12/2026 20:00", "sg_icao_destino": "SBEG",
     "dt_chegada_prevista_utc": "23/12/2026 21:30", "ds_tipo_servico": "NÃO REGULAR - FRETAMENTO",
     "tx_codeshare": ""},
    {"dt_referencia": "23/12/2026", "sg_empresa_icao": "AZU", "nr_etapa": "1", "nr_voo": "9999",
     "sg_equipamento_icao": "A20N", "qt_assentos_previstos": "0", "sg_icao_origem": "SBCJ",
     "dt_partida_prevista_utc": "23/12/2026 18:00", "sg_icao_destino": "SBKP",
     "dt_chegada_prevista_utc": "23/12/2026 20:00", "ds_tipo_servico": "SOBREVOOS OU TRASLADOS OPERACIONAIS NACIONAL",
     "tx_codeshare": ""},
]


def test_siros_para_movimentos():
    movs = siros.para_movimentos(SIROS_AMOSTRA, AEROPORTOS)
    k = {(m["aeroporto"], m["n_voo"], m["arr_dep"]): m for m in movs}
    a = k[("CKS", "AD4800", "A")]
    assert (a["data_op"], a["hora_prog"], a["prog_utc"], a["tipo_voo"]) == ("2026-12-23", "12:35", "2026-12-23T15:35:00Z", "J")
    # voo entre dois aeroportos monitorados gera partida em CGR e chegada em UDI
    assert ("CGR", "G31234", "D") in k and ("UDI", "G31234", "A") in k
    assert k[("CGR", "G31234", "D")]["hora_prog"] == "06:00"  # Campo Grande = UTC-4
    # cia sem código IATA conhecido fica no formato ICAO; fretamento vira C
    assert k[("STM", "XYZ77", "D")]["tipo_voo"] == "C"
    # traslado é descartado
    assert not any(m["n_voo"] == "AD9999" for m in movs)
    assert len(movs) == 4


def test_numero_icao_casa_pelo_callsign():
    mov = {"n_voo": "XYZ77", "arr_dep": "D", "prog_utc": "2026-12-23T20:00:00Z"}
    assert mesmo_voo(mov, {"flight": None, "callsign": "XYZ077"})
    assert not mesmo_voo(mov, {"flight": None, "callsign": "XYZ78"})


def test_sincronizacao_siros_e_arquivo_convivem(ambiente):
    sb, fr = ambiente
    params = db.parametros(sb)
    params["siros_ativo"] = "1"
    aeros = db.aeroportos(sb)
    agora = parse_ts("2026-12-23T11:00:00")
    msg = coletor.sincronizar_siros(sb, params, aeros, agora, baixar=lambda d: SIROS_AMOSTRA if d.day == 23 else [])
    assert "SIROS: 4" in msg
    siros_rows = [m for m in sb.tabelas["malha"] if m["arquivo"] == "SIROS"]
    assert len(siros_rows) == 4
    # segunda chamada dentro de 6 h não baixa de novo
    params = db.parametros(sb); params["siros_ativo"] = "1"
    assert coletor.sincronizar_siros(sb, params, aeros, agora + timedelta(hours=1), baixar=lambda d: 1 / 0) == ""
    # carregar o arquivo de Carajás (charters) não apaga o que veio do SIROS, e o AD4800 não duplica
    df = ler_malha(MALHA, "CKS", "local")
    db.carregar_malha(sb, df[df["data_op"] == "2026-12-23"], "CKS_W26.csv", datetime(2026, 12, 23).date())
    assert len([m for m in sb.tabelas["malha"] if m["arquivo"] == "SIROS"]) == 4
    ad4800 = [m for m in sb.tabelas["malha"] if m["n_voo"] == "AD4800" and m["data_op"] == "2026-12-23"]
    assert len(ad4800) == 1
