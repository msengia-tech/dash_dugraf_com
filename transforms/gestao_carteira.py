# transforms/gestao_carteira.py
# Indicadores de gestão da carteira (aba Analítico de Carteira).
# Cada cliente pertence ao vendedor do CADASTRO (a carteira), não ao representante da NF.
#
# Regras (data de referência = hoje, ou 31/12 se o ano escolhido já acabou):
#   ativo        = comprou nos últimos 12 meses
#   positivação  = % da carteira que comprou no mês da data de referência
#   churn 12m    = dos que compraram entre 24 e 12 meses atrás, % que não compraram nos últimos 12
#   em risco     = cliente recorrente (compra em 3+ meses diferentes nos últimos 12)
#                  há 60 a 89 dias sem comprar (atenção) ou 90+ dias (risco), ainda dentro dos 12 meses
#   novo         = primeira compra (nos dados carregados, ~2 anos antes) dentro do ano
#   recuperado   = comprou no ano depois de 12 meses ou mais sem comprar
#   frequência   = intervalo médio, em dias, entre os dias de compra dos últimos 24 meses
#   atrasado     = dias sem comprar maior que 1,5x o intervalo médio (com 3+ dias de compra)
import pandas as pd

ANO_DIAS = 365


def data_referencia(ano: int) -> pd.Timestamp:
    hoje = pd.Timestamp.today().normalize()
    fim_ano = pd.Timestamp(ano, 12, 31)
    return min(hoje, fim_ano)


def dias_de_compra(vendas: pd.DataFrame, col_valor: str, ref: pd.Timestamp) -> pd.DataFrame:
    """Um registro por cliente e dia com venda líquida positiva (devolução já descontada)."""
    v = vendas[vendas["cod_cliente"].notna() & (vendas["emissao"] <= ref)]
    d = v.groupby(["cod_cliente", "emissao"], as_index=False).agg(
        valor=(col_valor, "sum"), nfs=("nota_fiscal", "nunique"))
    return d[d["valor"] > 0.005]


def perfil_clientes(cli: pd.DataFrame, compras: pd.DataFrame, ano: int, ref: pd.Timestamp) -> pd.DataFrame:
    """Uma linha por cliente da carteira com as marcas usadas nos KPIs."""
    p = cli[["cod_cliente", "cliente", "vendedor", "segmento", "uf", "regiao", "cidade"]].copy()
    if compras.empty:
        for c in ("dias_sem_compra", "intervalo_medio", "meses_12m", "valor_12m", "valor_ano", "nfs_ano"):
            p[c] = float("nan")
        for c in ("ultima", "primeira"):
            p[c] = pd.NaT
        for c in ("ativo", "comprou_mes", "base_churn", "churn", "novo", "recuperado", "atrasado"):
            p[c] = False
        p["faixa_risco"] = ""
        return p

    c = compras
    ini_ano = pd.Timestamp(ano, 1, 1)
    u12 = c[c["emissao"] > ref - pd.Timedelta(days=ANO_DIAS)]
    u24 = c[c["emissao"] > ref - pd.Timedelta(days=2 * ANO_DIAS)]
    ant12 = u24[u24["emissao"] <= ref - pd.Timedelta(days=ANO_DIAS)]
    no_ano = c[c["emissao"] >= ini_ano]

    g = c.groupby("cod_cliente")["emissao"]
    est = pd.DataFrame({"ultima": g.max(), "primeira": g.min()})
    est["valor_12m"] = u12.groupby("cod_cliente")["valor"].sum()
    est["meses_12m"] = u12.groupby("cod_cliente")["emissao"].apply(lambda s: s.dt.to_period("M").nunique())
    est["valor_ano"] = no_ano.groupby("cod_cliente")["valor"].sum()
    est["nfs_ano"] = no_ano.groupby("cod_cliente")["nfs"].sum()
    mes_ref = c[c["emissao"].dt.to_period("M") == ref.to_period("M")]
    est["comprou_mes"] = est.index.isin(mes_ref["cod_cliente"])
    est["base_churn"] = est.index.isin(ant12["cod_cliente"])

    # frequência: intervalo médio entre os dias de compra dos últimos 24 meses
    f = u24.groupby("cod_cliente")["emissao"].agg(["min", "max", "count"])
    est["intervalo_medio"] = ((f["max"] - f["min"]).dt.days / (f["count"] - 1)).where(f["count"] >= 3)

    # recuperado: alguma compra no ano veio depois de 12+ meses sem comprar
    cs = c.sort_values(["cod_cliente", "emissao"]).copy()
    cs["gap"] = cs.groupby("cod_cliente")["emissao"].diff().dt.days
    rec = cs[(cs["emissao"] >= ini_ano) & (cs["gap"] >= ANO_DIAS)]
    est["recuperado"] = est.index.isin(rec["cod_cliente"])

    p = p.merge(est, left_on="cod_cliente", right_index=True, how="left")
    p["dias_sem_compra"] = (ref - p["ultima"]).dt.days
    p["ativo"] = p["dias_sem_compra"] < ANO_DIAS
    p["comprou_mes"] = p["comprou_mes"].fillna(False).astype(bool)
    p["base_churn"] = p["base_churn"].fillna(False).astype(bool)
    p["churn"] = p["base_churn"] & ~p["ativo"]
    p["novo"] = p["primeira"] >= ini_ano
    p["recuperado"] = p["recuperado"].fillna(False).astype(bool) & ~p["novo"]
    recorrente = p["meses_12m"].fillna(0) >= 3
    p["faixa_risco"] = ""
    p.loc[recorrente & p["dias_sem_compra"].between(60, 89), "faixa_risco"] = "Atenção (60 a 89 dias)"
    p.loc[recorrente & p["dias_sem_compra"].between(90, ANO_DIAS - 1), "faixa_risco"] = "Risco (90+ dias)"
    p["atrasado"] = (p["intervalo_medio"].notna() & p["ativo"]
                     & (p["dias_sem_compra"] > 1.5 * p["intervalo_medio"]))
    for col in ("ativo", "novo"):
        p[col] = p[col].fillna(False).astype(bool)
    return p


