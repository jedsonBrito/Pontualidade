"""Identidade visual do painel, no padrão do Portal de Operações (SharePoint) da Aena Brasil."""
from __future__ import annotations

import html

import streamlit as st

LIMA = "#AFC92B"        # faixa verde-limão do portal
LIMA_ESCURO = "#8FA81C"
PETROLEO = "#22686D"    # botões/blocos de ferramentas
PETROLEO_CLARO = "#5E9599"
NAVY = "#1F2532"        # seções escuras
CINZA = "#F2F3F1"
TEXTO = "#1F2532"
AMBAR = "#E0A526"
VERMELHO = "#C8553D"

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Great+Vibes&family=Montserrat:wght@400;600;700;800&display=swap');

html, body, [class*="css"], .stApp, .stMarkdown, .stTextInput, .stSelectbox, button, input {{
    font-family: 'Segoe UI', 'Montserrat', system-ui, sans-serif;
}}
.stApp {{ background: #FFFFFF; }}
header[data-testid="stHeader"] {{ background: transparent; height: 0; }}
#MainMenu, footer, [data-testid="stToolbar"], [data-testid="stDecoration"] {{ visibility: hidden; }}
.block-container {{ padding-top: 1rem; padding-bottom: 3rem; max-width: 1400px; }}

/* barra lateral escura */
section[data-testid="stSidebar"] {{ background: {NAVY}; }}
section[data-testid="stSidebar"] * {{ color: #FFFFFF !important; }}
section[data-testid="stSidebar"] [data-baseweb="select"] > div,
section[data-testid="stSidebar"] [data-baseweb="input"] > div {{ background: #2C3342; border-color: #3B4456; }}
section[data-testid="stSidebar"] [data-baseweb="tag"], section[data-testid="stSidebar"] span[data-baseweb="tag"] {{
    background-color: {PETROLEO} !important; }}
section[data-testid="stSidebar"] [data-testid="stDateInput"] div:not(label *) ,
section[data-testid="stSidebar"] [data-testid="stDateInput"] [data-baseweb] *,
section[data-testid="stSidebar"] [data-baseweb="input"] *, section[data-testid="stSidebar"] input {{
    color: {NAVY} !important; -webkit-text-fill-color: {NAVY} !important; opacity: 1 !important; }}
section[data-testid="stSidebar"] [data-baseweb="select"] > div > div:first-child {{ max-height: 7.5rem; overflow-y: auto; }}
[data-baseweb="radio"] div:first-child {{ border-color: {LIMA} !important; }}
section[data-testid="stSidebar"] .stButton button {{ background: {LIMA}; border: 0; }}
section[data-testid="stSidebar"] .stButton button * {{ color: {NAVY} !important; font-weight: 700; }}
.marca-lateral {{ font-weight: 800; font-size: 1.35rem; letter-spacing: .02em; margin-bottom: .2rem; }}
.marca-lateral span {{ color: {LIMA} !important; }}
.sub-lateral {{ font-size: .78rem; opacity: .75; margin-bottom: 1.2rem; }}

/* abas */
.stTabs [role="tablist"] {{ gap: .25rem; border-bottom: 3px solid {LIMA}; }}
.stTabs [role="tab"] {{ background: {CINZA}; border-radius: 6px 6px 0 0; padding: .55rem 1.2rem !important;
    margin-right: .25rem; }}
.stTabs [role="tab"] p {{ font-weight: 600; color: {NAVY}; }}
.stTabs [role="tab"][aria-selected="true"] {{ background: {NAVY}; }}
.stTabs [role="tab"][aria-selected="true"] p {{ color: #FFFFFF; }}
.stTabs [data-baseweb="tab-highlight"] {{ background: {LIMA}; }}

/* botões */
.stButton button, .stDownloadButton button, .stFormSubmitButton button {{
    background: {PETROLEO}; color: #FFFFFF; border: 0; border-radius: 4px; font-weight: 600; }}
.stButton button:hover, .stDownloadButton button:hover, .stFormSubmitButton button:hover {{
    background: {NAVY}; color: {LIMA}; }}

/* cabeçalho */
.hero {{ background: {LIMA}; border-radius: 6px; padding: 1.6rem 2rem; display: flex; align-items: center;
         gap: 1.2rem; margin-bottom: 1.2rem; position: relative; overflow: hidden; }}
.hero::after {{ content: ""; position: absolute; right: -60px; top: -40px; width: 260px; height: 260px;
                border-radius: 50%; background: rgba(255,255,255,.12); }}
.hero .marca {{ font-weight: 800; font-size: 1.5rem; color: {NAVY}; letter-spacing: .01em; line-height: 1; }}
.hero .marca small {{ display: block; font-weight: 600; font-size: .7rem; letter-spacing: .25em;
                      text-transform: uppercase; margin-top: .25rem; }}
.hero .barra {{ width: 3px; align-self: stretch; background: {NAVY}; }}
.hero h1 {{ font-weight: 800; color: {NAVY}; font-size: 2.3rem; margin: 0; padding: 0; line-height: 1.05; }}
.hero p {{ margin: .35rem 0 0 0; color: {NAVY}; font-style: italic; font-size: .95rem; }}
.hero .carimbo {{ margin-left: auto; text-align: right; color: {NAVY}; font-size: .75rem; z-index: 1; }}
.hero .carimbo b {{ display: block; font-size: 1.05rem; }}

/* faixa de números */
.numeros {{ background: {LIMA}; border-radius: 6px; padding: 1.4rem 2rem 1.6rem; margin: 0 0 1.4rem 0; }}
.numeros .rotulo-faixa {{ color: #FFFFFF; letter-spacing: .32em; font-size: .9rem; font-weight: 600; }}
.numeros .rotulo-faixa b {{ font-weight: 800; }}
.numeros .grade {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 1rem; margin-top: 1rem; }}
.numeros .valor {{ color: #FFFFFF; font-weight: 800; font-size: 2.7rem; line-height: 1; text-align: center;
                   text-shadow: 0 1px 2px rgba(0,0,0,.08); }}
.numeros .nome {{ color: {NAVY}; letter-spacing: .22em; font-size: .78rem; text-align: center; margin-top: .55rem;
                  text-transform: uppercase; font-weight: 600; }}
.numeros .nota {{ color: {NAVY}; font-size: .7rem; font-style: italic; text-align: right; margin-top: .9rem; opacity: .8; }}

/* títulos de seção */
.secao {{ display: flex; align-items: center; gap: .8rem; margin: 1.6rem 0 .8rem 0; }}
.secao .barra {{ width: 3px; height: 2.6rem; background: {NAVY}; }}
.secao h2 {{ font-family: 'Great Vibes', cursive; font-weight: 400; font-size: 2.6rem; color: {NAVY}; margin: 0; padding: 0; }}
.secao .extra {{ font-weight: 700; font-size: 1.4rem; color: {NAVY}; letter-spacing: .03em; }}
.secao.clara .barra {{ background: #FFFFFF; }}
.secao.clara h2, .secao.clara .extra {{ color: #FFFFFF; }}
.texto-secao {{ font-style: italic; color: {PETROLEO_CLARO}; font-size: .95rem; margin: -.3rem 0 1rem 0; }}

/* blocos escuros (containers com key que começa com 'escuro') */
[class*="st-key-escuro"] {{ background: {NAVY}; border-radius: 6px; padding: 1.2rem 1.6rem 1.6rem; }}
[class*="st-key-escuro"] p, [class*="st-key-escuro"] span, [class*="st-key-escuro"] label {{ color: #E8ECEF; }}

/* cartões dos aeroportos */
.cartoes {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(175px, 1fr)); gap: .7rem; }}
.cartao {{ background: {PETROLEO}; border-radius: 4px; padding: .9rem 1rem .8rem; color: #FFFFFF; position: relative;
           box-shadow: 0 2px 4px rgba(0,0,0,.12); border-top: 5px solid var(--faixa); }}
.cartao .iata {{ font-weight: 800; font-size: 1.35rem; letter-spacing: .04em; }}
.cartao .grupo {{ position: absolute; right: .8rem; top: .9rem; font-size: .65rem; letter-spacing: .15em;
                  background: rgba(255,255,255,.15); padding: .1rem .45rem; border-radius: 3px; }}
.cartao .nome-aero {{ font-size: .78rem; opacity: .85; margin-bottom: .6rem; }}
.cartao .linha {{ display: flex; justify-content: space-between; font-size: .8rem; padding: .12rem 0;
                  border-top: 1px solid rgba(255,255,255,.12); }}
.cartao .linha b {{ font-size: .95rem; }}
.legenda {{ display: flex; gap: 1.2rem; font-size: .75rem; color: #5B6472; margin-top: .6rem; }}
.legenda i {{ display: inline-block; width: 12px; height: 12px; border-radius: 2px; margin-right: .35rem; vertical-align: -1px; }}

/* login */
.login {{ max-width: 420px; margin: 8vh auto 0; }}
</style>
"""


def aplicar_estilo():
    st.markdown(CSS, unsafe_allow_html=True)


def _e(t) -> str:
    return html.escape(str(t))


def cabecalho(titulo: str, subtitulo: str, carimbo_titulo: str = "", carimbo: str = ""):
    st.markdown(f"""
<div class="hero">
  <div class="marca">Aena Brasil<small>Operações</small></div>
  <div class="barra"></div>
  <div><h1>{_e(titulo)}</h1><p>{_e(subtitulo)}</p></div>
  <div class="carimbo">{_e(carimbo_titulo)}<b>{_e(carimbo)}</b></div>
</div>""", unsafe_allow_html=True)


def faixa_numeros(rotulo_normal: str, rotulo_negrito: str, itens: list[tuple[str, str]], nota: str = ""):
    blocos = "".join(f'<div><div class="valor">{_e(v)}</div><div class="nome">{_e(n)}</div></div>' for v, n in itens)
    st.markdown(f"""
<div class="numeros">
  <div class="rotulo-faixa">{_e(rotulo_normal)} <b>{_e(rotulo_negrito)}</b></div>
  <div class="grade">{blocos}</div>
  {f'<div class="nota">{_e(nota)}</div>' if nota else ''}
</div>""", unsafe_allow_html=True)


def secao(titulo: str, extra: str = "", texto: str = "", clara: bool = False):
    st.markdown(f"""
<div class="secao{' clara' if clara else ''}"><div class="barra"></div><h2>{_e(titulo)}</h2>
{f'<span class="extra">– {_e(extra)}</span>' if extra else ''}</div>
{f'<div class="texto-secao">{_e(texto)}</div>' if texto else ''}""", unsafe_allow_html=True)


def cor_otp(v) -> str:
    if v is None or v != v:
        return "#9AA5B1"
    return LIMA if v >= 80 else (AMBAR if v >= 65 else VERMELHO)


def cartoes_aeroportos(linhas: list[dict]):
    """linhas: dicts com iata, nome, grupo, otp_cheg, otp_part, medidos, programados, cobertura."""
    def pct(v):
        return "—" if v is None or v != v else f"{v:.0f}%"

    html_cartoes = []
    for l in linhas:
        otps = [v for v in (l.get("otp_cheg"), l.get("otp_part")) if v is not None and v == v]
        geral = sum(otps) / len(otps) if otps else None
        html_cartoes.append(f"""
<div class="cartao" style="--faixa:{cor_otp(geral)}">
  <div class="grupo">{_e(l.get('grupo', ''))}</div>
  <div class="iata">{_e(l['iata'])}</div>
  <div class="nome-aero">{_e(l.get('nome', ''))}</div>
  <div class="linha"><span>OTP15 chegadas</span><b>{pct(l.get('otp_cheg'))}</b></div>
  <div class="linha"><span>OTP15 partidas</span><b>{pct(l.get('otp_part'))}</b></div>
  <div class="linha"><span>Medidos / prog.</span><b>{l.get('medidos', 0)}/{l.get('programados', 0)}</b></div>
  <div class="linha"><span>Cobertura FR24</span><b>{pct(l.get('cobertura'))}</b></div>
</div>""")
    st.markdown(f'<div class="cartoes">{"".join(html_cartoes)}</div>'
                f'<div class="legenda"><span><i style="background:{LIMA}"></i>OTP ≥ 80%</span>'
                f'<span><i style="background:{AMBAR}"></i>65–80%</span>'
                f'<span><i style="background:{VERMELHO}"></i>&lt; 65%</span>'
                f'<span><i style="background:#9AA5B1"></i>sem medição</span></div>', unsafe_allow_html=True)
