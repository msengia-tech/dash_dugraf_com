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

    moeda = st.sidebar.radio("Moeda", list(MOEDAS), horizontal=True)

    i1, f1, i2, f2 = _datas_padrao()
    st.sidebar.markdown("**Período anterior**")
    c1, c2 = st.sidebar.columns(2)
    ini_p1 = c1.date_input("De", i1, key="p1_ini", format="DD/MM/YYYY")
    fim_p1 = c2.date_input("Até", f1, key="p1_fim", format="DD/MM/YYYY")
    st.sidebar.markdown("**Período atual**")
    c3, c4 = st.sidebar.columns(2)
    ini_p2 = c3.date_input("De", i2, key="p2_ini", format="DD/MM/YYYY")
    fim_p2 = c4.date_input("Até", f2, key="p2_fim", format="DD/MM/YYYY")

    for coluna, rotulo in (
        ("pais_cliente", "País do cliente"),
        ("filial", "Filial"),
        ("segmento", "Segmento"),
        ("representante", "Representante"),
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
