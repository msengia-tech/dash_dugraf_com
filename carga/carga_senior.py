"""
Carga das vendas do Senior (Oracle) para o banco do painel (PostgreSQL / Neon).

Roda no PC do Martinho, com o usuário dele do Oracle, 2x por dia (Agendador do Windows).
As senhas ficam no arquivo .env ao lado deste script, que nunca vai para o GitHub.

Uso:
    python carga_senior.py              -> relê os últimos DIAS_RELEITURA dias (padrão 60)
    python carga_senior.py --desde 2025-01-01   -> carga completa a partir de uma data
    python carga_senior.py --teste      -> só lê o Oracle e salva um CSV, sem gravar no banco
"""
import argparse
import datetime as dt
import logging
import os
import sys
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

PASTA = Path(__file__).resolve().parent
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.FileHandler(PASTA / "carga.log", encoding="utf-8"), logging.StreamHandler()],
)
log = logging.getLogger("carga")

COLUNAS_FATO = [
    "origem", "sistema_fonte", "chave_item", "filial", "nota_fiscal", "emissao",
    "cliente", "pais_cliente", "representante", "segmento", "familia", "tipo",
    "produto", "qtde", "unidade", "m2", "valor_brl", "valor_usd", "taxa_usd",
]
# O Senior também grava o código do cliente (para o Analítico de Carteira).
# SII e México não têm esse código: a coluna fica vazia nessas linhas.
COLUNAS_FATO_SENIOR = COLUNAS_FATO + ["cod_cliente"]


# ---------------------------------------------------------------- leitura
def _preparar_oracle():
    """
    Se existir uma pasta instantclient_* ao lado deste script (ou ORACLE_CLIENT_DIR no .env),
    usa o modo "thick" do Oracle. É obrigatório quando o servidor exige
    criptografia de rede (erro DPY-3001).
    """
    import oracledb

    pasta = os.environ.get("ORACLE_CLIENT_DIR", "").strip()
    if not pasta:
        achadas = sorted(PASTA.glob("instantclient_*"))
        pasta = str(achadas[-1]) if achadas else ""
    if pasta:
        oracledb.init_oracle_client(lib_dir=pasta)
        log.info("Oracle em modo thick (cliente em %s)", pasta)
    return oracledb


TABELAS_SENIOR = ["E140NFV", "E140IPV", "E001TNS", "E075PRO", "E012FAM",
                  "E083ORI", "E085CLI", "E026RAM", "E090REP", "E006PAI",
                  "E440NFC", "E440IPC", "E120PED", "E120IPD", "E031MOE", "E210EST",
                  "E210DLS", "E210MVP", "E075DER"]


def _conectar_oracle():
    oracledb = _preparar_oracle()
    conn = oracledb.connect(
        user=os.environ["ORACLE_USUARIO"],
        password=os.environ["ORACLE_SENHA"],
        dsn=os.environ["ORACLE_DSN"],
    )
    cur = conn.cursor()
    esquema = os.environ.get("ORACLE_ESQUEMA", "").strip().upper()
    if not esquema:
        # descobre sozinho em qual esquema estão as tabelas do Senior
        cur.execute("SELECT owner FROM all_tables WHERE table_name = 'E140NFV' ORDER BY owner")
        donos = [r[0] for r in cur.fetchall()]
        if donos:
            esquema = donos[0]
            log.info("Tabelas do Senior encontradas no esquema %s", esquema)
    if esquema:
        cur.execute(f'ALTER SESSION SET CURRENT_SCHEMA = "{esquema}"')
    return conn


def diagnostico() -> None:
    """Mostra quais tabelas do Senior o seu usuário consegue ler."""
    with _conectar_oracle() as conn:
        cur = conn.cursor()
        cur.execute("SELECT SYS_CONTEXT('USERENV','CURRENT_SCHEMA') FROM dual")
        log.info("Esquema em uso: %s", cur.fetchone()[0])
        for t in TABELAS_SENIOR:
            try:
                cur.execute(f"SELECT COUNT(*) FROM {t} WHERE ROWNUM <= 1")
                cur.fetchone()
                log.info("OK      %s", t)
            except Exception as e:
                cur.execute("SELECT owner FROM all_tables WHERE table_name = :t", t=t)
                donos = ", ".join(r[0] for r in cur.fetchall()) or "nenhum visível"
                log.info("FALHOU  %s  (%s)  esquemas com essa tabela: %s", t, str(e).splitlines()[0], donos)


def _consultar(conn, arquivo: str, **params) -> pd.DataFrame:
    cur = conn.cursor()
    cur.execute((PASTA / arquivo).read_text(encoding="utf-8"), **params)
    colunas = [c[0].lower() for c in cur.description]
    return pd.DataFrame(cur.fetchall(), columns=colunas)


def ler_clientes() -> pd.DataFrame | None:
    """Cadastro de clientes. Se falhar, a carga de vendas segue normalmente."""
    try:
        with _conectar_oracle() as conn:
            cli = _consultar(conn, "senior_clientes.sql")
        log.info("Senior: %s linhas de cadastro de clientes (cliente x filial)", len(cli))
        return cli
    except Exception:
        log.exception("Não consegui ler o cadastro de clientes; o Analítico de Carteira fica com a foto anterior")
        return None


def ler_estoque() -> pd.DataFrame | None:
    """Estoque disponível (aba Estoque por vendedor). Se falhar, a carga de vendas segue normalmente."""
    try:
        with _conectar_oracle() as conn:
            est = _consultar(conn, "senior_estoque.sql")
        log.info("Senior: %s linhas de estoque (produto x depósito); colunas de quantidade: %s",
                 len(est), ", ".join(c for c in est.columns if c.startswith("qtd")))
        return est
    except Exception:
        log.exception("Não consegui ler o estoque; a aba Estoque por vendedor fica com a foto anterior. "
                      "Rode: venv\\Scripts\\python carga_senior.py --colunas E210EST")
        return None


def ler_estoque_lote() -> pd.DataFrame | None:
    """Estoque por produto x depósito x lote com CMC e datas de movimento (aba Gestão de estoque).
    Tenta primeiro as datas por lote; se o E210MVP não tiver lote, usa as do produto no depósito.
    Se falhar, a carga de vendas segue normalmente."""
    erros = []
    for arquivo in ("senior_estoque_lote.sql", "senior_estoque_lote_sem_mov_lote.sql"):
        try:
            with _conectar_oracle() as conn:
                lotes = _consultar(conn, arquivo)
            log.info("Senior: %s linhas de estoque por lote (%s)", len(lotes), arquivo)
            return lotes
        except Exception as e:
            erros.append(f"{arquivo}: {str(e).splitlines()[0]}")
    log.error("Não consegui ler o estoque por lote; a aba Gestão de estoque fica sem a foto de hoje (%s). "
              "Rode: venv\\Scripts\\python carga_senior.py --colunas E210DLS,E210MVP,E075DER", " | ".join(erros))
    return None


