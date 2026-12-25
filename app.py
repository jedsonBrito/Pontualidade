"""Painel de pontualidade (OTP15) — aeroportos BOAB. Rode com: streamlit run app.py"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import altair as alt
import pandas as pd
import streamlit as st

from otp import db
from otp.malha import aeroporto_do_nome, ler_malha

st.set_page_config(page_title="OTP BOAB", page_icon="✈️", layout="wide")

STATUS_ROTULO = {
    "programado": "Programado",
    "buscando": "Buscando",
    "realizado": "Realizado",
    "estimado": "Estimado",
    "sem_dado": "Sem dado",
    "provavel_cancelado": "Provável cancelamento",
}
STATUS_COR = {
    "Realizado": "#2e7d32", "Estimado": "#81c784", "Buscando": "#90a4ae", "Programado": "#cfd8dc",
    "Sem dado": "#ffb74d", "Provável cancelamento": "#e57373",
}


# --------------------------------------------------------------------------- acesso
def senha_ok() -> bool:
    senha = st.secrets.get("APP_PASSWORD")
    if not senha or st.session_state.get("autenticado"):
        return True
    with st.form("login"):
        st.subheader("OTP BOAB")
        tentativa = st.text_input("Senha", type="password")
        if st.form_submit_button("Entrar"):
            if tentativa == senha:
                st.session_state["autenticado"] = True
                st.rerun()
            st.error("Senha incorreta")
    return False


if not senha_ok():
    st.stop()


@st.cache_resource
def cliente():
    return db.conectar(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_SERVICE_KEY"])


sb = cliente()


@st.cache_data(ttl=120)
def carregar_aeroportos() -> pd.DataFrame:
    return pd.DataFrame(sb.table("aeroportos").select("*").order("iata").execute().data)


@st.cache_data(ttl=120)
def carregar_movimentos(ini: date, fim: date) -> pd.DataFrame:
    linhas = db.buscar_tudo(sb.table("malha").select("*")
                            .gte("data_op", ini.isoformat()).lte("data_op", fim.isoformat()))
    return pd.DataFrame(linhas)


@st.cache_data(ttl=120)
def carregar_logs(desde: datetime) -> pd.DataFrame:
    linhas = db.buscar_tudo(sb.table("coleta_log").select("*")
                            .gte("executado_em", desde.strftime("%Y-%m-%dT%H:%M:%SZ")))
    return pd.DataFrame(linhas)


def limpar_cache():
    carregar_aeroportos.clear()
    carregar_movimentos.clear()
    carregar_logs.clear()


aeros = carregar_aeroportos()
mapa_tz = dict(zip(aeros["iata"], aeros["tz"])) if not aeros.empty else {}
mapa_nome = dict(zip(aeros["iata"], aeros["nome"])) if not aeros.empty else {}
mapa_grupo = dict(zip(aeros["iata"], aeros["grupo"])) if not aeros.empty else {}

# --------------------------------------------------------------------------- filtros
st.sidebar.title("✈️ OTP BOAB")
hoje = datetime.now(timezone(timedelta(hours=-3))).date()
periodo = st.sidebar.date_input("Período (data da malha)", value=(hoje - timedelta(days=6), hoje))
ini, fim = (periodo if isinstance(periodo, tuple) and len(periodo) == 2 else (hoje, hoje))
grupos = sorted(set(mapa_grupo.values()))
sel_grupos = st.sidebar.multiselect("Grupo", grupos, default=grupos)
opcoes_aero = [a for a in mapa_nome if mapa_grupo.get(a) in sel_grupos]
sel_aeros = st.sidebar.multiselect("Aeroportos", opcoes_aero, default=opcoes_aero,
                                   format_func=lambda a: f"{a} — {mapa_nome.get(a, '')}")
tipo = st.sidebar.radio("Tipo de voo", ["Todos", "Regular (J)", "Charter (C)"], horizontal=False)
if st.sidebar.button("🔄 Atualizar dados"):
    limpar_cache()
    st.rerun()

df = carregar_movimentos(ini, fim)
if not df.empty:
    df = df[df["aeroporto"].isin(sel_aeros)]
    if tipo.startswith("Regular"):
        df = df[df["tipo_voo"] == "J"]
    elif tipo.startswith("Charter"):
        df = df[df["tipo_voo"] == "C"]
    df["Status"] = df["status"].map(STATUS_ROTULO)
    for c in ["prog_utc", "evento_utc", "calco_est_utc"]:
        df[c] = pd.to_datetime(df[c], utc=True, errors="coerce")

    def local(row, col):
        ts = row[col]
        return ts.tz_convert(mapa_tz.get(row["aeroporto"], "America/Sao_Paulo")).strftime("%d/%m %H:%M") if pd.notna(ts) else ""

    df["Prog. (local)"] = df.apply(lambda r: local(r, "prog_utc"), axis=1)
    df["Calço est. (local)"] = df.apply(lambda r: local(r, "calco_est_utc"), axis=1)


def indicadores(g: pd.DataFrame) -> dict:
    agora = pd.Timestamp.now(tz="UTC")
    vencidos = g[g["prog_utc"] <= agora]  # já deveriam ter acontecido
    medidos = g[g["status"].isin(["realizado", "estimado"])]
    cheg, part = medidos[medidos["arr_dep"] == "A"], medidos[medidos["arr_dep"] == "D"]
    canc = (g["status"] == "provavel_cancelado").sum()
    fechados = g["status"].isin(["realizado", "estimado", "sem_dado", "provavel_cancelado"]).sum()
    return {
        "Programados": len(g),
        "Já previstos": len(vencidos),
        "Medidos": len(medidos),
        "Cobertura %": 100 * len(medidos) / fechados if fechados else None,
        "OTP15 cheg. %": 100 * cheg["pontual"].mean() if len(cheg) else None,
        "OTP15 part. %": 100 * part["pontual"].mean() if len(part) else None,
        "Atraso médio (min)": medidos["atraso_min"].mean() if len(medidos) else None,
        "Prov. cancel.": int(canc),
        "Sem dado": int((g["status"] == "sem_dado").sum()),
        "Regularidade %": 100 * (1 - canc / fechados) if fechados else None,
        "Fora da coleta": int(((g["status"] == "programado") & (g["prog_utc"] < agora - pd.Timedelta(hours=36))).sum()),
    }


aba_painel, aba_voos, aba_malha, aba_cred, aba_cfg = st.tabs(
    ["📊 Painel", "🛫 Voos", "📁 Malha", "💳 Créditos", "⚙️ Configuração"])

# --------------------------------------------------------------------------- painel
with aba_painel:
    if df.empty:
        st.info("Nenhum movimento no período. Carregue a malha na aba **Malha**.")
    else:
        k = indicadores(df)
        c = st.columns(6)
        fmt = lambda v, suf="%": "—" if v is None or pd.isna(v) else f"{v:.1f}{suf}"
        c[0].metric("Programados", k["Programados"])
        c[1].metric("OTP15 chegadas", fmt(k["OTP15 cheg. %"]))
        c[2].metric("OTP15 partidas", fmt(k["OTP15 part. %"]))
        c[3].metric("Cobertura FR24", fmt(k["Cobertura %"]), help="Medidos ÷ movimentos já encerrados")
        c[4].metric("Regularidade", fmt(k["Regularidade %"]), help="1 − prováveis cancelamentos ÷ encerrados")
        c[5].metric("Atraso médio", fmt(k["Atraso médio (min)"], " min"))
        st.caption("OTP15 = calço estimado (pouso + táxi-in / decolagem − táxi-out) até 15 min do programado. "
                   "Voos 'sem dado' e 'provável cancelamento' ficam fora do OTP.")
        if k["Fora da coleta"]:
            st.caption(f"ℹ️ {k['Fora da coleta']} movimentos do período são anteriores ao início da coleta "
                       "(ou à janela de 36 h) e não entram nos indicadores.")

        st.subheader("Por aeroporto")
        tab = pd.DataFrame([{"Grupo": mapa_grupo.get(a, ""), "Aeroporto": a, "Nome": mapa_nome.get(a, ""), **indicadores(g)}
                            for a, g in df.groupby("aeroporto")]).sort_values(["Grupo", "Aeroporto"])
        st.dataframe(tab, hide_index=True, width="stretch",
                     column_config={c: st.column_config.NumberColumn(format="%.1f")
                                    for c in ["Cobertura %", "OTP15 cheg. %", "OTP15 part. %",
                                              "Atraso médio (min)", "Regularidade %"]})

        col1, col2 = st.columns(2)
        with col1:
            st.subheader("OTP15 por dia")
            med = df[df["status"].isin(["realizado", "estimado"])]
            if len(med):
                dia = (med.groupby(["data_op", "arr_dep"])["pontual"].mean().mul(100).reset_index()
                       .replace({"arr_dep": {"A": "Chegadas", "D": "Partidas"}}))
                st.altair_chart(alt.Chart(dia).mark_line(point=True).encode(
                    x=alt.X("data_op:T", title=None), y=alt.Y("pontual:Q", title="OTP15 %", scale=alt.Scale(domain=[0, 100])),
                    color=alt.Color("arr_dep:N", title=None), tooltip=["data_op:T", "arr_dep", alt.Tooltip("pontual:Q", format=".1f")]),
                    width="stretch")
            else:
                st.info("Ainda sem voos medidos no período.")
        with col2:
            st.subheader("Status dos movimentos")
            cont = df.groupby(["aeroporto", "Status"]).size().reset_index(name="Movimentos")
            st.altair_chart(alt.Chart(cont).mark_bar().encode(
                x=alt.X("Movimentos:Q", stack="normalize", title="% dos movimentos"),
                y=alt.Y("aeroporto:N", title=None),
                color=alt.Color("Status:N", scale=alt.Scale(domain=list(STATUS_COR), range=list(STATUS_COR.values()))),
                tooltip=["aeroporto", "Status", "Movimentos"]), width="stretch")

        alertas = df[df["status"].isin(["provavel_cancelado", "sem_dado"])]
        if len(alertas):
            st.subheader(f"⚠️ Para confirmar com o aeroporto ({len(alertas)})")
            st.dataframe(alertas[["aeroporto", "Prog. (local)", "n_voo", "arr_dep", "tipo_voo", "orig_dest", "Status"]]
                         .sort_values("Prog. (local)"), hide_index=True, width="stretch")

# --------------------------------------------------------------------------- voos
with aba_voos:
    if df.empty:
        st.info("Sem movimentos.")
    else:
        status_sel = st.multiselect("Status", list(STATUS_ROTULO.values()), default=list(STATUS_ROTULO.values()))
        v = df[df["Status"].isin(status_sel)].sort_values("prog_utc")
        st.dataframe(
            v[["aeroporto", "Prog. (local)", "n_voo", "arr_dep", "tipo_voo", "orig_dest", "equipamento",
               "Status", "Calço est. (local)", "atraso_min", "pontual", "evento_qualidade", "match_metodo",
               "registro", "callsign", "tentativas"]],
            hide_index=True, width="stretch",
            column_config={"arr_dep": "A/D", "atraso_min": st.column_config.NumberColumn("Atraso (min)"),
                           "pontual": st.column_config.CheckboxColumn("Pontual"),
                           "evento_qualidade": "Qualidade", "match_metodo": "Casado por"})
        st.download_button("Baixar CSV", v.drop(columns=["Status"]).to_csv(index=False).encode("utf-8-sig"),
                           file_name=f"otp_boab_{ini}_{fim}.csv", mime="text/csv")

# --------------------------------------------------------------------------- malha
with aba_malha:
    st.subheader("Malha automática — SIROS/ANAC")
    _p = db.parametros(sb)
    st.caption(f"O coletor atualiza a malha pelo SIROS a cada 6 h (ontem, hoje e amanhã; horários em UTC). "
               f"Última sincronização: **{_p.get('siros_ultima_sync') or 'nunca'}** · "
               f"ativo: **{'sim' if _p.get('siros_ativo', '1') == '1' else 'não'}**")
    if st.button("Sincronizar SIROS agora"):
        import coletor
        with st.spinner("Baixando voos do SIROS..."):
            try:
                _p["siros_ultima_sync"] = ""
                _p["siros_ativo"] = "1"
                msg = coletor.sincronizar_siros(sb, _p, db.aeroportos(sb), datetime.now(timezone.utc))
                st.success(msg)
                limpar_cache()
            except Exception as e:
                st.error(f"Não foi possível acessar o SIROS: {e}")

    st.subheader("Carregar arquivo de malha (ex.: charters)")
    st.caption("Use para voos que não estão no SIROS, como os fretamentos de Carajás.")
    st.caption("Layout do arquivo de malha (ex.: CKS_W26_20261221.csv). Uma nova versão substitui os "
               "movimentos futuros ainda não medidos; voos já medidos não são alterados.")
    arquivos = st.file_uploader("Arquivos CSV", type=["csv"], accept_multiple_files=True)
    horario = st.radio("Os horários do arquivo estão em", ["Hora local do aeroporto", "UTC"], horizontal=True)
    if arquivos:
        previas = []
        for arq in arquivos:
            sugestao = aeroporto_do_nome(arq.name)
            opcoes = list(mapa_nome)
            aero = st.selectbox(f"Aeroporto de **{arq.name}**", opcoes,
                                index=opcoes.index(sugestao) if sugestao in opcoes else 0, key=f"aero_{arq.name}")
            try:
                m = ler_malha(arq, aero, "local" if horario.startswith("Hora") else "utc", tz=mapa_tz.get(aero))
                previas.append((arq.name, m))
                st.write(f"{len(m)} movimentos · {m['data_op'].min()} a {m['data_op'].max()} · "
                         f"{(m['tipo_voo'] == 'C').sum()} charters")
            except Exception as e:
                st.error(f"{arq.name}: {e}")
        if previas and st.button("Gravar no Supabase", type="primary"):
            for nome, m in previas:
                r = db.carregar_malha(sb, m, nome, hoje)
                st.success(f"{nome}: {r['inseridos']} movimentos enviados ({r['removidos']} futuros substituídos)")
            limpar_cache()

    st.subheader("Malha carregada")
    resumo = db.buscar_tudo(sb.table("malha").select("aeroporto,data_op,arquivo"))
    if resumo:
        r = pd.DataFrame(resumo)
        r["origem"] = r["arquivo"].where(r["arquivo"] == "SIROS", "Arquivo")
        r = r.groupby(["aeroporto", "origem"]).agg(
            de=("data_op", "min"), ate=("data_op", "max"), movimentos=("data_op", "size")).reset_index()
        st.dataframe(r, hide_index=True, width="stretch")

# --------------------------------------------------------------------------- créditos
with aba_cred:
    params = db.parametros(sb)
    orcamento = int(params.get("orcamento_mensal", 30000))
    agora = datetime.now(timezone.utc)
    inicio_mes = agora.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    logs = carregar_logs(inicio_mes - timedelta(days=31))
    if logs.empty:
        st.info("O coletor ainda não rodou.")
    else:
        logs["executado_em"] = pd.to_datetime(logs["executado_em"], utc=True)
        mes = logs[logs["executado_em"] >= inicio_mes]
        gasto = int(mes["creditos_estimados"].sum())
        ultimo = logs.sort_values("executado_em").iloc[-1]
        c = st.columns(4)
        c[0].metric("Créditos no mês (estimado)", f"{gasto:,}".replace(",", "."), f"de {orcamento:,}".replace(",", "."))
        c[1].metric("Uso do orçamento", f"{100 * gasto / orcamento:.0f}%")
        api = ultimo.get("creditos_api_30d")
        c[2].metric("Créditos 30 dias (API FR24)", "—" if pd.isna(api) else f"{int(api):,}".replace(",", "."))
        c[3].metric("Última execução", ultimo["executado_em"].tz_convert("America/Recife").strftime("%d/%m %H:%M"),
                    ultimo["modo"])
        st.progress(min(1.0, gasto / orcamento))
        dia = (mes.assign(dia=mes["executado_em"].dt.tz_convert("America/Recife").dt.date)
               .groupby("dia")[["creditos_estimados", "itens", "chamadas"]].sum().reset_index())
        st.altair_chart(alt.Chart(dia).mark_bar().encode(
            x=alt.X("dia:T", title=None), y=alt.Y("creditos_estimados:Q", title="Créditos/dia"),
            tooltip=["dia:T", "creditos_estimados", "itens", "chamadas"]), width="stretch")
        itens_30d = logs[logs["executado_em"] >= agora - timedelta(days=30)]["itens"].sum()
        if not pd.isna(api) and itens_30d:
            st.caption(f"Calibração: a API registra {int(api)} créditos para {int(itens_30d)} voos devolvidos "
                       f"em 30 dias ≈ **{api / itens_30d:.1f} créditos por voo** "
                       f"(parâmetro atual: {params.get('creditos_por_item')}).")
        st.dataframe(logs.sort_values("executado_em", ascending=False).head(50), hide_index=True,
                     width="stretch")

# --------------------------------------------------------------------------- configuração
with aba_cfg:
    st.subheader("Tempos de táxi por aeroporto")
    st.caption("Usados para estimar o calço a partir do pouso/decolagem do FR24. Calibre com o RIMA mensal.")
    ed = st.data_editor(aeros[["iata", "icao", "nome", "tz", "taxi_out_min", "taxi_in_min", "ativo"]],
                        hide_index=True, disabled=["iata", "icao", "tz"], width="stretch")
    if st.button("Salvar tempos de táxi"):
        for r in ed.to_dict("records"):
            sb.table("aeroportos").update({"taxi_out_min": int(r["taxi_out_min"]), "taxi_in_min": int(r["taxi_in_min"]),
                                           "nome": r["nome"], "ativo": bool(r["ativo"])}).eq("iata", r["iata"]).execute()
        limpar_cache()
        st.success("Salvo.")

    st.subheader("Parâmetros do coletor")
    p = pd.DataFrame(sb.table("parametros").select("*").order("chave").execute().data)
    ped = st.data_editor(p, hide_index=True, disabled=["chave", "descricao"], width="stretch")
    if st.button("Salvar parâmetros"):
        for r in ped.to_dict("records"):
            sb.table("parametros").update({"valor": str(r["valor"])}).eq("chave", r["chave"]).execute()
        st.success("Salvo.")
