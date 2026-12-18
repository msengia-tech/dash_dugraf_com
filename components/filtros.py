# components/filtros.py
# Barra lateral de filtros, igual em todas as páginas.
import datetime

import pandas as pd
import streamlit as st

from transforms.kpis import filtrar_por_periodo

MOEDAS = {"US$": "valor_usd", "R$": "valor_brl"}


def _datas_padrao():
    hoje = datetime.date.today()
    try:
        fim_p1 = hoje.replace(year=hoje.year - 1)
    except ValueError:  # 29/02
        fim_p1 = hoje.replace(year=hoje.year - 1, day=28)
    return datetime.date(hoje.year - 1, 1, 1), fim_p1, datetime.date(hoje.year, 1, 1), hoje


def _lembrar(chave: str, padrao):
    """Mantém a escolha ao trocar de aba: o Streamlit apaga o valor do filtro quando a
    página muda, então guardamos uma cópia (com _ na frente) e a devolvemos ao filtro."""
    if chave not in st.session_state:
        st.session_state[chave] = st.session_state.get(f"_{chave}", padrao)


def _guardar(chave: str, valor):
    st.session_state[f"_{chave}"] = valor
    return valor


def _multi(df: pd.DataFrame, coluna: str, rotulo: str) -> list[str]:
    opcoes = sorted(df[coluna].dropna().unique())
    return st.sidebar.multiselect(rotulo, opcoes, placeholder="Todos")


def filtros_sidebar(df: pd.DataFrame, origens_permitidas: list[str], df_ped: pd.DataFrame | None = None) -> dict:
    """Mostra os filtros e devolve df_p1 (período anterior), df_p2 (atual) e as escolhas.
    Se vier a carteira de pedidos (df_ped), aplica nela os mesmos filtros (menos as datas)."""
    st.sidebar.header("Filtros")
    ped = df_ped

    def _aplicar(tabela, coluna, valores):
        if tabela is None or coluna not in tabela.columns:
            return tabela
        return tabela[tabela[coluna].isin(valores)]

    df = df[df["visao"].isin(origens_permitidas)]
    ped = _aplicar(ped, "visao", origens_permitidas)
    if len(origens_permitidas) > 1:
        visoes = st.sidebar.multiselect(
            "Visão", origens_permitidas, default=origens_permitidas,
            help="LATAM = faturado pelo Brasil para clientes de fora do país.",
        )
        df = df[df["visao"].isin(visoes or origens_permitidas)]
        ped = _aplicar(ped, "visao", visoes or origens_permitidas)

    _lembrar("moeda", list(MOEDAS)[0])
    moeda = _guardar("moeda", st.sidebar.radio("Moeda", list(MOEDAS), horizontal=True, key="moeda"))

    i1, f1, i2, f2 = _datas_padrao()
    st.sidebar.markdown("**Período anterior**")
    c1, c2 = st.sidebar.columns(2)
    _lembrar("p1_ini", i1)
    ini_p1 = _guardar("p1_ini", c1.date_input("De", key="p1_ini", format="DD/MM/YYYY"))
    _lembrar("p1_fim", f1)
    fim_p1 = _guardar("p1_fim", c2.date_input("Até", key="p1_fim", format="DD/MM/YYYY"))
    st.sidebar.markdown("**Período atual**")
    c3, c4 = st.sidebar.columns(2)
    _lembrar("p2_ini", i2)
    ini_p2 = _guardar("p2_ini", c3.date_input("De", key="p2_ini", format="DD/MM/YYYY"))
    _lembrar("p2_fim", f2)
    fim_p2 = _guardar("p2_fim", c4.date_input("Até", key="p2_fim", format="DD/MM/YYYY"))

    for coluna, rotulo in (
        ("pais_cliente", "País do cliente"),
        ("filial", "Filial"),
        ("segmento", "Segmento"),
        ("vendedor_atual", "Vendedor (atual do cliente)"),
        ("familia", "Família"),
        ("tipo", "Tipo"),
        ("produto", "Produto"),
    ):
        escolha = _multi(df, coluna, rotulo)
        if escolha:
            df = df[df[coluna].isin(escolha)]
            ped = _aplicar(ped, coluna, escolha)

    return {
        "df_p1": filtrar_por_periodo(df, "emissao", ini_p1, fim_p1),
        "df_p2": filtrar_por_periodo(df, "emissao", ini_p2, fim_p2),
        "pedidos": ped,
        "periodo": f"De {ini_p2:%d/%m/%y} a {fim_p2:%d/%m/%y}",
        "periodo_ant": f"De {ini_p1:%d/%m/%y} a {fim_p1:%d/%m/%y}",
        "ini_p2": ini_p2,
        "fim_p2": fim_p2,
        "moeda": moeda,
        "col_valor": MOEDAS[moeda],
        "codigo_moeda": "USD" if moeda == "US$" else "BRL",
    }
