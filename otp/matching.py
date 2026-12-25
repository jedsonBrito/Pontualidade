"""Regras de casamento malha x FR24 e de status. Funções puras (sem rede/banco) para facilitar teste."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from .config import CIAS_ICAO, EQUIP_ICAO, PONTUAL_MIN

UTC = timezone.utc

# Quando buscar cada movimento, contado a partir do horário programado.
# tentativa 0 -> prog+40min, 1 -> prog+2h, 2 -> prog+5h (depois disso: busca por aeroporto e status final)
OFFSETS = [timedelta(minutes=40), timedelta(hours=2), timedelta(hours=5)]
MAX_TENTATIVAS = len(OFFSETS)
RECHECAGEM_EM_VOO = timedelta(minutes=30)
TOL_NUMERO = timedelta(hours=8)     # distância máxima entre o evento e o programado (casamento por número)
TOL_AEROPORTO = timedelta(hours=3)  # idem, casamento por aeroporto/cia (fallback)


def parse_ts(valor) -> datetime | None:
    if valor in (None, "", "None"):
        return None
    if isinstance(valor, datetime):
        dt = valor
    else:
        s = str(valor).strip().replace(" ", "T").replace("Z", "")
        dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def iso(dt: datetime | None) -> str | None:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ") if dt else None


def separar_numero(n_voo: str) -> tuple[str, str]:
    """'AD04800' -> ('AD', '4800'); 'G31960' -> ('G3', '1960')."""
    n = (n_voo or "").strip().upper()
    m = re.match(r"^([A-Z]{3})0*(\d+)[A-Z]?$", n)  # formato ICAO (ex.: AZU4800), vindo do SIROS
    if m:
        return m.group(1), m.group(2)
    m = re.match(r"^([A-Z0-9]{2})0*(\d+)[A-Z]?$", n)
    return (m.group(1), m.group(2)) if m else (n[:2], n[2:].lstrip("0"))


def cia_icao_de(prefixo: str) -> str | None:
    return prefixo if len(prefixo) == 3 else CIAS_ICAO.get(prefixo)


def tipo_icao_de(equip: str | None) -> str | None:
    e = (equip or "").upper()
    return EQUIP_ICAO.get(e) or (e if len(e) == 4 else None)


def normalizar_voo(n: str | None) -> str:
    if not n:
        return ""
    p, num = separar_numero(n)
    return p + num


def mesmo_voo(mov: dict, v: dict) -> bool:
    prefixo, num = separar_numero(mov["n_voo"])
    if v.get("flight") and normalizar_voo(v["flight"]) == prefixo + num:
        return True
    icao = cia_icao_de(prefixo)
    cs = (v.get("callsign") or "").upper()
    return bool(icao and cs and re.sub(r"^0+", "", cs[3:]) == num and cs[:3] == icao)


def lado_ok(mov: dict, v: dict, icao_aero: str) -> bool:
    if mov["arr_dep"] == "A":
        return (v.get("dest_icao_actual") or v.get("dest_icao")) == icao_aero
    return v.get("orig_icao") == icao_aero


def evento(mov: dict, v: dict) -> tuple[datetime | None, str]:
    """Horário do evento no aeroporto: pouso (A) ou decolagem (D)."""
    if mov["arr_dep"] == "A":
        pouso = parse_ts(v.get("datetime_landed"))
        if pouso:
            return pouso, "real"
        if v.get("flight_ended") and parse_ts(v.get("last_seen")):
            return parse_ts(v.get("last_seen")), "estimado"  # pouso não captado (cobertura)
        return None, "em_voo"
    decolagem = parse_ts(v.get("datetime_takeoff"))
    if decolagem:
        return decolagem, "real"
    return None, "aguardando"


def escolher(mov: dict, voos: list[dict], icao_aero: str, metodo: str = "numero",
             usados: set | None = None) -> tuple[dict, datetime | None, str] | None:
    """Escolhe o voo do FR24 que corresponde ao movimento programado."""
    usados = usados or set()
    prog = parse_ts(mov["prog_utc"])
    prefixo, _ = separar_numero(mov["n_voo"])
    cia_icao = cia_icao_de(prefixo)
    tipo_esperado = tipo_icao_de(mov.get("equipamento"))
    tol = TOL_NUMERO if metodo == "numero" else TOL_AEROPORTO

    melhor, melhor_dist = None, None
    for v in voos:
        if v.get("fr24_id") in usados:
            continue
        if metodo == "numero" and not mesmo_voo(mov, v):
            continue
        if metodo == "aeroporto":
            if not cia_icao or cia_icao not in (v.get("operating_as"), v.get("painted_as")):
                continue
        if not lado_ok(mov, v, icao_aero):
            continue
        ts, qual = evento(mov, v)
        ref = ts or parse_ts(v.get("datetime_takeoff")) or parse_ts(v.get("first_seen"))
        if ref is None:
            continue
        dist = abs(ref - prog)
        if dist > tol:
            continue
        if metodo == "aeroporto" and tipo_esperado and v.get("type") and v["type"] != tipo_esperado:
            dist += timedelta(minutes=30)  # penaliza tipo de aeronave diferente
        if melhor is None or dist < melhor_dist:
            melhor, melhor_dist = (v, ts, qual), dist
    return melhor


def resultado(mov: dict, v: dict, ts: datetime | None, qual: str, aero: dict, metodo: str,
              agora: datetime) -> dict:
    """Campos a gravar na tabela `malha` quando um voo foi encontrado."""
    base = {
        "fr24_id": v.get("fr24_id"),
        "registro": v.get("reg"),
        "callsign": v.get("callsign"),
        "match_metodo": metodo,
    }
    if ts is None:  # encontrado, mas ainda não pousou/decolou
        return {**base, "status": "buscando", "proxima_tentativa": iso(agora + RECHECAGEM_EM_VOO)}
    prog = parse_ts(mov["prog_utc"])
    if mov["arr_dep"] == "A":
        calco = ts + timedelta(minutes=int(aero["taxi_in_min"]))
    else:
        calco = ts - timedelta(minutes=int(aero["taxi_out_min"]))
    atraso = round((calco - prog).total_seconds() / 60)
    return {
        **base,
        "status": "realizado" if qual == "real" else "estimado",
        "evento_utc": iso(ts),
        "evento_qualidade": qual,
        "calco_est_utc": iso(calco),
        "atraso_min": atraso,
        "pontual": atraso <= PONTUAL_MIN,
        "proxima_tentativa": None,
    }


def esta_na_vez(mov: dict, agora: datetime) -> bool:
    """O movimento deve ser buscado nesta execução?"""
    t = int(mov.get("tentativas") or 0)
    if t >= MAX_TENTATIVAS:
        return False
    prog = parse_ts(mov["prog_utc"])
    if agora < prog + OFFSETS[t]:
        return False
    prox = parse_ts(mov.get("proxima_tentativa"))
    return prox is None or agora >= prox


def nao_encontrado(mov: dict, agora: datetime) -> dict:
    """Atualização após uma busca por número sem sucesso."""
    t = int(mov.get("tentativas") or 0) + 1
    return {"status": "buscando", "tentativas": t, "proxima_tentativa": None}


def status_final(mov: dict, voos_aeroporto: list[dict], icao_aero: str) -> dict:
    """Depois da última tentativa e da busca por aeroporto sem casamento.

    Se o FR24 viu outros voos naquele aeroporto/sentido na janela, a cobertura existe e o voo
    provavelmente não operou. Se não viu nada, é falta de dado (cobertura ADS-B).
    """
    houve_cobertura = any(lado_ok(mov, v, icao_aero) and (evento(mov, v)[0] is not None) for v in voos_aeroporto)
    return {
        "status": "provavel_cancelado" if houve_cobertura else "sem_dado",
        "tentativas": MAX_TENTATIVAS,
        "proxima_tentativa": None,
    }


def lotes_por_numero(movs: list[dict], max_voos: int = 15, max_span: timedelta = timedelta(hours=3)):
    """Agrupa movimentos em lotes de até 15 números de voo com horários próximos."""
    movs = sorted(movs, key=lambda m: parse_ts(m["prog_utc"]))
    lote, numeros, inicio = [], set(), None
    for m in movs:
        p = parse_ts(m["prog_utc"])
        novo_num = normalizar_voo(m["n_voo"]) not in numeros
        if lote and ((novo_num and len(numeros) >= max_voos) or p - inicio > max_span):
            yield lote
            lote, numeros, inicio = [], set(), None
        if not lote:
            inicio = p
        lote.append(m)
        numeros.add(normalizar_voo(m["n_voo"]))
    if lote:
        yield lote
