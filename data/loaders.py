# data/loaders.py
# Carrega as vendas. Com o banco novo configurado, lê dele;
# sem ele, usa dados fictícios (data/demo.py) para o painel abrir.
from pathlib import Path

import pandas as pd
import streamlit as st
from sqlalchemy import text

from .db import get_engine, tem_segredo
from .demo import gerar_pedidos_demo, gerar_vendas_demo
from .padronizacao import padronizar

QUERIES = Path(__file__).resolve().parent.parent / "queries"
QUERY_VENDAS = QUERIES / "vendas.sql"
QUERY_PEDIDOS = QUERIES / "pedidos.sql"


def usando_demo() -> bool:
    return not tem_segredo("database")


@st.cache_data(ttl=3600)  # relê o banco no máximo a cada 1 hora
def _ler_vendas_brutas(modo: str) -> pd.DataFrame:
    # "modo" faz parte da chave do cache: trocar de fictício para banco
    # (ou vice-versa) nunca reaproveita a tabela guardada do outro modo.
    if modo == "demo":
        df = gerar_vendas_demo()
    else:
        query = QUERY_VENDAS.read_text(encoding="utf-8")
        with get_engine().connect() as conn:
            df = pd.read_sql_query(text(query), conn)
    df["emissao"] = pd.to_datetime(df["emissao"])
    return df


def carregar_vendas() -> pd.DataFrame:
    # A padronização fica FORA do cache: se as regras mudarem no código,
    # valem na hora, sem esperar o cache de 1 hora expirar.
    return padronizar(_ler_vendas_brutas("demo" if usando_demo() else "banco"))


@st.cache_data(ttl=3600)
def _ler_pedidos_brutos(modo: str) -> pd.DataFrame:
    if modo == "demo":
        df = gerar_pedidos_demo()
    else:
        query = QUERY_PEDIDOS.read_text(encoding="utf-8")
        with get_engine().connect() as conn:
            df = pd.read_sql_query(text(query), conn)
    for c in ("emissao_pedido", "data_entrega"):
        df[c] = pd.to_datetime(df[c])
    return df


def carregar_pedidos() -> tuple[pd.DataFrame | None, str | None]:
    """Carteira de pedidos em aberto. Devolve (tabela, aviso). Se falhar, (None, motivo)."""
    try:
        return padronizar(_ler_pedidos_brutos("demo" if usando_demo() else "banco")), None
    except Exception as e:  # o faturamento continua aparecendo mesmo sem pedidos
        return None, str(getattr(e, "orig", e)).strip().splitlines()[0][:300]


@st.cache_data(ttl=3600)
def _ler_ptax(modo: str) -> pd.DataFrame:
    if modo == "demo":
        return pd.DataFrame(columns=["data", "usd_brl"])
    with get_engine().connect() as conn:
        df = pd.read_sql_query(text("SELECT data, usd_brl FROM taxa_cambio ORDER BY data"), conn)
    df["data"] = pd.to_datetime(df["data"])
    df["usd_brl"] = df["usd_brl"].astype(float)
    return df


def carregar_ptax() -> pd.DataFrame | None:
    """PTAX diária (R$ por US$). None se o banco não deixar ler."""
    try:
        return _ler_ptax("demo" if usando_demo() else "banco")
    except Exception:
        return None


@st.cache_data(ttl=3600)
def _ler_peso(modo: str) -> pd.DataFrame:
    if modo == "demo":
        return pd.DataFrame(columns=["data", "usd_mxn"])
    with get_engine().connect() as conn:
        df = pd.read_sql_query(text("SELECT data, usd_mxn FROM taxa_cambio_mxn ORDER BY data"), conn)
    df["data"] = pd.to_datetime(df["data"])
    df["usd_mxn"] = df["usd_mxn"].astype(float)
    return df


def carregar_peso() -> tuple[pd.DataFrame | None, str | None]:
    """Pesos mexicanos por dólar, por dia. Se não der para ler, (None, motivo)."""
    try:
        return _ler_peso("demo" if usando_demo() else "banco"), None
    except Exception as e:
        return None, str(getattr(e, "orig", e)).strip().splitlines()[0][:200]
