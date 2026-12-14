# data/loaders.py
# Carrega as vendas. Com o banco novo configurado, lê dele;
# sem ele, usa dados fictícios (data/demo.py) para o painel abrir.
from pathlib import Path

import pandas as pd
import streamlit as st
from sqlalchemy import text

from .db import get_engine, tem_segredo
from .demo import gerar_clientes_demo, gerar_pedidos_demo, gerar_vendas_demo
from .padronizacao import padronizar

QUERIES = Path(__file__).resolve().parent.parent / "queries"
QUERY_VENDAS = QUERIES / "vendas.sql"
QUERY_PEDIDOS = QUERIES / "pedidos.sql"
QUERY_CARTEIRA_VENDAS = QUERIES / "carteira_vendas.sql"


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


# ---------------------------------------------------------------- Analítico de Carteira
@st.cache_data(ttl=3600)
def _ler_clientes(modo: str) -> pd.DataFrame:
    if modo == "demo":
        return gerar_clientes_demo()
    with get_engine().connect() as conn:
        return pd.read_sql_query(text("SELECT * FROM dim_cliente"), conn)


def carregar_clientes() -> tuple[pd.DataFrame | None, str | None]:
    """Cadastro de clientes do Senior (um por linha). Se não der para ler, (None, motivo)."""
    try:
        return _ler_clientes("demo" if usando_demo() else "banco"), None
    except Exception as e:
        return None, str(getattr(e, "orig", e)).strip().splitlines()[0][:300]


@st.cache_data(ttl=3600)
def _ler_vendas_carteira(modo: str, ano: int) -> pd.DataFrame:
    """Vendas do Brasil do ano e dos 2 anteriores (os indicadores de churn, risco, novos e
    recuperados olham para trás), com o código do cliente quando o banco já tiver."""
    if modo == "demo":
        df = gerar_vendas_demo()
        df = df[(df["origem"] == "BRASIL") & df["emissao"].dt.year.between(ano - 2, ano)]
        return df.assign(cod_cliente=None)[["cod_cliente", "cliente", "emissao", "nota_fiscal", "familia",
                                            "valor_brl", "valor_usd"]]
    params = {"ini": f"{ano - 2}-01-01", "fim": f"{ano + 1}-01-01"}
    try:
        with get_engine().connect() as conn:
            df = pd.read_sql_query(text(QUERY_CARTEIRA_VENDAS.read_text(encoding="utf-8")), conn, params=params)
    except Exception:
        # banco ainda sem a coluna cod_cliente (carga antiga): liga as vendas pelo nome do cliente
        sql = QUERY_CARTEIRA_VENDAS.read_text(encoding="utf-8").replace("v.cod_cliente", "NULL AS cod_cliente")
        with get_engine().connect() as conn:
            df = pd.read_sql_query(text(sql), conn, params=params)
    df["emissao"] = pd.to_datetime(df["emissao"])
    return df


def carregar_vendas_carteira(ano: int) -> pd.DataFrame:
    return _ler_vendas_carteira("demo" if usando_demo() else "banco", int(ano))


@st.cache_data(ttl=600)
def _ler_ultima_carga(modo: str):
    if modo == "demo":
        return pd.Timestamp.now(tz="America/Sao_Paulo")
    with get_engine().connect() as conn:
        fim = conn.execute(text("SELECT max(fim) FROM log_carga WHERE fonte = 'SENIOR'")).scalar()
    return pd.Timestamp(fim) if fim is not None else None


def ultima_atualizacao_vendas() -> pd.Timestamp | None:
    """Data e hora (Brasília) da última carga de vendas do Senior."""
    try:
        t = _ler_ultima_carga("demo" if usando_demo() else "banco")
    except Exception:
        return None
    if t is None or pd.isna(t):
        return None
    return t.tz_convert("America/Sao_Paulo") if t.tzinfo is not None else t


@st.cache_data(ttl=600)
def _ler_ultimas_atualizacoes(modo: str) -> dict:
    """Por origem (BRASIL / MEXICO): data da última NF, do último pedido e hora da última carga."""
    if modo == "demo":
        agora = pd.Timestamp.now(tz="America/Sao_Paulo").floor("min")
        hoje = agora.normalize().tz_localize(None)
        return {
            "BRASIL": {"venda": hoje, "pedido": hoje, "carga_vendas": agora, "carga_pedidos": agora},
            "MEXICO": {"venda": hoje - pd.Timedelta(days=1), "pedido": None,
                       "carga_vendas": agora - pd.Timedelta(hours=3), "carga_pedidos": None},
        }
    res = {o: {"venda": None, "pedido": None, "carga_vendas": None, "carga_pedidos": None}
           for o in ("BRASIL", "MEXICO")}
    consultas = {
        "venda": "SELECT origem, max(emissao) FROM vw_vendas_painel GROUP BY origem",
        "carga_vendas": ("SELECT CASE WHEN fonte = 'JETACCESS' THEN 'MEXICO' ELSE 'BRASIL' END, max(fim) "
                         "FROM log_carga WHERE fonte IN ('SENIOR', 'JETACCESS') GROUP BY 1"),
        "pedido": "SELECT origem, max(emissao_pedido) FROM fato_pedidos GROUP BY origem",
        "carga_pedidos": "SELECT origem, max(carregado_em) FROM fato_pedidos GROUP BY origem",
    }
    with get_engine().connect() as conn:
        for campo, sql in consultas.items():
            try:
                linhas = conn.execute(text(sql)).fetchall()
            except Exception:  # ex.: tabela de pedidos ainda sem GRANT
                conn.rollback()
                continue
            for origem, valor in linhas:
                if origem in res and valor is not None:
                    res[origem][campo] = pd.Timestamp(valor)
    return res


def ultimas_atualizacoes() -> dict | None:
    """Datas da última venda e do último pedido por origem, com a hora da carga (Brasília)."""
    try:
        res = _ler_ultimas_atualizacoes("demo" if usando_demo() else "banco")
    except Exception:
        return None
    for d in res.values():
        for campo in ("carga_vendas", "carga_pedidos"):
            t = d.get(campo)
            if t is not None and t.tzinfo is not None:
                d[campo] = t.tz_convert("America/Sao_Paulo")
    return res
