# Home.py - ponto de entrada do painel.
# Monta o menu das páginas no topo da tela (st.navigation com position="top").
# Os filtros de cada página continuam na barra lateral.
import streamlit as st

st.set_page_config(page_title="Dashboard Dugraf", layout="wide")

paginas = [
    st.Page("pages/0_Visão_Geral.py", title="Visão geral", default=True),
    st.Page("pages/1_Análise_YTD.py", title="Análise YTD"),
    st.Page("pages/2_Analítico_de_Carteira.py", title="Analítico de carteira"),
    st.Page("pages/3_Estoque_por_Vendedor.py", title="Estoque por vendedor"),
]

st.navigation(paginas, position="top").run()
