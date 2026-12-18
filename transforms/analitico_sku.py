# transforms/analitico_sku.py
# "Analítico de SKU" (gerente de operações): saídas de cada SKU por cliente e mês, a Bobina Ideal
# de cada SKU e um farol que compara a média de saída com o estoque disponível.
#
# Farol (cobertura = estoque disponível / média mensal de saída, em meses):
#   🔴 Comprar já   cobertura menor que o prazo de reposição: falta antes de a compra chegar
#   🟡 Comprar      cobertura menor que prazo + estoque de segurança
#   🟢 OK           entre prazo + segurança e o limite de excesso
#   🔵 Excesso      cobertura acima do limite de excesso
#   ⚪ Sem saída    tem estoque e não saiu nada no período (vai para a gestão de slow moving)
# Sugestão de compra = (prazo + segurança + meses por compra) x média - estoque, só para 🔴 e 🟡.
# Saídas = vendas faturadas, SEM descontar devoluções (decisão do Martinho, 16/12/2026: devolução tem
# vários motivos que não são queda de demanda e poluiria a visão de compras).
from dataclasses import dataclass

import numpy as np
import pandas as pd

FAROIS = ["🔴 Comprar já", "🟡 Comprar", "🟢 OK", "🔵 Excesso", "⚪ Sem saída"]
MESES_PT = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


@dataclass
class ParametrosFarol:
    prazo: float = 2.0         # meses entre pedir a bobina e ter o SKU pronto para vender
    seguranca: float = 1.0     # meses de estoque de segurança
    meses_compra: float = 3.0  # quantos meses de consumo cada compra deve cobrir
    excesso: float = 6.0       # acima disso, sobra estoque
    media: str = "maior"       # "periodo", "comparativo" ou "maior" (a maior das duas, mais conservadora)


def rotulo_mes(p: pd.Period) -> str:
    return f"{MESES_PT[p.month - 1]}/{p.year % 100:02d}"


def meses_disponiveis(saidas: pd.DataFrame) -> list[pd.Period]:
    if saidas.empty:
        return [pd.Timestamp.today().to_period("M")]
    ini = pd.Period(year=int(saidas["ano"].min()), month=1, freq="M")
    return list(pd.period_range(ini, pd.Timestamp.today().to_period("M"), freq="M"))


def _m2_por_unidade(prod: pd.DataFrame) -> pd.Series:
    """m² de 1 unidade do SKU: largura x fibra (em metros); se a unidade já for M2, 1.
    Sem as duas medidas, usa o m2_un gravado pela carga (México: m² médio das vendas do SKU)."""
    un = prod["unidade"].fillna("").astype(str).str.upper().str.replace("²", "2").str.strip()
    area = prod["largura"] * prod["comprimento"]
    if "m2_un" in prod:
        area = area.fillna(pd.to_numeric(prod["m2_un"], errors="coerce"))
    return area.where(un != "M2", 1.0).where(lambda a: a > 0)


def _no_periodo(saidas: pd.DataFrame, ini: pd.Period, fim: pd.Period) -> pd.DataFrame:
    s = saidas.copy()
    s["periodo"] = pd.PeriodIndex.from_fields(year=s["ano"].astype(int), month=s["mes"].astype(int), freq="M")
    return s[(s["periodo"] >= ini) & (s["periodo"] <= fim)]


def cadastro(produtos: pd.DataFrame, estoque: pd.DataFrame, saidas: pd.DataFrame) -> pd.DataFrame:
    """Um SKU por linha, com o que houver: cadastro (dim_produto) e, se faltar, o nome do estoque."""
    p = produtos.copy()
    extra = estoque.groupby("cod_produto", as_index=False).agg(
        produto=("produto", "first"), unidade=("unidade", "first"), familia=("familia", "first"),
        tipo=("tipo", "first"))
    extra = extra[~extra["cod_produto"].isin(p["cod_produto"])]
    p = pd.concat([p, extra], ignore_index=True)
    faltam = sorted(set(saidas["cod_produto"]) - set(p["cod_produto"]))
    if faltam:
        p = pd.concat([p, pd.DataFrame({"cod_produto": faltam, "produto": "SEM CADASTRO NO PAINEL"})],
                      ignore_index=True)
    for c in ("produto", "familia", "tipo", "modelo", "unidade", "bobina_ideal", "desc_bobina_ideal"):
        if c not in p:
            p[c] = ""
        p[c] = p[c].fillna("").astype(str)
    p["modelo"] = p["modelo"].where(p["modelo"].ne(""), p["tipo"])
    p["familia"] = p["familia"].replace("", "NÃO INFORMADO")
    for c in ("largura", "comprimento", "espessura"):
        if c not in p:
            p[c] = np.nan
    p["m2_un"] = _m2_por_unidade(p)
    return p.drop_duplicates("cod_produto").reset_index(drop=True)