def positivacao_mensal(cli: pd.DataFrame, compras: pd.DataFrame, ano: int) -> pd.DataFrame:
    """% da carteira que comprou em cada mês, no ano e no ano anterior."""
    n = max(len(cli), 1)
    c = compras[compras["cod_cliente"].isin(cli["cod_cliente"])]
    c = c[c["emissao"].dt.year.isin([ano - 1, ano])]
    t = (c.assign(ano=c["emissao"].dt.year, mes=c["emissao"].dt.month)
         .groupby(["ano", "mes"])["cod_cliente"].nunique().reset_index(name="clientes"))
    t["positivacao"] = t["clientes"] / n
    return t


def resumo_vendedores(perfil: pd.DataFrame, vendas_ano: pd.DataFrame, col_valor: str) -> pd.DataFrame:
    """Uma linha por vendedor (carteira) com os indicadores da gerente."""
    g = perfil.groupby("vendedor")
    r = pd.DataFrame({
        "clientes": g.size(),
        "ativos": g["ativo"].sum(),
        "positivados_mes": g["comprou_mes"].sum(),
        "base_churn": g["base_churn"].sum(),
        "perdidos": g["churn"].sum(),
        "em_risco": g["faixa_risco"].apply(lambda s: (s != "").sum()),
        "novos": g["novo"].sum(),
        "recuperados": g["recuperado"].sum(),
        "vendido_ano": g["valor_ano"].sum(min_count=1).fillna(0.0),
        "nfs_ano": g["nfs_ano"].sum(min_count=1).fillna(0),
    })
    r = r.astype(float)
    r["pct_ativos"] = r["ativos"] / r["clientes"]
    r["positivacao_mes"] = r["positivados_mes"] / r["clientes"]
    r["churn"] = (r["perdidos"] / r["base_churn"]).where(r["base_churn"] > 0)
    r["ticket_medio"] = (r["vendido_ano"] / r["nfs_ano"]).where(r["nfs_ano"] > 0)

    # concentração: quanto do vendido no ano vem dos 5 maiores clientes da carteira
    va = perfil[perfil["valor_ano"].fillna(0) > 0]
    top5 = va.sort_values("valor_ano", ascending=False).groupby("vendedor").head(5)
    r["top5"] = (top5.groupby("vendedor")["valor_ano"].sum() / r["vendido_ano"]).where(r["vendido_ano"] > 0)
    contagens = ["clientes", "ativos", "positivados_mes", "base_churn", "perdidos", "em_risco", "novos",
                 "recuperados", "nfs_ano"]
    r[contagens] = r[contagens].fillna(0).astype(int)
    return r.reset_index().sort_values("vendido_ano", ascending=False)