HISTORICO_PEDIDOS_DESDE = dt.date(2020, 1, 1)


def ler_cliente_produto() -> pd.DataFrame | None:
    """Histórico de pedidos por cliente x produto x ano (aba Estoque por vendedor).
    Se falhar, a carga de vendas segue normalmente."""
    try:
        with _conectar_oracle() as conn:
            hist = _consultar(conn, "senior_cliente_produto.sql", data_ini=HISTORICO_PEDIDOS_DESDE)
        log.info("Senior: %s linhas de histórico cliente x produto x ano (pedidos desde %s)",
                 len(hist), HISTORICO_PEDIDOS_DESDE)
        return hist
    except Exception:
        log.exception("Não consegui ler o histórico de pedidos por cliente x produto; "
                      "a aba Estoque por vendedor fica com a foto anterior")
        return None


def _desde_saidas_sku() -> dt.date:
    """Saídas por SKU: de 1º de janeiro de 2 anos atrás até hoje (dá para comparar com o ano passado)."""
    return dt.date(dt.date.today().year - 2, 1, 1)


def ler_sku() -> tuple[pd.DataFrame | None, pd.DataFrame | None]:
    """Cadastro dos produtos acabados (com a Bobina Ideal) e saídas por produto x cliente x mês
    (aba Analítico de SKU). Se falhar, a carga de vendas segue normalmente."""
    try:
        with _conectar_oracle() as conn:
            produtos = _consultar(conn, "senior_produtos.sql")
            saidas = _consultar(conn, "senior_saidas_sku.sql", data_ini=_desde_saidas_sku())
        log.info("Senior: %s produtos acabados no cadastro; %s linhas de saída produto x cliente x mês desde %s",
                 len(produtos), len(saidas), _desde_saidas_sku())
        return produtos, saidas
    except Exception:
        log.exception("Não consegui ler produtos/saídas por SKU; a aba Analítico de SKU fica com a foto anterior. "
                      "Rode: venv\\Scripts\\python carga_senior.py --colunas E075PRO")
        return None, None


