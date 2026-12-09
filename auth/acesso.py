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


def _visoes_do_email(email: str) -> list[str] | None:
    regras = {k.lower(): v for k, v in st.secrets.get("acesso", {}).items()}
    origens = regras.get(email.lower())
    return [str(o).upper() for o in origens] if origens is not None else None


def origens_permitidas() -> list[str]:
    if not login_ativo():
        # App privado do Streamlit Cloud: o próprio Streamlit já pede login
        # e informa o e-mail de quem está vendo. Se houver [acesso], aplica as visões.
        email = (st.user.get("email") or "").lower() if tem_segredo("acesso") else ""
        if not email or email.startswith("test@"):
            return TODAS
        visoes = _visoes_do_email(email)
        if visoes is None:
            st.error(f"O e-mail {email} ainda não tem acesso a este painel. Peça liberação ao Martinho.")
            st.stop()
        st.sidebar.caption(f"Conectado como {email}")
        return visoes

    if not st.user.get("is_logged_in", False):
        st.info("Entre com sua conta Google da Dugraf para ver o painel.")
        st.button("Entrar com Google", on_click=st.login, type="primary")
        st.stop()

    email = (st.user.get("email") or "").lower()
    origens = _visoes_do_email(email)
    if origens is None:
        st.error(f"O e-mail {email} ainda não tem acesso a este painel. Peça liberação ao Martinho.")
        st.button("Sair", on_click=st.logout)
        st.stop()

    with st.sidebar:
        st.caption(f"Conectado como {email}")
        st.button("Sair", on_click=st.logout)
    return origens
