# data/loaders.py
# Carrega as vendas. Com o banco novo configurado, lê dele;
# sem ele, usa dados fictícios (data/demo.py) para o painel abrir.
from pathlib import Path

import pandas as pd
import streamlit as st
from sqlalchemy import text

from .db import get_engine, tem_segredo
from .demo import (gerar_cliente_produto_demo, gerar_clientes_demo, gerar_estoque_demo, gerar_estoque_fotos_demo,
                   gerar_pedidos_demo, gerar_produtos_demo, gerar_saidas_sku_demo, gerar_vendas_demo)
from .padronizacao import padronizar
from .vendedor_atual import incluir_vendedor_atual, vendedor_atual_pedidos

QUERIES = Path(__file__).resolve().parent.parent / "queries"
QUERY_VENDAS = QUERIES / "vendas.sql"
QUERY_PEDIDOS = QUERIES / "pedidos.sql"
QUERY_CARTEIRA_VENDAS = QUERIES / "carteira_vendas.sql"
QUERY_ESTOQUE = QUERIES / "estoque.sql"
QUERY_PEDIDOS_ESTOQUE = QUERIES / "pedidos_estoque.sql"
QUERY_CLIENTE_PRODUTO = QUERIES / "cliente_produto.sql"
QUERY_PRODUTOS = QUERIES / "produtos.sql"
QUERY_SAIDAS_SKU = QUERIES / "saidas_sku.sql"
QUERY_ESTOQUE_FOTO = QUERIES / "estoque_foto.sql"
# Analítico de SKU: tabelas de cada país (o México tem as suas, gravadas pela carga_mexico.py)
QUERIES_SKU = {"BRASIL": (QUERY_PRODUTOS, QUERY_SAIDAS_SKU),
               "MEXICO": (QUERIES / "produtos_mx.sql", QUERIES / "saidas_sku_mx.sql")}


def usando_demo() -> bool:
    return not tem_segredo("database")


@st.cache_data(ttl=60, show_spinner=False)
def _marca_ultima_carga() -> str:
    """Hora da última carga gravada (qualquer fonte). Olha o banco no máximo 1 vez por minuto."""
    try:
        with get_engine().connect() as conn:
            return str(conn.execute(text("SELECT max(id) || '|' || max(fim) FROM log_carga")).scalar())
    except Exception:  # sem acesso ao log: relê de hora em hora
        return f"{pd.Timestamp.now():%Y-%m-%d %H}h"


def procurar_carga_nova() -> None:
    """Botão "Atualizar dados": confere a última carga agora, sem esperar o minuto.
    Se houver carga nova, a próxima leitura já traz os dados novos."""
    _marca_ultima_carga.clear()


def _modo() -> str:
    """Chave do cache dos dados: muda a cada carga nova, então o painel relê o banco
    logo depois de cada carga (em até 1 minuto), em vez de esperar o cache vencer."""
    if usando_demo():
        return "demo"
    return f"banco|{_marca_ultima_carga()}"


@st.cache_data(ttl=6 * 3600, max_entries=3)
def _ler_vendas_brutas(modo: str) -> pd.DataFrame:
    # "modo" faz parte da chave do cache: muda a cada carga nova (veja _modo) e ao trocar
    # de fictício para banco, então nunca reaproveita uma tabela velha.
    if modo == "demo":
        df = gerar_vendas_demo()
    else:
        query = QUERY_VENDAS.read_text(encoding="utf-8")
        try:
            with get_engine().connect() as conn:
                df = pd.read_sql_query(text(query), conn)
        except Exception:  # visão antiga, sem cod_cliente: o vendedor atual sai pelo nome do cliente
            with get_engine().connect() as conn:
                df = pd.read_sql_query(text(query.replace(", v.cod_cliente", "")), conn)
    df["emissao"] = pd.to_datetime(df["emissao"])
    return df


def carregar_vendas() -> pd.DataFrame:
    # A padronização fica FORA do cache: se as regras mudarem no código,
    # valem na hora, sem esperar o cache de 1 hora expirar.
    # vendedor_atual = vendedor de hoje do cliente (análises de negócio); representante = quem
    # fez a venda (histórico). Veja data/vendedor_atual.py.
    clientes_br, _ = carregar_clientes()
    return incluir_vendedor_atual(padronizar(_ler_vendas_brutas(_modo())), clientes_br, carregar_clientes_mx())


def com_vendedor_atual(pedidos: pd.DataFrame | None, vendas: pd.DataFrame) -> pd.DataFrame | None:
    """Pedidos em aberto com o vendedor atual do cliente (o mesmo das vendas)."""
    return None if pedidos is None else vendedor_atual_pedidos(pedidos, vendas)


@st.cache_data(ttl=6 * 3600, max_entries=3)
def _ler_clientes_mx(modo: str) -> pd.DataFrame | None:
    if modo == "demo":
        return None
    with get_engine().connect() as conn:
        return pd.read_sql_query(text("SELECT cliente, vendedor FROM dim_cliente_mx"), conn)