def ler_senior(data_ini: dt.date) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Vendas desde data_ini + TODAS as devoluções/estornos (são poucas e podem
    chegar meses depois da venda, por isso relemos todas a cada carga)."""
    with _conectar_oracle() as conn:
        vendas = _consultar(conn, "senior_vendas.sql", data_ini=data_ini)
        devol = _consultar(conn, "senior_devolucoes.sql")
        pedidos = _consultar(conn, "senior_pedidos.sql")
    log.info("Senior: %s itens de pedido em aberto", len(pedidos))
    log.info("Senior: %s itens de venda desde %s; %s itens de devolução/estorno",
             len(vendas), data_ini, len(devol))
    return vendas, devol, pedidos


def ler_ptax(data_ini: dt.date, data_fim: dt.date) -> pd.DataFrame:
    """PTAX venda diária do Banco Central (API pública Olinda)."""
    url = (
        "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
        "CotacaoDolarPeriodo(dataInicial=@dataInicial,dataFinalCotacao=@dataFinalCotacao)"
    )
    params = {
        "@dataInicial": f"'{(data_ini - dt.timedelta(days=10)):%m-%d-%Y}'",
        "@dataFinalCotacao": f"'{data_fim:%m-%d-%Y}'",
        "$format": "json",
        "$select": "cotacaoVenda,dataHoraCotacao",
    }
    r = requests.get(url, params=params, timeout=60)
    r.raise_for_status()
    t = pd.DataFrame(r.json()["value"])
    t["data"] = pd.to_datetime(t["dataHoraCotacao"]).dt.normalize()
    t = t.groupby("data", as_index=False)["cotacaoVenda"].last()
    return t.rename(columns={"cotacaoVenda": "usd_brl"})


# ---------------------------------------------------------------- transformação
def transformar(df: pd.DataFrame, ptax: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=COLUNAS_FATO_SENIOR)
    df = df.copy()
    df["emissao"] = pd.to_datetime(df["emissao"]).dt.normalize()
    for c in ("qtde", "valor_brl", "largura", "comprimento"):
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)

    # m²: se a unidade já é M2, a quantidade É o m²; senão largura x comprimento x qtde
    unidade = df["unidade"].fillna("").str.upper().str.replace("²", "2").str.strip()
    df["m2"] = (df["largura"] * df["comprimento"] * df["qtde"]).where(unidade != "M2", df["qtde"])

    # País: cliente do mercado externo (TipMer = E ou UF = EX) vira LATAM no painel
    externo = df["tipo_mercado"].fillna("").str.upper().eq("E") | df["uf"].fillna("").str.upper().eq("EX")
    df["pais_cliente"] = "BRASIL"
    nome_pais = df["nome_pais"].fillna(df["cod_pais"]).fillna("EXTERIOR").astype(str)
    df.loc[externo, "pais_cliente"] = nome_pais[externo]

    # Família (regra do m²) e tipo, iguais à planilha antiga:
    #   familia = 1ª palavra da origem do produto  (BLANQUETA PRODUZIDA -> BLANQUETA)
    #   tipo    = família do Senior sem " PROD", " PROD M2", " PROD UN"  (628 PROD -> 628)
    df["familia"] = df["origem_produto"].fillna("NÃO INFORMADO").astype(str).str.strip().str.split().str[0]
    df["tipo"] = (
        df["familia_senior"].fillna("NÃO INFORMADO").astype(str).str.strip()
        .str.replace(r"\s+PROD(\s+(M2|UN))?\s*$", "", regex=True)
    )

    # US$: PTAX venda do PRÓPRIO dia da emissão (decisão com o financeiro, 10/12/2026).
    # Sem PTAX no dia (fim de semana, feriado, ou hoje antes das ~13h): usa a última publicada.
    # A carga relê os últimos dias, então a NF da manhã ganha a PTAX do dia na carga da tarde.
    df = df.sort_values("emissao")
    df = pd.merge_asof(df, ptax.sort_values("data"), left_on="emissao", right_on="data",
                       direction="backward", allow_exact_matches=True)
    df["taxa_usd"] = df["usd_brl"]
    df["valor_usd"] = (df["valor_brl"] / df["taxa_usd"]).round(2)

    df["origem"] = "BRASIL"
    df["filial"] = "FILIAL " + df["cod_filial"].astype(str)
    df["nota_fiscal"] = df["cod_filial"].astype(str) + "-" + df["serie_nf"].astype(str).str.strip() + "-" + df["nro_nf"].astype(str)
    if "nro_entrada" in df.columns:  # devolução/estorno
        df["sistema_fonte"] = "SENIOR_DEV"
        df["chave_item"] = (
            df["cod_empresa"].astype(str) + "|" + df["fil_entrada"].astype(str) + "|"
            + df["cod_fornecedor"].astype(str) + "|" + df["serie_entrada"].astype(str).str.strip() + "|"
            + df["nro_entrada"].astype(str) + "|" + df["item_entrada"].astype(str)
        )
    else:
        df["sistema_fonte"] = "SENIOR"
        df["chave_item"] = (
            df["cod_empresa"].astype(str) + "|" + df["nota_fiscal"] + "|" + df["item"].astype(str)
        )
    df["emissao"] = df["emissao"].dt.date
    for c in ("cliente", "representante", "segmento", "familia", "tipo", "produto", "unidade"):
        df[c] = df[c].fillna("NÃO INFORMADO").astype(str).str.strip().str.upper()
    df["cod_cliente"] = _codigo(df["cod_cliente"]) if "cod_cliente" in df.columns else None
    return df[COLUNAS_FATO_SENIOR]


def _codigo(s: pd.Series) -> pd.Series:
    """Código numérico do Senior como texto, sem ".0" (1175.0 -> "1175")."""
    n = pd.to_numeric(s, errors="coerce")
    return n.map(lambda v: str(int(v)) if pd.notna(v) else None)


def _so_digitos(s: pd.Series, tamanho: int) -> pd.Series:
    n = pd.to_numeric(s, errors="coerce")
    return n.map(lambda v: str(int(v)).zfill(tamanho) if pd.notna(v) and v > 0 else "")


def _fmt_cnpj(s: pd.Series) -> pd.Series:
    """CgcCpf vem como número: 14 dígitos = CNPJ, até 11 = CPF."""
    def f(v):
        n = pd.to_numeric(v, errors="coerce")
        if pd.isna(n) or n <= 0:
            return ""
        d = str(int(n))
        if len(d) <= 11:
            d = d.zfill(11)
            return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}"
        d = d.zfill(14)
        return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"
    return s.map(f)


COLUNAS_CLIENTES = [
    "cod_cliente", "cliente", "razao_social", "cnpj", "vendedor", "segmento", "pais",
    "uf", "cidade", "bairro", "endereco", "complemento", "cep", "fone_1", "fone_2",
    "email", "situacao", "tipo_mercado",
]


def transformar_clientes(df: pd.DataFrame) -> pd.DataFrame:
    """Analítico de Carteira: um cliente por linha, igual à consulta da aba db_clientes:
    tira as linhas do representante 1 ("própria empresa") e junta as filiais do cliente
    pegando o maior valor de cada coluna (o MAX da planilha)."""
    if df.empty:
        return pd.DataFrame(columns=COLUNAS_CLIENTES)
    df = df.copy()
    df["cod_rep"] = pd.to_numeric(df["cod_rep"], errors="coerce")
    df = df[df["cod_rep"].ne(1)]  # K <> '1' (cliente sem representante fica)
    df["cod_cliente"] = _codigo(df["cod_cliente"])
    df = df[df["cod_cliente"].notna()]

    externo = df["tipo_mercado"].fillna("").str.upper().eq("E") | df["uf"].fillna("").str.upper().eq("EX")
    df["pais"] = "BRASIL"
    nome_pais = df["nome_pais"].fillna(df["cod_pais"]).fillna("EXTERIOR").astype(str)
    df.loc[externo, "pais"] = nome_pais[externo]
    df["cnpj"] = _fmt_cnpj(df["cnpj"])
    cep = _so_digitos(df["cep"], 8)
    df["cep"] = cep.where(cep.eq(""), cep.str[:5] + "-" + cep.str[5:])
    for c in COLUNAS_CLIENTES:
        if c not in ("cod_cliente",):
            df[c] = df[c].fillna("").astype(str).str.strip()
    for c in ("cliente", "vendedor", "segmento", "pais", "uf", "cidade"):
        df[c] = df[c].str.upper()
    # vazio perde do valor preenchido no MAX; só depois vira "NÃO INFORMADO"
    agg = df.groupby("cod_cliente", as_index=False)[COLUNAS_CLIENTES[1:]].max()
    for c in ("cliente", "vendedor", "segmento", "pais", "uf", "cidade"):
        agg[c] = agg[c].replace("", "NÃO INFORMADO")
    return agg[COLUNAS_CLIENTES]


COLUNAS_PEDIDOS = [
    "origem", "chave_item", "nro_pedido", "filial", "emissao_pedido", "data_entrega", "sit_pedido",
    "cod_cliente", "cod_produto", "cliente", "pais_cliente", "representante", "segmento", "familia", "tipo", "produto", "unidade",
    "moeda", "qtde", "qtde_aberta", "m2", "m2_aberto", "valor_brl", "valor_aberto_brl",
    "valor_usd", "valor_aberto_usd", "taxa_usd",
]


def transformar_pedidos(df: pd.DataFrame, ptax: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=COLUNAS_PEDIDOS)
    df = df.copy()
    for c in ("qtde", "qtde_aberta", "preco_unitario", "valor_item", "largura", "comprimento", "cotacao_pedido"):
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)
    unidade = df["unidade"].fillna("").str.upper().str.replace("²", "2").str.strip()
    area_un = (df["largura"] * df["comprimento"]).where(unidade != "M2", 1.0)
    df["m2"] = area_un * df["qtde"]
    df["m2_aberto"] = area_un * df["qtde_aberta"]

    externo = df["tipo_mercado"].fillna("").str.upper().eq("E") | df["uf"].fillna("").str.upper().eq("EX")
    df["pais_cliente"] = "BRASIL"
    nome_pais = df["nome_pais"].fillna(df["cod_pais"]).fillna("EXTERIOR").astype(str)
    df.loc[externo, "pais_cliente"] = nome_pais[externo]
    df["familia"] = df["origem_produto"].fillna("NÃO INFORMADO").astype(str).str.strip().str.split().str[0]
    df["tipo"] = (df["familia_senior"].fillna("NÃO INFORMADO").astype(str).str.strip()
                  .str.replace(r"\s+PROD(\s+(M2|UN))?\s*$", "", regex=True))

    # valor do item como está no pedido (VlrLiq), e a parte ainda não faturada
    proporcao = (df["qtde_aberta"] / df["qtde"]).where(df["qtde"] > 0, 0.0)
    df["valor_brl"] = df["valor_item"]
    df["valor_aberto_brl"] = (df["valor_item"] * proporcao).round(2)

    # US$: última PTAX publicada (a carteira é uma foto de hoje)
    taxa = float(ptax.sort_values("data")["usd_brl"].iloc[-1])
    df["taxa_usd"] = taxa
    df["valor_usd"] = (df["valor_brl"] / taxa).round(2)
    df["valor_aberto_usd"] = (df["valor_aberto_brl"] / taxa).round(2)

    df["origem"] = "BRASIL"
    df["filial"] = "FILIAL " + df["cod_filial"].astype(str)
    df["nro_pedido"] = df["cod_filial"].astype(str) + "-" + df["nro_pedido"].astype(str)
    df["chave_item"] = df["cod_empresa"].astype(str) + "|" + df["nro_pedido"] + "|" + df["item"].astype(str)
    for c in ("emissao_pedido", "data_entrega"):
        df[c] = pd.to_datetime(df[c], errors="coerce").dt.date
    for c in ("cliente", "representante", "segmento", "familia", "tipo", "produto", "unidade", "moeda"):
        df[c] = df[c].fillna("NÃO INFORMADO").astype(str).str.strip().str.upper()
    df["cod_cliente"] = _codigo(df["cod_cliente"]) if "cod_cliente" in df.columns else None
    df["cod_produto"] = df["cod_produto"].astype(str).str.strip() if "cod_produto" in df.columns else None
    return df[COLUNAS_PEDIDOS]


COLUNAS_ESTOQUE = [
    "cod_produto", "produto", "deposito", "cod_origem", "familia", "tipo", "unidade",
    "qtde_estoque", "qtde_reserva", "qtde_bloqueada", "disponivel",
]


COLUNAS_CLIENTE_PRODUTO = [
    "cod_cliente", "cliente", "cod_produto", "produto", "unidade", "familia", "representante",
    "pais_cliente", "ano", "pedidos", "qtde", "ultimo_pedido",
]


def transformar_cliente_produto(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=COLUNAS_CLIENTE_PRODUTO)
    df = df.copy()
    df["cod_cliente"] = _codigo(df["cod_cliente"])
    df = df[df["cod_cliente"].notna()]
    df["cod_produto"] = df["cod_produto"].astype(str).str.strip()
    df["familia"] = df["origem_produto"].fillna("NÃO INFORMADO").astype(str).str.strip().str.split().str[0]
    externo = df["tipo_mercado"].fillna("").str.upper().eq("E") | df["uf"].fillna("").str.upper().eq("EX")
    df["pais_cliente"] = "BRASIL"
    df.loc[externo, "pais_cliente"] = "EXTERIOR"
    for c in ("cliente", "produto", "unidade", "familia", "representante"):
        df[c] = df[c].fillna("NÃO INFORMADO").astype(str).str.strip().str.upper()
    df["ano"] = pd.to_numeric(df["ano"], errors="coerce").astype("Int64")
    df["pedidos"] = pd.to_numeric(df["pedidos"], errors="coerce").fillna(0).astype(int)
    df["qtde"] = pd.to_numeric(df["qtde"], errors="coerce").fillna(0.0)
    df["ultimo_pedido"] = pd.to_datetime(df["ultimo_pedido"], errors="coerce").dt.date
    return df[COLUNAS_CLIENTE_PRODUTO]


COLUNAS_PRODUTOS = [
    "cod_produto", "produto", "unidade", "cod_origem", "familia", "tipo", "modelo",
    "largura", "comprimento", "espessura", "bobina_ideal", "desc_bobina_ideal",
]


def _modelo(cod: pd.Series, tipo: pd.Series) -> pd.Series:
    """Modelo do produto, como na planilha: P000640054 -> 0064 (2º ao 5º dígito do código).
    Código fora desse padrão: usa a família do Senior sem " PROD" (628 PROD -> 628)."""
    m = cod.str.extract(r"^[A-Z]\d(\d{4})\d{4}$", expand=False)
    return m.fillna(tipo)


def transformar_produtos(df: pd.DataFrame) -> pd.DataFrame:
    """Um produto por linha: medidas (largura e fibra em metros), espessura e Bobina Ideal (CodRef)."""
    if df.empty:
        return pd.DataFrame(columns=COLUNAS_PRODUTOS)
    df = df.copy()

    def _col(nome: str) -> pd.Series:
        return df[nome] if nome in df.columns else pd.Series([None] * len(df), index=df.index)

    df["cod_produto"] = df["codpro"].astype(str).str.strip()
    df["produto"] = _col("despro").fillna("NÃO INFORMADO").astype(str).str.strip().str.upper()
    df["unidade"] = _col("unimed").fillna("").astype(str).str.strip().str.upper()
    df["cod_origem"] = _col("codori").fillna("").astype(str).str.strip()
    df["familia"] = (_col("origem_produto").astype("string").str.strip().str.split().str[0].str.upper()
                     .fillna("NÃO INFORMADO"))
    df["tipo"] = (_col("familia_senior").fillna("NÃO INFORMADO").astype(str).str.strip().str.upper()
                  .str.replace(r"\s+PROD(\s+(M2|UN))?\s*$", "", regex=True))
    df["modelo"] = _modelo(df["cod_produto"].str.upper(), df["tipo"])
    df["largura"] = pd.to_numeric(_col("larpro"), errors="coerce")
    df["comprimento"] = pd.to_numeric(_col("compro"), errors="coerce")
    # espessura em mm: campo AltPro do cadastro (se vier em metros, 0,00196, vira 1,96);
    # sem AltPro, usa a da descrição ("1.96MM")
    alt = pd.to_numeric(_col("altpro"), errors="coerce")
    alt = alt.where(alt > 0)
    alt = alt.where(alt >= 0.05, alt * 1000)
    da_descricao = pd.to_numeric(
        df["produto"].str.extract(r"(\d+[.,]\d+)\s*MM", expand=False).str.replace(",", "."), errors="coerce")
    df["espessura"] = alt.fillna(da_descricao)
    df["bobina_ideal"] = _col("codref").fillna("").astype(str).str.strip().str.upper()
    df["desc_bobina_ideal"] = _col("desc_bobina_ideal").fillna("").astype(str).str.strip().str.upper()
    return df.drop_duplicates("cod_produto")[COLUNAS_PRODUTOS]


COLUNAS_SAIDAS_SKU = ["cod_produto", "cod_cliente", "cliente", "segmento", "ano", "mes", "qtde", "nfs",
                      "ultima_saida"]


def transformar_saidas_sku(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=COLUNAS_SAIDAS_SKU)
    df = df.copy()
    df["cod_produto"] = df["cod_produto"].astype(str).str.strip()
    df["cod_cliente"] = _codigo(df["cod_cliente"])
    for c in ("cliente", "segmento"):
        df[c] = df[c].fillna("NÃO INFORMADO").astype(str).str.strip().str.upper()
    df["segmento"] = df["segmento"].replace({"NONE": "NÃO INFORMADO"})
    for c in ("ano", "mes"):
        df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int64")
    df["qtde"] = pd.to_numeric(df["qtde"], errors="coerce").fillna(0.0)
    df["nfs"] = pd.to_numeric(df["nfs"], errors="coerce").fillna(0).astype(int)
    df["ultima_saida"] = pd.to_datetime(df["ultima_saida"], errors="coerce").dt.date
    return df[COLUNAS_SAIDAS_SKU]


def transformar_estoque(df: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por produto e depósito. Disponível para faturar = estoque - reserva - bloqueio
    (critério do F211; a reserva é a dos pedidos já separados). Derivações do produto são somadas."""
    if df.empty:
        return pd.DataFrame(columns=COLUNAS_ESTOQUE)
    df = df.copy()

    def _qtd(col: str) -> pd.Series:
        return pd.to_numeric(df[col], errors="coerce").fillna(0.0) if col in df.columns else 0.0

    df["qtde_estoque"] = _qtd("qtdest")
    df["qtde_reserva"] = _qtd("qtdres")
    df["qtde_bloqueada"] = _qtd("qtdblo")
    df["cod_produto"] = df["codpro"].astype(str).str.strip()
    df["deposito"] = df["coddep"].astype(str).str.strip()
    df["cod_origem"] = df["cod_origem"].astype(str).str.strip()
    df["familia"] = df["origem_produto"].fillna("NÃO INFORMADO").astype(str).str.strip().str.split().str[0]
    df["tipo"] = (df["familia_senior"].fillna("NÃO INFORMADO").astype(str).str.strip()
                  .str.replace(r"\s+PROD(\s+(M2|UN))?\s*$", "", regex=True))
    for c in ("produto", "familia", "tipo", "unidade"):
        df[c] = df[c].fillna("NÃO INFORMADO").astype(str).str.strip().str.upper()
    chave = ["cod_produto", "deposito"]
    agg = df.groupby(chave, as_index=False).agg(
        produto=("produto", "first"), cod_origem=("cod_origem", "first"), familia=("familia", "first"),
        tipo=("tipo", "first"), unidade=("unidade", "first"), qtde_estoque=("qtde_estoque", "sum"),
        qtde_reserva=("qtde_reserva", "sum"), qtde_bloqueada=("qtde_bloqueada", "sum"),
    )
    agg["disponivel"] = (agg["qtde_estoque"] - agg["qtde_reserva"] - agg["qtde_bloqueada"]).round(4)
    return agg[COLUNAS_ESTOQUE]


