# transforms/carteira.py
# Analítico de Carteira: cadastro de clientes + vendas do ano, mês a mês.
import pandas as pd

from data.padronizacao import SEGMENTO, definir_visao

MESES = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]

# Rótulo na tela/PDF -> coluna do cadastro (ordem da planilha "Relatório Analítico de Carteira")
COLUNAS_CADASTRO = {
    "Cod Cliente": "cod_cliente",
    "Cliente": "cliente",
    "CNPJ": "cnpj",
    "Vendedor": "vendedor",
    "Segmento": "segmento",
    "País": "pais",
    "Estado": "uf",
    "Cidade": "cidade",
    "Bairro": "bairro",
    "Endereço": "endereco",
    "Complemento": "complemento",
    "CEP": "cep",
    "Fone 1": "fone_1",
    "Fone 2": "fone_2",
    "E-mail": "email",
}

REGIAO_UF = {
    "AC": "NORTE", "AP": "NORTE", "AM": "NORTE", "PA": "NORTE", "RO": "NORTE", "RR": "NORTE", "TO": "NORTE",
    "AL": "NORDESTE", "BA": "NORDESTE", "CE": "NORDESTE", "MA": "NORDESTE", "PB": "NORDESTE",
    "PE": "NORDESTE", "PI": "NORDESTE", "RN": "NORDESTE", "SE": "NORDESTE",
    "DF": "CENTRO-OESTE", "GO": "CENTRO-OESTE", "MT": "CENTRO-OESTE", "MS": "CENTRO-OESTE",
    "ES": "SUDESTE", "MG": "SUDESTE", "RJ": "SUDESTE", "SP": "SUDESTE",
    "PR": "SUL", "RS": "SUL", "SC": "SUL",
}


def preparar_clientes(cli: pd.DataFrame) -> pd.DataFrame:
    cli = cli.copy()
    for c in COLUNAS_CADASTRO.values():
        if c not in cli.columns:
            cli[c] = ""
        cli[c] = cli[c].fillna("").astype(str).str.strip()
    for c in ("cliente", "vendedor", "segmento", "pais", "uf", "cidade"):
        cli[c] = cli[c].str.upper().replace("", "NÃO INFORMADO")
    cli["segmento"] = cli["segmento"].replace(SEGMENTO)
    cli["regiao"] = cli["uf"].map(REGIAO_UF).fillna("EXTERIOR")
    cli.loc[cli["pais"].ne("BRASIL") & cli["uf"].isin(["EX", "NÃO INFORMADO"]), "regiao"] = "EXTERIOR"
    # visão (controle de acesso): cliente de fora do Brasil = LATAM
    cli["visao"] = definir_visao(cli.assign(origem="BRASIL", pais_cliente=cli["pais"]))
    return cli


def vendas_por_mes(cli: pd.DataFrame, vendas: pd.DataFrame, col_valor: str) -> pd.DataFrame:
    """Uma linha por cod_cliente com as colunas Jan..Dez e Total.
    Usa o código do cliente; vendas sem código (carga antiga, SII) são ligadas pelo nome,
    quando o nome é único no cadastro."""
    vazio = pd.DataFrame(columns=["cod_cliente", *MESES, "Total"])
    if vendas is None or vendas.empty:
        return vazio
    v = vendas.copy()
    v["cod_cliente"] = v["cod_cliente"].astype("string").str.strip().str.replace(r"\.0$", "", regex=True)
    nomes = cli.drop_duplicates("cliente", keep=False).set_index("cliente")["cod_cliente"]
    sem_cod = v["cod_cliente"].isna() | v["cod_cliente"].eq("")
    v.loc[sem_cod, "cod_cliente"] = v.loc[sem_cod, "cliente"].fillna("").str.strip().str.upper().map(nomes)
    v = v[v["cod_cliente"].notna()]
    if v.empty:
        return vazio
    v["mes"] = pd.to_datetime(v["emissao"]).dt.month
    t = v.pivot_table(index="cod_cliente", columns="mes", values=col_valor, aggfunc="sum", fill_value=0.0)
    t = t.reindex(columns=range(1, 13), fill_value=0.0)
    t.columns = MESES
    t["Total"] = t.sum(axis=1)
    return t.reset_index()


def montar_carteira(cli: pd.DataFrame, vendas: pd.DataFrame, col_valor: str) -> pd.DataFrame:
    """Tabela do relatório: cadastro + vendas mensais, ordenada por vendedor e cliente
    (o ORDER BY MAX(AM), MAX(C) da planilha)."""
    meses = vendas_por_mes(cli, vendas, col_valor)
    t = cli.merge(meses, on="cod_cliente", how="left")
    t[[*MESES, "Total"]] = t[[*MESES, "Total"]].astype(float).fillna(0.0).round(2)
    return t.sort_values(["vendedor", "cliente"]).reset_index(drop=True)
