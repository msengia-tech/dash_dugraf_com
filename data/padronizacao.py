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

FAMILIA = {
    "MANTILLA": "BLANQUETA",
    "PLACA": "CHAPA",
}


def padronizar(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for col in ("origem", "filial", "cliente", "representante", "segmento", "familia", "tipo", "produto"):
        if col in df.columns:
            df[col] = df[col].fillna("NÃO INFORMADO").astype(str).str.strip().str.upper()
    if "segmento" in df.columns:
        df["segmento"] = df["segmento"].replace(SEGMENTO)
    if "tipo" in df.columns:
        df["tipo"] = df["tipo"].replace(TIPO)
    if "familia" in df.columns:
        df["familia"] = df["familia"].replace(FAMILIA)
    return df