COLUNAS_ESTOQUE_FOTO = [
    "data_foto", "deposito", "cod_produto", "produto", "cod_origem", "origem", "familia", "tipo",
    "nacional_importado", "unidade", "lote", "largura", "comprimento", "qtde", "m2", "cmc", "valor",
    "ultima_entrada", "ultima_saida", "dias_sem_mov", "qtde_reservada", "valor_reservado",
]


def _reserva_por_lote(df: pd.DataFrame) -> pd.Series:
    """Quantidade reservada (pedido já separado) de cada lote. Usa a reserva do próprio lote quando o
    E210DLS tem; senão distribui a reserva do produto no depósito (E210EST) pelos lotes mais antigos
    primeiro, como numa separação FIFO."""
    qtd = pd.to_numeric(df["qtdest"], errors="coerce").fillna(0.0)
    if "qtdres" in df.columns and pd.to_numeric(df["qtdres"], errors="coerce").fillna(0).sum() > 0:
        return pd.concat([pd.to_numeric(df["qtdres"], errors="coerce").fillna(0.0), qtd], axis=1).min(axis=1)
    res_dep = pd.to_numeric(df.get("qtd_res_deposito"), errors="coerce") if "qtd_res_deposito" in df else None
    if res_dep is None or res_dep.fillna(0).sum() <= 0:
        return pd.Series(0.0, index=df.index)
    aux = pd.DataFrame({"qtd": qtd, "res": res_dep.fillna(0.0), "ent": pd.to_datetime(df.get("ultima_entrada"),
                                                                                         errors="coerce")})
    aux["k"] = (df["codpro"].astype(str) + "|" + df.get("codder", pd.Series("", index=df.index)).astype(str)
                + "|" + df["coddep"].astype(str))
    aux = aux.sort_values(["k", "ent"], na_position="first")
    antes = aux.groupby("k")["qtd"].cumsum() - aux["qtd"]  # quanto os lotes mais antigos já cobrem
    aux["reservada"] = (aux["res"] - antes).clip(lower=0).combine(aux["qtd"], min)
    return aux["reservada"].reindex(df.index).fillna(0.0)


