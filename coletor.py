"""Coletor: casa a malha programada com os voos do Flightradar24 e grava o resultado no Supabase.

Roda a cada 20 min (GitHub Actions). Cada movimento é buscado no máximo 3 vezes
(prog+40min, prog+2h, prog+5h) e, se não aparecer, uma vez por aeroporto/cia.
Variáveis de ambiente: SUPABASE_URL, SUPABASE_SERVICE_KEY, FR24_API_TOKEN.
"""
from __future__ import annotations

import calendar
import logging
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from otp import db, siros
from otp.fr24 import FR24, SemCreditos
from otp.matching import (MAX_TENTATIVAS, esta_na_vez, escolher, iso, lotes_por_numero, normalizar_voo,
                          nao_encontrado, parse_ts, resultado, status_final)

UTC = timezone.utc
log = logging.getLogger("coletor")


class Orcamento:
    """Distribui os créditos do mês igualmente pelos dias restantes."""

    def __init__(self, sb, params, agora):
        self.mensal = int(params.get("orcamento_mensal", 30000))
        self.por_item = float(params.get("creditos_por_item", 8))
        self.limite_eco = float(params.get("limite_economico", 0.8))
        inicio_mes = agora.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        inicio_dia = agora.replace(hour=0, minute=0, second=0, microsecond=0)
        logs = db.buscar_tudo(sb.table("coleta_log").select("executado_em,creditos_estimados")
                              .gte("executado_em", iso(inicio_mes)))
        self.gasto_mes = sum(l["creditos_estimados"] or 0 for l in logs)
        self.gasto_hoje = sum(l["creditos_estimados"] or 0 for l in logs
                              if parse_ts(l["executado_em"]) >= inicio_dia)
        dias_mes = calendar.monthrange(agora.year, agora.month)[1]
        dias_rest = dias_mes - agora.day + 1
        self.cota_hoje = max(0.0, (self.mensal - (self.gasto_mes - self.gasto_hoje)) / dias_rest)
        self.gasto_execucao = 0.0

    def custo(self, itens: int) -> float:
        return max(1.0, itens * self.por_item)  # resposta vazia custa 1 crédito

    def registrar(self, itens: int):
        self.gasto_execucao += self.custo(itens)

    @property
    def usado_hoje(self) -> float:
        return self.gasto_hoje + self.gasto_execucao

    def modo(self) -> str:
        if self.gasto_mes + self.gasto_execucao >= self.mensal or self.usado_hoje >= self.cota_hoje:
            return "pausado"
        if self.usado_hoje >= self.limite_eco * self.cota_hoje:
            return "economico"
        return "normal"


def atualizar(sb, mov_id: int, campos: dict, agora: datetime):
    campos = {**campos, "atualizado_em": iso(agora)}
    sb.table("malha").update(campos).eq("id", mov_id).execute()


def salvar_bruto(sb, voos: list[dict], agora: datetime):
    linhas = [{"fr24_id": v["fr24_id"], "payload": v, "recebido_em": iso(agora)} for v in voos if v.get("fr24_id")]
    if linhas:
        sb.table("fr24_bruto").upsert(linhas, on_conflict="fr24_id").execute()


def sincronizar_siros(sb, params, aeros, agora: datetime, baixar=siros.baixar_voos) -> str:
    """Atualiza a malha a partir do SIROS/ANAC (ontem, hoje e amanhã), no máximo a cada 6 h."""
    if params.get("siros_ativo", "1") != "1":
        return ""
    ultima = parse_ts(params.get("siros_ultima_sync") or None)
    if ultima and agora - ultima < timedelta(hours=6):
        return ""
    hoje_brt = (agora - timedelta(hours=3)).date()
    movs = []
    for d in (hoje_brt - timedelta(days=1), hoje_brt, hoje_brt + timedelta(days=1)):
        movs.extend(siros.para_movimentos(baixar(d), aeros))
    r = db.carregar_malha(sb, movs, siros.FONTE, hoje_brt)
    db.definir_parametro(sb, "siros_ultima_sync", iso(agora))
    return f"SIROS: {r['inseridos']} movimentos ({r['removidos']} substituídos)"


