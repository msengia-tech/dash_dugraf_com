# components/pagina.py
# Início comum de toda página: cabeçalho, login, dados e filtros.
import streamlit as st

from auth.acesso import origens_permitidas
from components.filtros import filtros_sidebar
from components.header import show_header
from data.loaders import carregar_vendas, usando_demo


def iniciar_pagina(titulo: str) -> dict:
    show_header(titulo)
    st.logo("assets/logo_dugraf_branco.png", size="large")

    origens = origens_permitidas()

    if usando_demo():
        st.warning(
            "Modo de teste: os números abaixo são FICTÍCIOS. "
            "O painel passa a mostrar dados reais quando o banco novo for configurado nos Secrets.",
            icon="🧪",
        )

    df = carregar_vendas()
    f = filtros_sidebar(df, origens)
    f["origens"] = origens
    return f
