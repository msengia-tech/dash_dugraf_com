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


def ligar_clientes(cli: pd.DataFrame, vendas: pd.DataFrame) -> pd.DataFrame:
    """Põe o código do cliente do cadastro em cada venda. Usa o código que veio da carga;
    vendas sem código (carga antiga, SII) são ligadas pelo nome, quando o nome é único no cadastro."""
    if vendas is None or vendas.empty:
        return pd.DataFrame(columns=["cod_cliente", "cliente", "emissao", "nota_fiscal", "familia",
                                     "valor_brl", "valor_usd"])
    v = vendas.copy()
    v["cod_cliente"] = v["cod_cliente"].astype("string").str.strip().str.replace(r"\.0$", "", regex=True)
    nomes = cli.drop_duplicates("cliente", keep=False).set_index("cliente")["cod_cliente"]
    sem_cod = v["cod_cliente"].isna() | v["cod_cliente"].eq("")
    v.loc[sem_cod, "cod_cliente"] = v.loc[sem_cod, "cliente"].fillna("").str.strip().str.upper().map(nomes)
    v = v[v["cod_cliente"].notna()].copy()
    v["cod_cliente"] = v["cod_cliente"].astype(str)
    v["emissao"] = pd.to_datetime(v["emissao"])
    return v


def vendas_por_mes(vendas: pd.DataFrame, col_valor: str, ano: int) -> pd.DataFrame:
    """Uma linha por cod_cliente com as colunas Jan..Dez e Total do ano (vendas já ligadas)."""
    v = vendas[vendas["emissao"].dt.year == ano] if not vendas.empty else vendas
    if v.empty:
        return pd.DataFrame(columns=["cod_cliente", *MESES, "Total"])
    v = v.assign(mes=v["emissao"].dt.month)
    t = v.pivot_table(index="cod_cliente", columns="mes", values=col_valor, aggfunc="sum", fill_value=0.0)
    t = t.reindex(columns=range(1, 13), fill_value=0.0)
    t.columns = MESES
    t["Total"] = t.sum(axis=1)
    return t.reset_index()


def montar_carteira(cli: pd.DataFrame, vendas: pd.DataFrame, col_valor: str, ano: int) -> pd.DataFrame:
    """Tabela do relatório: cadastro + vendas mensais do ano, ordenada por vendedor e cliente
    (o ORDER BY MAX(AM), MAX(C) da planilha). `vendas` já passou por ligar_clientes."""
    meses = vendas_por_mes(vendas, col_valor, ano)
    t = cli.merge(meses, on="cod_cliente", how="left")
    t[[*MESES, "Total"]] = t[[*MESES, "Total"]].astype(float).fillna(0.0).round(2)
    return t.sort_values(["vendedor", "cliente"]).reset_index(drop=True)
