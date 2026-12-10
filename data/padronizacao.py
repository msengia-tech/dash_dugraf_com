# data/padronizacao.py
# "De-para" para que Brasil e México usem os mesmos nomes.
# Veio do painel antigo (kpi-dugraf). No banco novo isso vira uma tabela.
import pandas as pd

SEGMENTO = {
    "NONE": "NÃO INFORMADO",
    "OFFSET REVENDA": "REVENDA",
}

TIPO = {
    "BCB ADVANCED 1.96": "BCB ADVANCED",
    "BCB ADVANCED V4": "BCB ADVANCED",
    "DURADOT UV PRO III": "UV PRO III",
}

# Filiais do Brasil (Senior e SII usam o mesmo número)
FILIAL_BRASIL = {
    "FILIAL 1": "FILIAL 1 - SC",
    "FILIAL 2": "FILIAL 2 - SP",
    "FILIAL 3": "FILIAL 3 - MG",
}

FAMILIA = {
    "MANTILLA": "BLANQUETA",
    "PLACA": "CHAPA",
}


def padronizar(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for col in ("origem", "pais_cliente", "filial", "cliente", "representante", "segmento", "familia", "tipo", "produto"):
        if col in df.columns:
            df[col] = df[col].fillna("NÃO INFORMADO").astype(str).str.strip().str.upper()
    if "segmento" in df.columns:
        df["segmento"] = df["segmento"].replace(SEGMENTO)
    if "tipo" in df.columns:
        df["tipo"] = df["tipo"].replace(TIPO)
    if "familia" in df.columns:
        df["familia"] = df["familia"].replace(FAMILIA)
    if "filial" in df.columns and "origem" in df.columns:
        br = df["origem"] == "BRASIL"
        df.loc[br, "filial"] = df.loc[br, "filial"].replace(FILIAL_BRASIL)
    df["visao"] = definir_visao(df)
    return df


PAISES_BRASIL = {"BRASIL", "BR", "BRA", "NÃO INFORMADO"}


def definir_visao(df: pd.DataFrame) -> pd.Series:
    """
    Visão de negócio, usada nos filtros e no controle de acesso:
      BRASIL = faturado pelo Brasil para cliente no Brasil
      LATAM  = faturado pelo Brasil para cliente de fora do país
      MEXICO = faturado pelo México
    """
    visao = pd.Series("BRASIL", index=df.index)
    if "pais_cliente" in df.columns:
        fora = ~df["pais_cliente"].isin(PAISES_BRASIL)
        visao[(df["origem"] == "BRASIL") & fora] = "LATAM"
    visao[df["origem"] == "MEXICO"] = "MEXICO"
    return visao
