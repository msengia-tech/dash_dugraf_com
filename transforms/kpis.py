# transforms/kpis.py
import pandas as pd


def filtrar_por_periodo(df: pd.DataFrame, col_data: str, start, end) -> pd.DataFrame:
    """Filtra df entre start e end (inclusive no final). Aceita date/datetime/str."""
    start_dt = pd.to_datetime(start)
    end_dt = pd.to_datetime(end) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)
    return df[(df[col_data] >= start_dt) & (df[col_data] <= end_dt)].copy()


def calcular_faturado(df: pd.DataFrame, coluna: str = "valor_usd") -> float:
    """Soma segura da coluna de faturamento retornando 0 se coluna ausente."""
    if coluna not in df.columns:
        return 0.0
    return float(df[coluna].sum())


def calcular_variacao_perc(atual: float, anterior: float) -> float | None:
    """Variação percentual; None quando não há base de comparação."""
    if anterior:
        return (atual - anterior) / anterior
    return None


def ticket_medio(df: pd.DataFrame, coluna: str) -> float:
    nfs = df["nota_fiscal"].nunique()
    return calcular_faturado(df, coluna) / nfs if nfs else 0.0


def m2_por_familia(df: pd.DataFrame) -> pd.Series:
    """
    Regra da Dugraf: m² só se compara dentro da mesma família
    (1 m² de pano não vale 1 m² de blanqueta). Por isso nunca somamos
    m² de famílias diferentes: sempre devolvemos um valor por família.
    """
    if df.empty:
        return pd.Series(dtype=float)
    # soma tudo (devoluções entram negativas) e só depois esconde famílias sem m²
    s = df.groupby("familia")["m2"].sum()
    return s[s > 0].sort_values(ascending=False)


def pareto(df: pd.DataFrame, por: str, coluna_valor: str) -> pd.DataFrame:
    """Tabela de Pareto: valor por item, % e % acumulado."""
    t = df.groupby(por, as_index=False)[coluna_valor].sum().sort_values(coluna_valor, ascending=False)
    total = t[coluna_valor].sum()
    t["perc"] = t[coluna_valor] / total if total else 0
    t["perc_acum"] = t["perc"].cumsum()
    t["classe"] = pd.cut(t["perc_acum"], [-1, 0.8, 0.95, 2], labels=["A", "B", "C"])
    return t.reset_index(drop=True)