def transformar_estoque_lote(df: pd.DataFrame, data_foto: dt.date) -> pd.DataFrame:
    """Foto do estoque do dia, uma linha por depósito x produto x lote (derivações somadas).
    Valor = quantidade x CMC. Dias sem movimentação = data da foto - a mais recente entre a última
    entrada e a última saída do lote (como a coluna "Dias sem Movimentação" da planilha)."""
    if df.empty:
        return pd.DataFrame(columns=COLUNAS_ESTOQUE_FOTO)
    df = df.copy()

    def _col(nome: str) -> pd.Series:
        return df[nome] if nome in df.columns else pd.Series([None] * len(df), index=df.index)

    df["cod_produto"] = df["codpro"].astype(str).str.strip()
    df["deposito"] = _col("coddep").fillna("").astype(str).str.strip()
    df["lote"] = _col("codlot").fillna("").astype(str).str.strip()
    df["qtde"] = pd.to_numeric(_col("qtdest"), errors="coerce").fillna(0.0)
    df["qtde_reservada"] = _reserva_por_lote(df.assign(qtdest=df["qtde"]))
    df["cmc"] = pd.to_numeric(_col("cmc"), errors="coerce")
    for c in ("ultima_entrada", "ultima_saida"):
        df[c] = pd.to_datetime(_col(c), errors="coerce")
    df["origem"] = _col("origem_produto").fillna("NÃO INFORMADO").astype(str).str.strip().str.upper()
    df["familia"] = df["origem"].str.split().str[0]
    df["tipo"] = (_col("familia_senior").fillna("NÃO INFORMADO").astype(str).str.strip().str.upper()
                  .str.replace(r"\s+PROD(\s+(M2|UN))?\s*$", "", regex=True))
    # origem fiscal como na planilha: 0 e 500 nacional, 100 e 200 importado
    cod_str = _col("cod_str").fillna("").astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
    df["nacional_importado"] = cod_str.map({"0": "NACIONAL", "500": "NACIONAL",
                                            "100": "IMPORTADO", "200": "IMPORTADO"}).fillna("AJUSTAR CADASTRO")
    for c in ("produto", "unidade"):
        df[c] = _col(c).fillna("NÃO INFORMADO").astype(str).str.strip().str.upper()
    df["cod_origem"] = _col("cod_origem").fillna("").astype(str).str.strip()
    df["largura"] = pd.to_numeric(_col("largura"), errors="coerce")
    df["comprimento"] = pd.to_numeric(_col("comprimento"), errors="coerce")
    chave = ["deposito", "cod_produto", "lote"]
    agg = df.groupby(chave, as_index=False).agg(
        produto=("produto", "first"), cod_origem=("cod_origem", "first"), origem=("origem", "first"),
        familia=("familia", "first"), tipo=("tipo", "first"), nacional_importado=("nacional_importado", "first"),
        unidade=("unidade", "first"), largura=("largura", "first"), comprimento=("comprimento", "first"),
        qtde=("qtde", "sum"), qtde_reservada=("qtde_reservada", "sum"), cmc=("cmc", "max"), ultima_entrada=("ultima_entrada", "max"),
        ultima_saida=("ultima_saida", "max"),
    )
    agg = agg[agg["qtde"] > 0]
    agg["valor"] = (agg["qtde"] * agg["cmc"].fillna(0.0)).round(2)
    agg["valor_reservado"] = (agg["qtde_reservada"] * agg["cmc"].fillna(0.0)).round(2)
    # m² como na planilha: M2 é a própria quantidade; FL/PC/UN com largura e fibra = larg x fibra x qtde
    area = agg["largura"] * agg["comprimento"]
    agg["m2"] = None
    agg.loc[agg["unidade"].eq("M2"), "m2"] = agg["qtde"]
    por_peca = agg["unidade"].isin(["FL", "PC", "UN"]) & (area > 0)
    agg.loc[por_peca, "m2"] = (area * agg["qtde"])[por_peca]
    agg["m2"] = pd.to_numeric(agg["m2"], errors="coerce")
    ultimo = agg[["ultima_entrada", "ultima_saida"]].max(axis=1)
    agg["dias_sem_mov"] = (pd.Timestamp(data_foto) - ultimo).dt.days.astype("Int64")
    agg["data_foto"] = data_foto
    for c in ("ultima_entrada", "ultima_saida"):
        agg[c] = agg[c].dt.date
    return agg[COLUNAS_ESTOQUE_FOTO]