def executar(agora: datetime | None = None) -> dict:
    agora = agora or datetime.now(UTC)
    sb = db.conectar()
    fr = FR24(os.environ["FR24_API_TOKEN"], base_url=os.environ.get("FR24_BASE_URL", "https://fr24api.flightradar24.com/api"))
    params = db.parametros(sb)
    aeros = db.aeroportos(sb)
    orc = Orcamento(sb, params, agora)
    janela_h = int(params.get("janela_retroativa_h", 36))
    resumo = {"processados": 0, "mensagem": ""}

    try:
        msg = sincronizar_siros(sb, params, aeros, agora)
    except Exception as e:  # SIROS fora do ar não pode parar a coleta
        msg = f"SIROS indisponível: {str(e)[:150]}"
    if msg:
        log.info(msg)
        resumo["mensagem"] = msg

    # Regra de armazenamento do FR24: resposta bruta some após 30 dias.
    sb.table("fr24_bruto").delete().lt("recebido_em", iso(agora - timedelta(days=30))).execute()

    fila = db.buscar_tudo(
        sb.table("malha").select("*")
        .in_("status", ["programado", "buscando"])
        .in_("aeroporto", list(aeros))
        .gte("prog_utc", iso(agora - timedelta(hours=janela_h)))
        .lte("prog_utc", iso(agora))
    )
    # Movimentos que começaram a ser buscados e passaram da janela sem resultado viram 'sem_dado'.
    # (Os que nunca foram buscados — ex.: malha carregada com datas passadas — ficam 'programado'
    # e aparecem no painel como "fora da coleta", sem distorcer a cobertura.)
    vencidos = (sb.table("malha").select("id")
                .eq("status", "buscando")
                .lt("prog_utc", iso(agora - timedelta(hours=janela_h))).execute().data or [])
    for m in vencidos:
        atualizar(sb, m["id"], {"status": "sem_dado"}, agora)

    devidos = [m for m in fila if esta_na_vez(m, agora)]
    log.info("Fila: %d | na vez: %d | modo inicial: %s | cota hoje: %.0f (usado %.0f)",
             len(fila), len(devidos), orc.modo(), orc.cota_hoje, orc.usado_hoje)

    try:
        # 1) Voos já identificados (em voo na última checagem): busca direta pelo ID do FR24.
        por_id = [m for m in devidos if m.get("fr24_id")]
        for i in range(0, len(por_id), 15):
            if orc.modo() == "pausado":
                break
            lote = por_id[i:i + 15]
            voos = fr.resumo_voos(flight_ids=[m["fr24_id"] for m in lote], limite=30)
            orc.registrar(len(voos))
            salvar_bruto(sb, voos, agora)
            mapa = {v.get("fr24_id"): v for v in voos}
            for m in lote:
                v = mapa.get(m["fr24_id"])
                aero = aeros[m["aeroporto"]]
                if v:
                    esc = escolher(m, [v], aero["icao"], metodo="numero") or escolher(m, [v], aero["icao"], metodo="aeroporto")
                    if esc:
                        atualizar(sb, m["id"], resultado(m, *esc, aero, "id", agora), agora)
                        resumo["processados"] += 1
                        continue
                atualizar(sb, m["id"], {"fr24_id": None, **nao_encontrado(m, agora)}, agora)
                resumo["processados"] += 1

        # 2) Busca pelo número do voo, em lotes de até 15 números.
        por_numero = [m for m in devidos if not m.get("fr24_id")]
        falhas_finais = []
        for lote in lotes_por_numero(por_numero):
            modo = orc.modo()
            if modo == "pausado":
                break
            if modo == "economico":
                # pula a tentativa intermediária (prog+2h) para economizar
                pular = [m for m in lote if int(m.get("tentativas") or 0) == 1]
                for m in pular:
                    atualizar(sb, m["id"], {"tentativas": 2}, agora)
                lote = [m for m in lote if m not in pular]
                if not lote:
                    continue
            progs = [parse_ts(m["prog_utc"]) for m in lote]
            inicio = min(progs) - timedelta(hours=6)
            fim = min(max(progs) + timedelta(hours=5), agora)
            numeros = sorted({m["n_voo"] for m in lote})
            voos = fr.resumo_voos(inicio, fim, flights=numeros, limite=60)
            orc.registrar(len(voos))
            salvar_bruto(sb, voos, agora)
            usados: set = set()
            for m in lote:
                aero = aeros[m["aeroporto"]]
                esc = escolher(m, voos, aero["icao"], metodo="numero", usados=usados)
                if esc:
                    usados.add(esc[0].get("fr24_id"))
                    atualizar(sb, m["id"], resultado(m, *esc, aero, "numero", agora), agora)
                else:
                    upd = nao_encontrado(m, agora)
                    if upd["tentativas"] >= MAX_TENTATIVAS:
                        falhas_finais.append(m)
                    else:
                        atualizar(sb, m["id"], upd, agora)
                resumo["processados"] += 1

        # 3) Última chance: busca por aeroporto + companhia (pega charters com callsign diferente).
        grupos = defaultdict(list)
        for m in falhas_finais:
            grupos[(m["aeroporto"], m["arr_dep"])].append(m)
        for (aero_iata, sentido), movs in grupos.items():
            aero = aeros[aero_iata]
            if orc.modo() != "normal":
                for m in movs:  # sem crédito para a busca extra: fica como sem dado
                    atualizar(sb, m["id"], {"status": "sem_dado", "tentativas": MAX_TENTATIVAS}, agora)
                continue
            progs = [parse_ts(m["prog_utc"]) for m in movs]
            inicio = min(progs) - timedelta(hours=6)
            fim = min(max(progs) + timedelta(hours=5), agora)
            direcao = "inbound" if sentido == "A" else "outbound"
            voos = fr.resumo_voos(inicio, fim, airports=f"{direcao}:{aero['icao']}", limite=100)
            orc.registrar(len(voos))
            salvar_bruto(sb, voos, agora)
            # Não reaproveitar voos que já pertencem a outro movimento da malha
            # (já casados, ou cujo número é de outro voo programado no aeroporto).
            outros = db.buscar_tudo(
                sb.table("malha").select("id,n_voo,fr24_id").eq("aeroporto", aero_iata)
                .gte("prog_utc", iso(inicio - timedelta(hours=6))).lte("prog_utc", iso(fim + timedelta(hours=6))))
            ids_falha = {m["id"] for m in movs}
            usados = {o["fr24_id"] for o in outros if o.get("fr24_id")}
            numeros_outros = {normalizar_voo(o["n_voo"]) for o in outros if o["id"] not in ids_falha}
            usados |= {v.get("fr24_id") for v in voos if v.get("flight") and normalizar_voo(v["flight"]) in numeros_outros}
            for m in movs:
                esc = escolher(m, voos, aero["icao"], metodo="aeroporto", usados=usados)
                if esc:
                    usados.add(esc[0].get("fr24_id"))
                    atualizar(sb, m["id"], resultado(m, *esc, aero, "aeroporto", agora), agora)
                else:
                    atualizar(sb, m["id"], status_final(m, voos, aero["icao"]), agora)
    except SemCreditos as e:
        resumo["mensagem"] = (resumo["mensagem"] + " | " if resumo["mensagem"] else "") + f"Créditos esgotados: {e}"
        log.error(resumo["mensagem"])

    creditos_api = fr.creditos_30d()
    modo_final = orc.modo()
    sb.table("coleta_log").insert({
        "executado_em": iso(agora),
        "modo": modo_final,
        "chamadas": fr.chamadas,
        "itens": fr.itens,
        "creditos_estimados": int(round(orc.gasto_execucao)),
        "creditos_api_30d": creditos_api,
        "movimentos_processados": resumo["processados"],
        "mensagem": resumo["mensagem"] or None,
    }).execute()
    log.info("Fim: %d chamadas, %d voos devolvidos, ~%.0f créditos, modo %s",
             fr.chamadas, fr.itens, orc.gasto_execucao, modo_final)
    return resumo


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)
    executar()
