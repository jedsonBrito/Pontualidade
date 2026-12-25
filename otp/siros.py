"""Malha programada direto do SIROS/ANAC (sas.anac.gov.br/sas/siros_api).

GET /api/voos?dataReferencia=ddMMyyyy devolve todos os voos registrados no Brasil para a data,
com horários previstos em UTC. Aqui só ficam os voos que tocam os aeroportos monitorados.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import json

import requests

from .config import CIAS_ICAO

BASE_URL = "https://sas.anac.gov.br/sas/siros_api"
FONTE = "SIROS"
ICAO_PARA_IATA = {}
for _iata, _icao in CIAS_ICAO.items():
    ICAO_PARA_IATA.setdefault(_icao, _iata)  # TAM -> LA (primeiro da lista)


def baixar_voos(dia: date, base_url: str = BASE_URL, timeout: int = 120) -> list[dict]:
    r = requests.get(f"{base_url}/api/voos", params={"dataReferencia": dia.strftime("%d%m%Y")},
                     headers={"Accept": "application/json"}, timeout=timeout)
    r.raise_for_status()
    return extrair_registros(r.text)


def extrair_registros(conteudo) -> list[dict]:
    """Aceita lista, objeto com a lista dentro, ou JSON 'embrulhado' em texto (várias camadas)."""
    dados = conteudo
    for _ in range(4):
        if isinstance(dados, (str, bytes)):
            texto = dados.decode("utf-8-sig") if isinstance(dados, bytes) else dados.lstrip("\ufeff")
            dados = json.loads(texto)
        elif isinstance(dados, dict):
            listas = [v for v in dados.values() if isinstance(v, (list, str))]
            if not listas:
                return []
            dados = dados.get("data", listas[0])
        else:
            break
    if not isinstance(dados, list):
        raise ValueError(f"Formato inesperado do SIROS: {type(dados).__name__}")
    registros = []
    for item in dados:
        if isinstance(item, str):
            item = json.loads(item)
        if isinstance(item, dict):
            registros.append(item)
    return registros


def tipo_voo(ds: str | None) -> str | None:
    """Converte ds_tipo_servico em código curto. None = descartar (traslado/sobrevoo)."""
    d = (ds or "").upper()
    if "SOBREVOO" in d or "TRASLADO" in d:
        return None
    if "CARGA" in d:
        return "F"
    if "REGULAR" in d and "NÃO" not in d and "NAO" not in d:
        return "J"
    return "C"  # não regular / fretamento / outros


def _ts(valor: str) -> datetime | None:
    try:
        return datetime.strptime(valor.strip(), "%d/%m/%Y %H:%M").replace(tzinfo=timezone.utc)
    except (AttributeError, ValueError):
        return None


def para_movimentos(voos: list[dict], aeroportos: dict[str, dict]) -> list[dict]:
    """Registros do SIROS -> linhas da tabela `malha` (uma por aeroporto monitorado e sentido)."""
    por_icao = {a["icao"]: (iata, a) for iata, a in aeroportos.items()}
    linhas = []
    for v in voos:
        tipo = tipo_voo(v.get("ds_tipo_servico"))
        if tipo is None:
            continue
        cia = (v.get("sg_empresa_icao") or "").strip().upper()
        num = (v.get("nr_voo") or "").strip().lstrip("0")
        if not cia or not num:
            continue
        n_voo = f"{ICAO_PARA_IATA.get(cia, cia)}{num}"
        orig = (v.get("sg_icao_origem") or "").strip().upper()
        dest = (v.get("sg_icao_destino") or "").strip().upper()
        for icao, sentido, campo, outro in ((orig, "D", "dt_partida_prevista_utc", dest),
                                            (dest, "A", "dt_chegada_prevista_utc", orig)):
            if icao not in por_icao:
                continue
            iata, aero = por_icao[icao]
            prog = _ts(v.get(campo))
            if prog is None:
                continue
            local = prog.astimezone(ZoneInfo(aero["tz"]))
            assentos = v.get("qt_assentos_previstos")
            linhas.append({
                "aeroporto": iata,
                "data_op": local.date().isoformat(),
                "n_voo": n_voo,
                "cia_iata": ICAO_PARA_IATA.get(cia, cia),
                "cia_nome": cia,
                "tipo_voo": tipo,
                "arr_dep": sentido,
                "hora_prog": local.strftime("%H:%M"),
                "prog_utc": prog.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "orig_dest": outro,
                "escala": None,
                "equipamento": (v.get("sg_equipamento_icao") or "").strip() or None,
                "assentos": int(assentos) if str(assentos or "").strip().isdigit() else None,
            })
    # remove duplicados (codeshare / mesma etapa repetida)
    unicos = {(l["aeroporto"], l["data_op"], l["n_voo"], l["arr_dep"], l["hora_prog"]): l for l in linhas}
    return list(unicos.values())