# ---------------------------------------------------------------- gravação
CRIAR_CLIENTES = """
ALTER TABLE fato_vendas ADD COLUMN IF NOT EXISTS cod_cliente text;
CREATE OR REPLACE VIEW vw_vendas_painel AS
SELECT origem, filial, nota_fiscal, emissao, cliente, pais_cliente, representante,
       segmento, familia, tipo, produto, qtde, unidade, m2, valor_usd, valor_brl, cod_cliente
FROM fato_vendas;
CREATE TABLE IF NOT EXISTS dim_cliente (
    cod_cliente text PRIMARY KEY, cliente text, razao_social text, cnpj text,
    vendedor text, segmento text, pais text, uf text, cidade text, bairro text,
    endereco text, complemento text, cep text, fone_1 text, fone_2 text, email text,
    situacao text, tipo_mercado text, carregado_em timestamptz DEFAULT now()
);
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'painel_leitura') THEN
    GRANT SELECT ON dim_cliente, vw_vendas_painel TO painel_leitura;
  END IF;
END $$;
"""

CRIAR_FATO_PEDIDOS = """
CREATE TABLE IF NOT EXISTS fato_pedidos (
    origem text NOT NULL, chave_item text PRIMARY KEY, nro_pedido text, filial text,
    emissao_pedido date, data_entrega date, sit_pedido integer,
    cliente text, pais_cliente text, representante text, segmento text,
    familia text, tipo text, produto text, unidade text, moeda text,
    qtde numeric, qtde_aberta numeric, m2 numeric, m2_aberto numeric,
    valor_brl numeric, valor_aberto_brl numeric, valor_usd numeric, valor_aberto_usd numeric,
    taxa_usd numeric, carregado_em timestamptz DEFAULT now()
);
ALTER TABLE fato_pedidos ADD COLUMN IF NOT EXISTS cod_cliente text;
ALTER TABLE fato_pedidos ADD COLUMN IF NOT EXISTS cod_produto text;
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'painel_leitura') THEN
    GRANT SELECT ON fato_pedidos TO painel_leitura;
  END IF;
END $$;
"""

CRIAR_FATO_ESTOQUE = """
CREATE TABLE IF NOT EXISTS fato_estoque (
    cod_produto text NOT NULL, produto text, deposito text NOT NULL, cod_origem text,
    familia text, tipo text, unidade text, qtde_estoque numeric, qtde_reserva numeric,
    qtde_bloqueada numeric, disponivel numeric, carregado_em timestamptz DEFAULT now(),
    PRIMARY KEY (cod_produto, deposito)
);
CREATE TABLE IF NOT EXISTS fato_cliente_produto (
    cod_cliente text, cliente text, cod_produto text, produto text, unidade text, familia text,
    representante text, pais_cliente text, ano integer, pedidos integer, qtde numeric,
    ultimo_pedido date, carregado_em timestamptz DEFAULT now()
);
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'painel_leitura') THEN
    GRANT SELECT ON fato_estoque, fato_cliente_produto TO painel_leitura;
  END IF;
END $$;
"""

CRIAR_SKU = """
CREATE TABLE IF NOT EXISTS dim_produto (
    cod_produto text PRIMARY KEY, produto text, unidade text, cod_origem text, familia text, tipo text,
    modelo text, largura numeric, comprimento numeric, espessura numeric, bobina_ideal text,
    desc_bobina_ideal text, carregado_em timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS fato_saida_sku (
    cod_produto text, cod_cliente text, cliente text, segmento text, ano integer, mes integer,
    qtde numeric, nfs integer, ultima_saida date, carregado_em timestamptz DEFAULT now()
);
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'painel_leitura') THEN
    GRANT SELECT ON dim_produto, fato_saida_sku TO painel_leitura;
  END IF;
END $$;
"""