def curva_abc(perfil: pd.DataFrame) -> pd.DataFrame:
    """Classe ABC de cada cliente dentro da carteira do seu vendedor (A até 80%, B até 95%)."""
    va = perfil[perfil["valor_ano"].fillna(0) > 0][["vendedor", "cod_cliente", "valor_ano"]]
    va = va.sort_values(["vendedor", "valor_ano"], ascending=[True, False])
    tot = va.groupby("vendedor")["valor_ano"].transform("sum")
    acum = va.groupby("vendedor")["valor_ano"].cumsum() / tot
    # classe pelo acumulado ANTES do cliente: o cliente que cruza 80% ainda é A
    antes = acum - va["valor_ano"] / tot
    va["classe"] = "C"
    va.loc[antes < 0.95, "classe"] = "B"
    va.loc[antes < 0.80, "classe"] = "A"
    return va


def mix_por_familia(vendas_ano: pd.DataFrame, perfil: pd.DataFrame, col_valor: str) -> pd.DataFrame:
    """% do vendido no ano de cada carteira, por família de produto."""
    v = vendas_ano.merge(perfil[["cod_cliente", "vendedor"]], on="cod_cliente")
    t = v.pivot_table(index="vendedor", columns="familia", values=col_valor, aggfunc="sum", fill_value=0.0)
    t = t.loc[:, t.sum() > 0]
    tot = t.sum(axis=1)
    return t[tot > 0].div(tot[tot > 0], axis=0)


# ---------------------------------------------------------------- Curva ABC e Pareto da carteira
CLASSES_ABC = {"A": "A (até 80%)", "B": "B (80% a 95%)", "C": "C (acima de 95%)"}


def ranking_abc(cli: pd.DataFrame, vendas: pd.DataFrame, col_valor: str,
                inicio: pd.Timestamp, fim: pd.Timestamp) -> pd.DataFrame:
    """Ranking dos clientes por faturamento no período [inicio, fim], com % e % acumulado.
    Classe pelo acumulado, como na planilha (regra 80/15/5):
    A = acumulado até 80%, B = até 95%, C = o resto. Só entram clientes com faturamento > 0."""
    v = vendas[(vendas["emissao"] >= inicio) & (vendas["emissao"] <= fim)
               & vendas["cod_cliente"].isin(cli["cod_cliente"])]
    fat = v.groupby("cod_cliente")[col_valor].sum()
    fat = fat[fat > 0.005].sort_values(ascending=False)
    if fat.empty:
        return pd.DataFrame(columns=["ranking", "cod_cliente", "cliente", "vendedor", "segmento",
                                     "faturamento", "part", "acumulado", "classe", "nfs"])
    r = fat.rename("faturamento").reset_index()
    r["nfs"] = r["cod_cliente"].map(v.groupby("cod_cliente")["nota_fiscal"].nunique()).fillna(0).astype(int)
    r = r.merge(cli[["cod_cliente", "cliente", "vendedor", "segmento"]], on="cod_cliente", how="left")
    total = r["faturamento"].sum()
    r["part"] = r["faturamento"] / total
    r["acumulado"] = r["part"].cumsum()
    r["classe"] = "C"
    r.loc[r["acumulado"] <= 0.95 + 1e-9, "classe"] = "B"
    r.loc[r["acumulado"] <= 0.80 + 1e-9, "classe"] = "A"
    r.insert(0, "ranking", range(1, len(r) + 1))
    return r


def resumo_abc(r: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por classe + total: clientes, faturamento, participação e ticket médio por cliente."""
    linhas = []
    total = r["faturamento"].sum()
    for k, nome in CLASSES_ABC.items():
        p = r[r["classe"] == k]
        linhas.append({"classe": nome, "clientes": len(p), "faturamento": p["faturamento"].sum(),
                       "part": p["faturamento"].sum() / total if total else 0.0,
                       "ticket": p["faturamento"].sum() / len(p) if len(p) else 0.0})
    linhas.append({"classe": "Total", "clientes": len(r), "faturamento": total,
                   "part": 1.0 if total else 0.0, "ticket": total / len(r) if len(r) else 0.0})
    t = pd.DataFrame(linhas)
    t[["faturamento", "ticket"]] = t[["faturamento", "ticket"]].round(2)
    t["part"] = t["part"].round(4)
    return t