def carregar_clientes_mx() -> pd.DataFrame | None:
    """Vendedor atual de cada cliente do México (tabela do Martinho). None enquanto não existir."""
    try:
        return _ler_clientes_mx(_modo())
    except Exception:
        return None


@st.cache_data(ttl=6 * 3600, max_entries=3)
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
        return padronizar(_ler_pedidos_brutos(_modo())), None
    except Exception as e:  # o faturamento continua aparecendo mesmo sem pedidos
        return None, str(getattr(e, "orig", e)).strip().splitlines()[0][:300]


@st.cache_data(ttl=6 * 3600, max_entries=3)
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
        return _ler_ptax(_modo())
    except Exception:
        return None


@st.cache_data(ttl=6 * 3600, max_entries=3)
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
        return _ler_peso(_modo()), None
    except Exception as e:
        return None, str(getattr(e, "orig", e)).strip().splitlines()[0][:200]


# ---------------------------------------------------------------- Analítico de Carteira
@st.cache_data(ttl=6 * 3600, max_entries=3)
def _ler_clientes(modo: str) -> pd.DataFrame:
    if modo == "demo":
        return gerar_clientes_demo()
    with get_engine().connect() as conn:
        return pd.read_sql_query(text("SELECT * FROM dim_cliente"), conn)


def carregar_clientes() -> tuple[pd.DataFrame | None, str | None]:
    """Cadastro de clientes do Senior (um por linha). Se não der para ler, (None, motivo)."""
    try:
        return _ler_clientes(_modo()), None
    except Exception as e:
        return None, str(getattr(e, "orig", e)).strip().splitlines()[0][:300]


@st.cache_data(ttl=6 * 3600, max_entries=3)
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
    return _ler_vendas_carteira(_modo(), int(ano))


@st.cache_data(ttl=6 * 3600, max_entries=3)
def _ler_ultima_carga(modo: str):
    if modo == "demo":
        return pd.Timestamp.now(tz="America/Sao_Paulo")
    with get_engine().connect() as conn:
        fim = conn.execute(text("SELECT max(fim) FROM log_carga WHERE fonte = 'SENIOR'")).scalar()
    return pd.Timestamp(fim) if fim is not None else None


def ultima_atualizacao_vendas() -> pd.Timestamp | None:
    """Data e hora (Brasília) da última carga de vendas do Senior."""
    try:
        t = _ler_ultima_carga(_modo())
    except Exception:
        return None
    if t is None or pd.isna(t):
        return None
    return t.tz_convert("America/Sao_Paulo") if t.tzinfo is not None else t


@st.cache_data(ttl=6 * 3600, max_entries=3)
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
        res = _ler_ultimas_atualizacoes(_modo())
    except Exception:
        return None
    for d in res.values():
        for campo in ("carga_vendas", "carga_pedidos"):
            t = d.get(campo)
            if t is not None and t.tzinfo is not None:
                d[campo] = t.tz_convert("America/Sao_Paulo")
    return res


# ---------------------------------------------------------------- Estoque por vendedor
@st.cache_data(ttl=6 * 3600, max_entries=3)
def _ler_estoque(modo: str) -> pd.DataFrame:
    if modo == "demo":
        df = gerar_estoque_demo()
    else:
        with get_engine().connect() as conn:
            df = pd.read_sql_query(text(QUERY_ESTOQUE.read_text(encoding="utf-8")), conn)
    for c in ("qtde_estoque", "qtde_reserva", "qtde_bloqueada", "disponivel"):
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)
    return df


def carregar_estoque() -> tuple[pd.DataFrame | None, str | None]:
    """Estoque disponível por produto e depósito. Se não der para ler, (None, motivo)."""
    try:
        return _ler_estoque(_modo()), None
    except Exception as e:
        return None, str(getattr(e, "orig", e)).strip().splitlines()[0][:300]


@st.cache_data(ttl=6 * 3600, max_entries=3)
def _ler_pedidos_estoque(modo: str) -> pd.DataFrame:
    if modo == "demo":
        df = gerar_pedidos_demo()
    else:
        with get_engine().connect() as conn:
            df = pd.read_sql_query(text(QUERY_PEDIDOS_ESTOQUE.read_text(encoding="utf-8")), conn)
    for c in ("qtde", "qtde_aberta"):
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)
    return df


def carregar_pedidos_estoque() -> tuple[pd.DataFrame | None, str | None]:
    """Itens dos pedidos em aberto com o código do produto. Se não der para ler, (None, motivo)."""
    try:
        return padronizar(_ler_pedidos_estoque(_modo())), None
    except Exception as e:
        return None, str(getattr(e, "orig", e)).strip().splitlines()[0][:300]