# Gestão de estoque: uma foto por dia. Depois de 60 dias fica só a última foto de cada semana.
CRIAR_ESTOQUE_FOTO = """
CREATE TABLE IF NOT EXISTS fato_estoque_foto (
    data_foto date NOT NULL, deposito text, cod_produto text NOT NULL, produto text, cod_origem text,
    origem text, familia text, tipo text, nacional_importado text, unidade text, lote text,
    largura numeric, comprimento numeric, qtde numeric, m2 numeric, cmc numeric, valor numeric,
    ultima_entrada date, ultima_saida date, dias_sem_mov integer, fonte text DEFAULT 'SENIOR',
    carregado_em timestamptz DEFAULT now()
);
ALTER TABLE fato_estoque_foto ADD COLUMN IF NOT EXISTS qtde_reservada numeric;
ALTER TABLE fato_estoque_foto ADD COLUMN IF NOT EXISTS valor_reservado numeric;
CREATE INDEX IF NOT EXISTS ix_fato_estoque_foto_data ON fato_estoque_foto (data_foto);
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'painel_leitura') THEN
    GRANT SELECT ON fato_estoque_foto TO painel_leitura;
  END IF;
END $$;
"""

LIMPAR_FOTOS_ANTIGAS = """
DELETE FROM fato_estoque_foto f
WHERE f.data_foto < CURRENT_DATE - 60
  AND f.data_foto <> (SELECT max(g.data_foto) FROM fato_estoque_foto g
                      WHERE date_trunc('week', g.data_foto) = date_trunc('week', f.data_foto))
"""

def gravar(fato: pd.DataFrame, devol: pd.DataFrame, pedidos: pd.DataFrame, ptax: pd.DataFrame,
           data_ini: dt.date, inicio: dt.datetime, clientes: pd.DataFrame | None = None,
           estoque: pd.DataFrame | None = None, cliente_produto: pd.DataFrame | None = None,
           produtos: pd.DataFrame | None = None, saidas_sku: pd.DataFrame | None = None,
           estoque_foto: pd.DataFrame | None = None) -> None:
    from sqlalchemy import create_engine, text

    url = os.environ["PAINEL_URL"].strip().strip("'\"")
    # usa o driver psycopg2 (instalado); a versão nova do SQLAlchemy procuraria o "psycopg"
    for prefixo in ("postgresql://", "postgres://"):
        if url.startswith(prefixo):
            url = "postgresql+psycopg2://" + url[len(prefixo):]
    engine = create_engine(url, pool_pre_ping=True)
    with engine.begin() as conn:  # tudo numa transação: ou grava tudo, ou nada
        conn.execute(text(CRIAR_CLIENTES))  # cod_cliente nas vendas + cadastro de clientes
        conn.execute(
            text("DELETE FROM fato_vendas WHERE sistema_fonte = 'SENIOR' AND emissao >= :d"),
            {"d": data_ini},
        )
        fato.to_sql("fato_vendas", conn, if_exists="append", index=False, method="multi", chunksize=2000)

        conn.execute(text("DELETE FROM fato_vendas WHERE sistema_fonte = 'SENIOR_DEV'"))
        devol.to_sql("fato_vendas", conn, if_exists="append", index=False, method="multi", chunksize=2000)

        # carteira de pedidos: foto do momento, troca inteira a cada carga
        conn.execute(text(CRIAR_FATO_PEDIDOS))
        conn.execute(text("DELETE FROM fato_pedidos WHERE origem = 'BRASIL'"))
        pedidos.to_sql("fato_pedidos", conn, if_exists="append", index=False, method="multi", chunksize=2000)

        # cadastro de clientes: foto do momento (só troca se a leitura deu certo)
        if clientes is not None and len(clientes):
            conn.execute(text("DELETE FROM dim_cliente"))
            clientes.to_sql("dim_cliente", conn, if_exists="append", index=False, method="multi", chunksize=2000)

        # estoque: foto do momento (só troca se a leitura deu certo)
        if estoque is not None:
            conn.execute(text(CRIAR_FATO_ESTOQUE))
            conn.execute(text("DELETE FROM fato_estoque"))
            estoque.to_sql("fato_estoque", conn, if_exists="append", index=False, method="multi", chunksize=2000)
        if cliente_produto is not None and len(cliente_produto):
            conn.execute(text(CRIAR_FATO_ESTOQUE))
            conn.execute(text("DELETE FROM fato_cliente_produto"))
            cliente_produto.to_sql("fato_cliente_produto", conn, if_exists="append", index=False,
                                   method="multi", chunksize=2000)

        # Analítico de SKU: cadastro dos produtos e saídas por mês (fotos; só troca se a leitura deu certo)
        if produtos is not None and len(produtos):
            conn.execute(text(CRIAR_SKU))
            conn.execute(text("DELETE FROM dim_produto"))
            produtos.to_sql("dim_produto", conn, if_exists="append", index=False, method="multi", chunksize=2000)
        if saidas_sku is not None and len(saidas_sku):
            conn.execute(text(CRIAR_SKU))
            conn.execute(text("DELETE FROM fato_saida_sku"))
            saidas_sku.to_sql("fato_saida_sku", conn, if_exists="append", index=False, method="multi",
                              chunksize=2000)

        # Gestão de estoque: foto do dia (troca a de hoje, guarda as anteriores)
        if estoque_foto is not None and len(estoque_foto):
            conn.execute(text(CRIAR_ESTOQUE_FOTO))
            conn.execute(text("DELETE FROM fato_estoque_foto WHERE data_foto = :d"),
                         {"d": estoque_foto["data_foto"].iloc[0]})
            estoque_foto.to_sql("fato_estoque_foto", conn, if_exists="append", index=False, method="multi",
                                chunksize=2000)
            conn.execute(text(LIMPAR_FOTOS_ANTIGAS))

        conn.execute(text("DELETE FROM taxa_cambio WHERE data >= :d"), {"d": ptax["data"].min().date()})
        ptax.assign(data=ptax["data"].dt.date).to_sql("taxa_cambio", conn, if_exists="append", index=False)

        conn.execute(
            text("INSERT INTO log_carga (fonte, data_ini, linhas, inicio) VALUES ('SENIOR', :d, :n, :i)"),
            {"d": data_ini, "n": len(fato), "i": inicio},
        )
    log.info("Banco do painel: %s itens de venda (desde %s) e %s de devolução gravados",
             len(fato), data_ini, len(devol))