def saidas_por_cliente(saidas: pd.DataFrame, prod: pd.DataFrame, ini: pd.Period, fim: pd.Period,
                       em_m2: bool = False) -> tuple[pd.DataFrame, list[str]]:
    """A tabela do print: uma linha por SKU x cliente, com a saída de cada mês do período,
    o total e a média mensal. Devolve (tabela, rótulos das colunas de mês)."""
    meses = list(pd.period_range(ini, fim, freq="M"))
    rotulos = [rotulo_mes(m) for m in meses]
    s = _no_periodo(saidas, ini, fim)
    if s.empty:
        return pd.DataFrame(), rotulos
    s = s.merge(prod[["cod_produto", "m2_un"]], on="cod_produto", how="left")
    if em_m2:
        s["qtde"] = s["qtde"] * s["m2_un"]
    s["rotulo"] = s["periodo"].map(rotulo_mes)
    chave = ["cod_produto", "cod_cliente"]
    pivo = s.pivot_table(index=chave, columns="rotulo", values="qtde", aggfunc="sum")
    pivo = pivo.reindex(columns=rotulos).astype(float)
    info = s.sort_values("periodo").groupby(chave, as_index=False).agg(
        cliente=("cliente", "last"), segmento=("segmento", "last"), ultima_saida=("ultima_saida", "max"))
    t = info.merge(pivo.reset_index(), on=chave, how="left")
    t["total"] = t[rotulos].sum(axis=1, min_count=1)
    t["media"] = t["total"] / len(rotulos)
    t = t.merge(prod, on="cod_produto", how="left")
    t = t.sort_values(["segmento", "familia", "modelo", "cod_produto", "total"],
                      ascending=[True, True, True, True, False])
    return t.reset_index(drop=True), rotulos


def farol_por_sku(saidas: pd.DataFrame, prod: pd.DataFrame, estoque: pd.DataFrame,
                  pedidos_abertos: pd.DataFrame | None, ini: pd.Period, fim: pd.Period,
                  par: ParametrosFarol, hoje: pd.Timestamp | None = None,
                  comp: tuple[pd.Period, pd.Period] | None = None) -> pd.DataFrame:
    """Uma linha por SKU com saída no período ou com estoque: médias, cobertura, farol,
    data prevista de falta e sugestão de compra (na unidade do SKU e em m²).
    comp = período comparativo (mês inicial, mês final), escolhido pelo gerente; sem ele,
    os últimos 3 meses do período."""
    hoje = (hoje or pd.Timestamp.today()).normalize()
    n_meses = len(pd.period_range(ini, fim, freq="M"))
    s = _no_periodo(saidas, ini, fim)
    total = s.groupby("cod_produto")["qtde"].sum()
    comp_ini, comp_fim = comp or (max(ini, fim - 2), fim)
    n_comp = len(pd.period_range(comp_ini, comp_fim, freq="M"))
    total_comp = _no_periodo(saidas, comp_ini, comp_fim).groupby("cod_produto")["qtde"].sum()
    clientes = s.groupby("cod_produto")["cod_cliente"].nunique()
    ultima = saidas.groupby("cod_produto")["ultima_saida"].max()
    disp = estoque.groupby("cod_produto")["disponivel"].sum()

    skus = sorted(set(total[total > 0].index) | set(disp[disp.round(4) > 0].index))
    t = prod.set_index("cod_produto").reindex(skus).reset_index()
    t["disponivel"] = t["cod_produto"].map(disp).fillna(0.0)
    t["saida_periodo"] = t["cod_produto"].map(total).fillna(0.0)
    t["clientes"] = t["cod_produto"].map(clientes).fillna(0).astype(int)
    t["ultima_saida"] = t["cod_produto"].map(ultima)
    t["media_periodo"] = t["saida_periodo"] / n_meses
    t["media_comp"] = t["cod_produto"].map(total_comp).fillna(0.0) / n_comp
    if par.media == "periodo":
        t["media_ref"] = t["media_periodo"]
    elif par.media == "comparativo":
        t["media_ref"] = t["media_comp"]
    else:
        t["media_ref"] = t[["media_periodo", "media_comp"]].max(axis=1)

    t["em_carteira"] = 0.0
    if pedidos_abertos is not None and len(pedidos_abertos) and "cod_produto" in pedidos_abertos:
        cart = (pedidos_abertos.assign(cod_produto=pedidos_abertos["cod_produto"].astype("string").str.strip())
                .groupby("cod_produto")["qtde_aberta"].sum())
        t["em_carteira"] = t["cod_produto"].map(cart).fillna(0.0)

    tem_saida = t["media_ref"] > 0
    estoque_pos = t["disponivel"].clip(lower=0)
    t["cobertura"] = (estoque_pos / t["media_ref"]).where(tem_saida)
    limite_compra = par.prazo + par.seguranca
    t["farol"] = np.select(
        [~tem_saida, t["cobertura"] < par.prazo, t["cobertura"] < limite_compra, t["cobertura"] > par.excesso],
        [FAROIS[4], FAROIS[0], FAROIS[1], FAROIS[3]], default=FAROIS[2])
    t["falta_prevista"] = (hoje + pd.to_timedelta(t["cobertura"] * 30.44, unit="D")).where(tem_saida)
    alvo = (par.prazo + par.seguranca + par.meses_compra) * t["media_ref"]
    comprar = t["farol"].isin(FAROIS[:2])
    t["sugestao"] = (alvo - estoque_pos).clip(lower=0).where(comprar, 0.0)
    em_m2 = t["unidade"].fillna("").astype(str).str.upper().str.replace("²", "2").str.strip().eq("M2")
    t["sugestao"] = t["sugestao"].where(em_m2, np.ceil(t["sugestao"]))  # peça/rolo: arredonda para cima
    t["sugestao_m2"] = t["sugestao"] * t["m2_un"]
    t["excesso_qtde"] = (estoque_pos - par.excesso * t["media_ref"]).where(t["farol"].eq(FAROIS[3]), 0.0)
    t["ordem"] = t["farol"].map({f: i for i, f in enumerate(FAROIS)})
    t = t.sort_values(["ordem", "cobertura", "media_ref"], ascending=[True, True, False], na_position="last")
    return t.drop(columns="ordem").reset_index(drop=True)


