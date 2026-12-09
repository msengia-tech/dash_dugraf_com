# auth/acesso.py
# Quem vê o quê. Ex.: gerente do México vê só MEXICO; diretoria vê tudo.
# Visões: BRASIL, LATAM (faturado pelo Brasil p/ cliente de fora) e MEXICO.
#
# Funciona em dois modos:
#  - Sem [auth] nos Secrets: não pede login e mostra tudo (modo teste).
#  - Com [auth] nos Secrets: login Google (st.login) e a lista [acesso]
#    diz as visões de cada e-mail. E-mail fora da lista não vê nada.
import streamlit as st

from data.db import tem_segredo

TODAS = ["BRASIL", "LATAM", "MEXICO"]


def login_ativo() -> bool:
    return tem_segredo("auth")


def origens_permitidas() -> list[str]:
    if not login_ativo():
        return TODAS

    if not st.user.get("is_logged_in", False):
        st.info("Entre com sua conta Google da Dugraf para ver o painel.")
        st.button("Entrar com Google", on_click=st.login, type="primary")
        st.stop()

    email = (st.user.get("email") or "").lower()
    regras = {k.lower(): v for k, v in st.secrets.get("acesso", {}).items()}
    origens = regras.get(email)
    if origens is None:
        st.error(f"O e-mail {email} ainda não tem acesso a este painel. Peça liberação ao Martinho.")
        st.button("Sair", on_click=st.logout)
        st.stop()

    with st.sidebar:
        st.caption(f"Conectado como {email}")
        st.button("Sair", on_click=st.logout)
    return [o.upper() for o in origens]