def main() -> int:
    load_dotenv(PASTA / ".env")
    p = argparse.ArgumentParser()
    p.add_argument("--desde", help="data inicial AAAA-MM-DD (carga completa)")
    p.add_argument("--teste", action="store_true", help="não grava no banco; salva CSV")
    p.add_argument("--diagnostico", action="store_true", help="só mostra quais tabelas o usuário enxerga")
    p.add_argument("--colunas", help="lista as colunas de uma tabela do Senior (ex.: E440IPC)")
    a = p.parse_args()

    if a.colunas:
        with _conectar_oracle() as conn:
            cur = conn.cursor()
            for tabela in [t.strip().upper() for t in a.colunas.split(",") if t.strip()]:
                cur.execute(
                    "SELECT column_name FROM all_tab_columns WHERE table_name = :t "
                    "AND owner = SYS_CONTEXT('USERENV','CURRENT_SCHEMA') ORDER BY column_id",
                    t=tabela,
                )
                nomes = [r[0] for r in cur.fetchall()]
                saida = PASTA / f"colunas_{tabela}.txt"
                saida.write_text("\n".join(nomes), encoding="utf-8")
                print(f"\n{tabela}: " + ", ".join(nomes))
                log.info("%s colunas de %s salvas em %s", len(nomes), tabela, saida)
        return 0

    if a.diagnostico:
        try:
            diagnostico()
            return 0
        except Exception:
            log.exception("O diagnóstico falhou")
            return 1

    inicio = dt.datetime.now(dt.timezone.utc)
    hoje = dt.date.today()
    if a.desde:
        data_ini = dt.date.fromisoformat(a.desde)
    else:
        data_ini = hoje - dt.timedelta(days=int(os.environ.get("DIAS_RELEITURA", 60)))

    try:
        vendas, devol_bruto, pedidos_bruto = ler_senior(data_ini)
        ini_ptax = min([data_ini] + ([pd.to_datetime(devol_bruto["emissao"]).min().date()] if len(devol_bruto) else []))
        ptax = ler_ptax(ini_ptax, hoje)
        fato = transformar(vendas, ptax)
        devol = transformar(devol_bruto, ptax)
        pedidos = transformar_pedidos(pedidos_bruto, ptax)
        cli_bruto = ler_clientes()
        clientes = transformar_clientes(cli_bruto) if cli_bruto is not None else None
        est_bruto = ler_estoque()
        estoque = transformar_estoque(est_bruto) if est_bruto is not None else None
        cp_bruto = ler_cliente_produto()
        cliente_produto = transformar_cliente_produto(cp_bruto) if cp_bruto is not None else None
        pro_bruto, sai_bruto = ler_sku()
        produtos = transformar_produtos(pro_bruto) if pro_bruto is not None else None
        saidas_sku = transformar_saidas_sku(sai_bruto) if sai_bruto is not None else None
        lote_bruto = ler_estoque_lote()
        estoque_foto = transformar_estoque_lote(lote_bruto, hoje) if lote_bruto is not None else None
        if a.teste:
            if estoque_foto is not None:
                saida_ef = PASTA / f"teste_estoque_lote_{hoje:%Y%m%d}.csv"
                estoque_foto.to_csv(saida_ef, index=False, sep=";", decimal=",", encoding="utf-8-sig")
                log.info("TESTE: %s lotes em estoque (R$ %.2f a CMC) salvos em %s", len(estoque_foto),
                         estoque_foto["valor"].sum(), saida_ef)
            if produtos is not None:
                saida_pr = PASTA / f"teste_produtos_{hoje:%Y%m%d}.csv"
                produtos.to_csv(saida_pr, index=False, sep=";", decimal=",", encoding="utf-8-sig")
                log.info("TESTE: %s produtos (com Bobina Ideal) salvos em %s", len(produtos), saida_pr)
            if saidas_sku is not None:
                saida_s = PASTA / f"teste_saidas_sku_{hoje:%Y%m%d}.csv"
                saidas_sku.to_csv(saida_s, index=False, sep=";", decimal=",", encoding="utf-8-sig")
                log.info("TESTE: %s linhas de saída por SKU salvas em %s", len(saidas_sku), saida_s)
            if cliente_produto is not None:
                saida_cp = PASTA / f"teste_cliente_produto_{hoje:%Y%m%d}.csv"
                cliente_produto.to_csv(saida_cp, index=False, sep=";", decimal=",", encoding="utf-8-sig")
                log.info("TESTE: %s linhas cliente x produto x ano salvas em %s", len(cliente_produto), saida_cp)
            if estoque is not None:
                saida_e = PASTA / f"teste_estoque_{hoje:%Y%m%d}.csv"
                estoque.to_csv(saida_e, index=False, sep=";", decimal=",", encoding="utf-8-sig")
                log.info("TESTE: %s linhas de estoque salvas em %s", len(estoque), saida_e)
            saida_p = PASTA / f"teste_pedidos_{hoje:%Y%m%d}.csv"
            pd.concat([pedidos_bruto.reset_index(drop=True),
                       pedidos[["valor_aberto_brl", "familia", "tipo", "pais_cliente"]].add_suffix("_calc").reset_index(drop=True)],
                      axis=1).to_csv(saida_p, index=False, sep=";", decimal=",", encoding="utf-8-sig")
            log.info("TESTE: %s itens de pedido salvos em %s", len(pedidos), saida_p)
            saida = PASTA / f"teste_carga_{hoje:%Y%m%d}.csv"
            pd.concat([fato, devol]).to_csv(saida, index=False, sep=";", decimal=",", encoding="utf-8-sig")
            log.info("TESTE: %s vendas + %s devoluções salvas em %s (nada foi gravado no banco)",
                     len(fato), len(devol), saida)
            if clientes is not None:
                saida_c = PASTA / f"teste_clientes_{hoje:%Y%m%d}.csv"
                clientes.to_csv(saida_c, index=False, sep=";", encoding="utf-8-sig")
                log.info("TESTE: %s clientes salvos em %s", len(clientes), saida_c)
        else:
            gravar(fato, devol, pedidos, ptax, data_ini, inicio, clientes, estoque, cliente_produto,
                   produtos, saidas_sku, estoque_foto)
        return 0
    except Exception:
        log.exception("A carga falhou")
        return 1


if __name__ == "__main__":
    sys.exit(main())