@st.cache_data(ttl=6 * 3600, max_entries=3)
def _ler_cliente_produto(modo: str) -> pd.DataFrame:
    if modo == "demo":
        df = gerar_cliente_produto_demo()
    else:
        with get_engine().connect() as conn:
            df = pd.read_sql_query(text(QUERY_CLIENTE_PRODUTO.read_text(encoding="utf-8")), conn)
    df["ano"] = pd.to_numeric(df["ano"], errors="coerce")
    df["qtde"] = pd.to_numeric(df["qtde"], errors="coerce").fillna(0.0)
    df["pedidos"] = pd.to_numeric(df["pedidos"], errors="coerce").fillna(0)
    df["ultimo_pedido"] = pd.to_datetime(df["ultimo_pedido"], errors="coerce")
    return df


def carregar_cliente_produto() -> tuple[pd.DataFrame | None, str | None]:
    """Todo SKU que cada cliente já pediu (por ano). Se não der para ler, (None, motivo)."""
    try:
        return _ler_cliente_produto(_modo()), None
    except Exception as e:
        return None, str(getattr(e, "orig", e)).strip().splitlines()[0][:300]


# ---------------------------------------------------------------- Analítico de SKU
@st.cache_data(ttl=6 * 3600, max_entries=3)
def _ler_produtos(modo: str, pais: str = "BRASIL") -> pd.DataFrame:
    if modo == "demo":
        df = gerar_produtos_demo()
    else:
        with get_engine().connect() as conn:
            df = pd.read_sql_query(text(QUERIES_SKU[pais][0].read_text(encoding="utf-8")), conn)
    for c in ("largura", "comprimento", "espessura", "m2_un"):
        if c in df:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    df["cod_produto"] = df["cod_produto"].astype(str).str.strip()
    for c in ("bobina_ideal", "desc_bobina_ideal", "modelo"):
        df[c] = df[c].fillna("").astype(str).str.strip()
    return df


def carregar_produtos(pais: str = "BRASIL") -> tuple[pd.DataFrame | None, str | None]:
    """Cadastro dos produtos acabados (medidas e Bobina Ideal). Se não der para ler, (None, motivo)."""
    try:
        return _ler_produtos(_modo(), pais), None
    except Exception as e:
        return None, str(getattr(e, "orig", e)).strip().splitlines()[0][:300]


@st.cache_data(ttl=6 * 3600, max_entries=3)
def _ler_saidas_sku(modo: str, pais: str = "BRASIL") -> pd.DataFrame:
    if modo == "demo":
        df = gerar_saidas_sku_demo()
    else:
        with get_engine().connect() as conn:
            df = pd.read_sql_query(text(QUERIES_SKU[pais][1].read_text(encoding="utf-8")), conn)
    df["cod_produto"] = df["cod_produto"].astype(str).str.strip()
    for c in ("ano", "mes"):
        df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int64")
    df = df.dropna(subset=["ano", "mes"])
    df["qtde"] = pd.to_numeric(df["qtde"], errors="coerce").fillna(0.0)
    df["ultima_saida"] = pd.to_datetime(df["ultima_saida"], errors="coerce")
    return df


def carregar_saidas_sku(pais: str = "BRASIL") -> tuple[pd.DataFrame | None, str | None]:
    """Saídas por produto x cliente x mês. Se não der para ler, (None, motivo)."""
    try:
        return _ler_saidas_sku(_modo(), pais), None
    except Exception as e:
        return None, str(getattr(e, "orig", e)).strip().splitlines()[0][:300]


# ---------------------------------------------------------------- Gestão de estoque
@st.cache_data(ttl=6 * 3600, max_entries=3)
def _ler_estoque_fotos(modo: str, n_fotos: int) -> pd.DataFrame:
    if modo == "demo":
        df = gerar_estoque_fotos_demo()
        df = df[df["data_foto"].isin(sorted(df["data_foto"].unique())[-n_fotos:])]
    else:
        with get_engine().connect() as conn:
            df = pd.read_sql_query(text(QUERY_ESTOQUE_FOTO.read_text(encoding="utf-8")), conn,
                                   params={"n_fotos": int(n_fotos)})
    df["data_foto"] = pd.to_datetime(df["data_foto"])
    for c in ("ultima_entrada", "ultima_saida"):
        df[c] = pd.to_datetime(df[c], errors="coerce")
    for c in ("largura", "comprimento", "qtde", "m2", "cmc", "valor", "dias_sem_mov"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    for c in ("qtde_reservada", "valor_reservado"):
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0) if c in df else 0.0
    df["cod_produto"] = df["cod_produto"].astype(str).str.strip()
    for c in ("deposito", "produto", "origem", "familia", "tipo", "nacional_importado", "unidade", "lote"):
        df[c] = df[c].fillna("NÃO INFORMADO").astype(str).str.strip()
    return df


def carregar_estoque_fotos(n_fotos: int = 12) -> tuple[pd.DataFrame | None, str | None]:
    """Fotos do estoque por lote (CMC e dias sem movimentação), as n_fotos mais recentes.
    Se não der para ler, (None, motivo)."""
    try:
        return _ler_estoque_fotos(_modo(), int(n_fotos)), None
    except Exception as e:
        return None, str(getattr(e, "orig", e)).strip().splitlines()[0][:300]
