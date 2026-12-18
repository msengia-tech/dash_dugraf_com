# components/pagina.py
# Início comum de toda página: cabeçalho, login, dados e filtros.
import streamlit as st

from auth.acesso import origens_permitidas
from components.filtros import filtros_sidebar
from components.header import show_header
from data.loaders import carregar_pedidos, carregar_vendas, com_vendedor_atual, usando_demo


def iniciar_pagina(titulo: str, com_pedidos: bool = False) -> dict:
    show_header(titulo)
    st.logo("assets/logo_dugraf_branco.png", size="large")

    origens = origens_permitidas()

    if usando_demo():
        st.warning(
            "Modo de teste: os números abaixo são FICTÍCIOS. "
            "O painel passa a mostrar dados reais quando o banco novo for configurado nos Secrets.",
            icon="🧪",
        )

    try:
        df = carregar_vendas()
    except Exception as e:  # mostra o motivo em português, sem senhas
        motivo = str(getattr(e, "orig", e)).strip().splitlines()[0][:300]
        dicas = {
            "password authentication failed": "a SENHA do painel_leitura nos Secrets não confere com a do passo 1.",
            "could not translate host name": "o HOST nos Secrets está errado (deve começar com ep- e terminar com neon.tech).",
            "does not exist": "o nome do banco (database) ou do usuário nos Secrets está errado.",
            "permission denied": "o usuário painel_leitura não tem permissão (rode de novo o criar_tabelas.sql).",
        }
        dica = next((d for k, d in dicas.items() if k in motivo.lower()), "confira os dados em Settings → Secrets.")
        st.error(f"Não consegui ler o banco do painel: {dica}\n\nDetalhe técnico: `{motivo}`")
        st.stop()
    ped, aviso_ped = carregar_pedidos() if com_pedidos else (None, None)
    ped = com_vendedor_atual(ped, df)
    f = filtros_sidebar(df, origens, ped)
    f["aviso_pedidos"] = aviso_ped
    f["origens"] = origens
    return f