def compra_por_bobina(farol: pd.DataFrame) -> pd.DataFrame:
    """Quanto comprar de cada Bobina Ideal, separado por tipo de produto e espessura
    (a mesma largura de bobina existe em vários tipos): soma em m² dos SKUs que pedem compra."""
    colunas = ["familia", "tipo", "espessura", "bobina_ideal", "desc_bobina_ideal", "skus", "comprar_ja",
               "sugestao_m2", "media_m2", "skus_sem_medida"]
    f = farol[farol["sugestao"] > 0].copy()
    if f.empty:
        return pd.DataFrame(columns=colunas)
    f["bobina_ideal"] = f["bobina_ideal"].replace("", "SEM BOBINA IDEAL")
    for c in ("familia", "tipo"):
        f[c] = f[c].fillna("").astype(str).replace("", "NÃO INFORMADO")
    f["espessura"] = f["espessura"].round(2).fillna(0.0)  # 0 = sem espessura (o groupby descartaria vazio)
    f["media_m2"] = f["media_ref"] * f["m2_un"]
    g = f.groupby(["familia", "tipo", "espessura", "bobina_ideal"], as_index=False).agg(
        desc_bobina_ideal=("desc_bobina_ideal", "first"), skus=("cod_produto", "nunique"),
        comprar_ja=("farol", lambda x: int((x == FAROIS[0]).sum())),
        sugestao_m2=("sugestao_m2", "sum"), media_m2=("media_m2", "sum"),
        skus_sem_medida=("m2_un", lambda x: int(x.isna().sum())))
    g = g.sort_values(["familia", "tipo", "espessura", "sugestao_m2"], ascending=[True, True, True, False])
    return g[colunas].reset_index(drop=True)


def serie_mensal(saidas: pd.DataFrame, cod_produto: str | list[str], prod: pd.DataFrame | None = None,
                 em_m2: bool = False) -> pd.DataFrame:
    """Saída mês a mês de um SKU ou da soma de vários (todos os clientes), com zero nos meses sem
    saída. em_m2: converte cada SKU pelo m² de 1 unidade (precisa de prod)."""
    codigos = [cod_produto] if isinstance(cod_produto, str) else list(cod_produto)
    s = saidas[saidas["cod_produto"].isin(codigos)]
    meses = meses_disponiveis(saidas)
    if s.empty:
        return pd.DataFrame({"periodo": meses, "qtde": 0.0})
    if em_m2 and prod is not None:
        s = s.merge(prod[["cod_produto", "m2_un"]], on="cod_produto", how="left")
        s = s.assign(qtde=s["qtde"] * s["m2_un"].fillna(0.0))
    s = _no_periodo(s, meses[0], meses[-1]).groupby("periodo")["qtde"].sum()
    return pd.DataFrame({"periodo": meses, "qtde": s.reindex(meses).fillna(0.0).to_numpy()})
