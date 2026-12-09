# data/loaders.py
# Carrega as vendas. Com o banco novo configurado, lê dele;
# sem ele, usa dados fictícios (data/demo.py) para o painel abrir.
from pathlib import Path

import pandas as pd
import streamlit as st
from sqlalchemy import text

from .db import get_engine, tem_segredo
from .demo import gerar_vendas_demo
from .padronizacao import padronizar

QUERY_VENDAS = Path(__file__).resolve().parent.parent / "queries" / "vendas.sql"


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
