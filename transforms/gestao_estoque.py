# transforms/gestao_estoque.py
# Cálculos da aba Gestão de estoque (antiga planilha "Dashboard Gestão de Estoque"):
# idade do estoque (dias sem movimentação) por faixa, a custo médio (CMC), evolução entre fotos,
# slow moving por SKU, diagnóstico automático e clientes que podem comprar o estoque parado.
from dataclasses import dataclass

import numpy as np
import pandas as pd

# Faixas de dias sem movimentação, as mesmas da planilha (< 30, 31 a 60, 61 a 90, > 90)
FAIXAS = ["Até 30 dias", "31 a 60 dias", "61 a 90 dias", "Acima de 90 dias"]
CRITICA = FAIXAS[-1]

POLITICAS = ["Estoque", "Sob pedido", "Sem pedido de cliente"]


def faixa(dias: pd.Series) -> pd.Series:
    """Faixa de idade. Lote sem nenhuma data de movimento conta como crítico (> 90 dias)."""
    d = dias.fillna(10 ** 6)
    return pd.Series(np.select([d <= 30, d <= 60, d <= 90], FAIXAS[:3], CRITICA), index=dias.index)


def preparar(fotos: pd.DataFrame, politica: pd.DataFrame | None = None) -> pd.DataFrame:
    """Separa o reservado (já separado para um pedido, não está parado) do livre. Daqui em diante
    `qtde`, `m2` e `valor` são só o livre, que entra nas faixas de idade e no slow moving;
    o reservado fica em `qtde_reservada` / `valor_reservado` e soma no custo total."""
    df = fotos.copy()
    for c in ("qtde_reservada", "valor_reservado"):
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0) if c in df else 0.0
    df["qtde_total"], df["valor_total"] = df["qtde"], df["valor"]
    livre = (df["qtde"] - df["qtde_reservada"]).clip(lower=0)
    df["m2"] = df["m2"] * (livre / df["qtde"]).where(df["qtde"] > 0, 0.0)
    df["qtde"] = livre
    df["valor"] = (df["valor"] - df["valor_reservado"]).clip(lower=0)
    df["faixa"] = pd.Categorical(faixa(df["dias_sem_mov"]), categories=FAIXAS, ordered=True)
    if politica is not None and len(politica):
        df = df.merge(politica[["cod_produto", "politica", "clientes_pedido"]], on="cod_produto", how="left")
    else:
        df["politica"], df["clientes_pedido"] = None, 0
    df["politica"] = df["politica"].fillna(POLITICAS[-1])
    df["clientes_pedido"] = df["clientes_pedido"].fillna(0).astype(int)
    return df


def datas_fotos(df: pd.DataFrame) -> list[pd.Timestamp]:
    return sorted(df["data_foto"].dropna().unique())


# ---------------------------------------------------------------- estoque x sob pedido
def classificar_politica(cliente_produto: pd.DataFrame | None, ano_desde: int, min_clientes: int) -> pd.DataFrame:
    """Separa os SKUs de estoque dos sob pedido pelo histórico de pedidos (fato_cliente_produto):
    - Estoque: pedido por pelo menos `min_clientes` clientes diferentes desde `ano_desde`;
    - Sob pedido: pedido por menos clientes que isso (item feito para um cliente);
    - Sem pedido de cliente: ninguém pediu no período (matéria-prima, como bobinas, ou item parado)."""
    if cliente_produto is None or cliente_produto.empty:
        return pd.DataFrame(columns=["cod_produto", "politica", "clientes_pedido"])
    cp = cliente_produto[pd.to_numeric(cliente_produto["ano"], errors="coerce") >= ano_desde]
    n = cp.groupby("cod_produto")["cod_cliente"].nunique().rename("clientes_pedido").reset_index()
    n["politica"] = np.where(n["clientes_pedido"] >= min_clientes, POLITICAS[0], POLITICAS[1])
    return n


# ---------------------------------------------------------------- visão global
def por_faixa(foto: pd.DataFrame) -> pd.DataFrame:
    """Valor livre (R$ a CMC) por faixa, com a participação no custo total (livre + reservado)."""
    v = foto.groupby("faixa", observed=False)["valor"].sum().reindex(FAIXAS, fill_value=0.0)
    out = v.rename("valor").reset_index()
    total = out["valor"].sum() + foto["valor_reservado"].sum()
    out["pct"] = out["valor"] / total if total else 0.0
    return out


def por_origem(foto: pd.DataFrame) -> pd.DataFrame:
    """Origem do produto (BLANQUETA COMPRADA, CHAPA PRODUZIDA...) x faixa, ordenada pelo total."""
    t = foto.pivot_table(index="origem", columns="faixa", values="valor", aggfunc="sum", observed=False,
                         fill_value=0.0).reindex(columns=FAIXAS, fill_value=0.0)
    t["Reservado"] = foto.groupby("origem")["valor_reservado"].sum().reindex(t.index, fill_value=0.0)
    t["Total"] = t.sum(axis=1)
    return t.sort_values("Total", ascending=False)


def evolucao_faixas(df: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por foto: valor livre de cada faixa, reservado, total e % acima de 90 dias (sobre o total)."""
    t = df.pivot_table(index="data_foto", columns="faixa", values="valor", aggfunc="sum", observed=False,
                       fill_value=0.0).reindex(columns=FAIXAS, fill_value=0.0)
    t["Reservado"] = df.groupby("data_foto")["valor_reservado"].sum().reindex(t.index, fill_value=0.0)
    t["Total"] = t[FAIXAS].sum(axis=1) + t["Reservado"]
    t["% crítico"] = (t[CRITICA] / t["Total"]).where(t["Total"] > 0)
    return t.sort_index()


# ---------------------------------------------------------------- slow moving por SKU
def slow_por_sku(foto: pd.DataFrame, dias_min: int) -> pd.DataFrame:
    """SKUs com lotes parados há mais de `dias_min` dias: média de dias, m², quantidade e valor."""
    s = foto[(foto["dias_sem_mov"].fillna(10 ** 6) > dias_min) & (foto["qtde"] > 0)]
    if s.empty:
        return pd.DataFrame(columns=["cod_produto", "produto", "origem", "tipo", "politica", "clientes_pedido",
                                     "unidade", "lotes", "qtde", "m2", "dias_medio", "valor", "ultima_mov"])
    s = s.assign(ultima_mov=s[["ultima_entrada", "ultima_saida"]].max(axis=1))
    g = s.groupby("cod_produto", as_index=False).agg(
        produto=("produto", "first"), origem=("origem", "first"), tipo=("tipo", "first"),
        politica=("politica", "first"), clientes_pedido=("clientes_pedido", "first"), unidade=("unidade", "first"),
        lotes=("lote", "nunique"), qtde=("qtde", "sum"), m2=("m2", "sum"), dias_medio=("dias_sem_mov", "mean"),
        valor=("valor", "sum"), ultima_mov=("ultima_mov", "max"))
    return g.sort_values("valor", ascending=False).reset_index(drop=True)


def evolucao_por_sku(df: pd.DataFrame, skus: list[str], dias_min: int, n_fotos: int = 6) -> pd.DataFrame:
    """Valor parado há mais de `dias_min` dias de cada SKU nas últimas `n_fotos` fotos, com o status
    (reduziu / aumentou / manteve) e a variação da última foto contra a anterior, como na planilha."""
    datas = datas_fotos(df)[-n_fotos:]
    s = df[df["data_foto"].isin(datas) & df["cod_produto"].isin(skus)
           & (df["dias_sem_mov"].fillna(10 ** 6) > dias_min)]
    t = (s.pivot_table(index="cod_produto", columns="data_foto", values="valor", aggfunc="sum", fill_value=0.0)
         .reindex(index=skus, columns=datas, fill_value=0.0))
    if len(datas) >= 2:
        ult, ant = t[datas[-1]], t[datas[-2]]
        t["status"] = np.select([ult < ant, ult > ant], ["🟢 Reduziu", "🔴 Aumentou"], "🟡 Manteve")
        t["ajuste"] = (ult / ant - 1).where(ant > 0)
    else:
        t["status"], t["ajuste"] = "🟡 Manteve", np.nan
    t["evolucao"] = t[datas].values.tolist()
    return t


# ---------------------------------------------------------------- diagnóstico automático
def _rs(v: float, casas_mil: int = 1) -> str:
    """R$ curto no padrão brasileiro: R$ 1,52 mi / R$ 418,9 mil / R$ 950."""
    a = abs(v)
    if a >= 1e6:
        txt = f"{v / 1e6:,.2f} mi"
    elif a >= 1e3:
        txt = f"{v / 1e3:,.{casas_mil}f} mil"
    else:
        txt = f"{v:,.0f}"
    return "R$ " + txt.replace(",", "X").replace(".", ",").replace("X", ".")


def _pct(v: float, casas: int = 1) -> str:
    return f"{v * 100:+.{casas}f}%".replace(".", ",")


def _pp(v: float) -> str:
    return f"{v * 100:+.2f}".replace(".", ",") + " p.p."


def _pct_abs(v: float) -> str:
    return f"{v * 100:.2f}%".replace(".", ",")


@dataclass
class Diagnostico:
    alertas: list[str]
    acoes: list[str]


def diagnostico(df: pd.DataFrame, meta: float, dias_slow: int = 90) -> Diagnostico:
    """Textos do bloco "Diagnóstico executivo", calculados a partir das duas últimas fotos.
    Na planilha esses textos eram escritos à mão a cada semana."""
    ev = evolucao_faixas(df)
    if ev.empty:
        return Diagnostico([], [])
    atual = ev.iloc[-1]
    data_at = ev.index[-1]
    ant = ev.iloc[-2] if len(ev) >= 2 else None
    ref = f" vs {pd.Timestamp(ev.index[-2]):%d/%m}" if ant is not None else ""
    alertas, acoes = [], []

    # 1. % crítico
    pc = atual["% crítico"] or 0.0
    txt = f"**Estoque crítico (> 90 dias): {_pct_abs(pc)} do total ({_rs(atual[CRITICA])})**"
    if ant is not None:
        d = atual[CRITICA] - ant[CRITICA]
        txt += (f", {'subiu' if d > 0 else 'caiu' if d < 0 else 'estável'} {_rs(abs(d))}"
                f" ({_pct(d / ant[CRITICA]) if ant[CRITICA] else 'n/a'}){ref}"
                f" e {_pp(pc - (ant['% crítico'] or 0.0))} na participação.")
    else:
        txt += "."
    if len(ev) >= 3 and pc >= ev["% crítico"].max() - 1e-12 and pc > 0:
        txt += " É o maior percentual da série."
    txt += f" Meta: abaixo de {_pct_abs(meta)}."
    alertas.append(("🔴 " if pc > meta else "🟢 ") + txt)

    # 2. movimento das faixas abaixo de 90 dias (o "pipeline" do crítico)
    if ant is not None:
        partes = []
        for f in FAIXAS[:3]:
            d = atual[f] - ant[f]
            partes.append(f"{f}: {_rs(atual[f])} ({_pct(d / ant[f]) if ant[f] else 'n/a'}, "
                          f"{'+' if d >= 0 else '−'}{_rs(abs(d))})")
        meio = (atual[FAIXAS[1]] + atual[FAIXAS[2]]) - (ant[FAIXAS[1]] + ant[FAIXAS[2]])
        alertas.append("**Faixas até 90 dias**" + ref + ": " + "; ".join(partes) + "."
                       + (f" O estoque de 31 a 90 dias cresceu {_rs(meio)} e pode migrar para a faixa crítica "
                          "nas próximas semanas." if meio > 0 else ""))

    # 3. total
    total = atual["Total"]
    if ant is not None:
        d = total - ant["Total"]
        alertas.append(f"**Custo total do estoque: {_rs(total)}** ({_pct(d / ant['Total']) if ant['Total'] else 'n/a'},"
                       f" {'+' if d >= 0 else '−'}{_rs(abs(d))}{ref}); até 30 dias = {_pct_abs(atual[FAIXAS[0]] / total if total else 0)} do total.")
    else:
        alertas.append(f"**Custo total do estoque: {_rs(total)}**.")

    # 4. top 3 ofensores
    datas = datas_fotos(df)
    foto = df[df["data_foto"] == data_at]
    slow = slow_por_sku(foto, dias_slow)
    if not slow.empty:
        top = slow.head(3)
        ant_sku = {}
        if len(datas) >= 2:
            ev_sku = evolucao_por_sku(df, top["cod_produto"].tolist(), dias_slow, 2)
            ant_sku = ev_sku[datas[-2]].to_dict()
        partes = []
        for r in top.itertuples():
            v0 = ant_sku.get(r.cod_produto)
            var = f", {_pct(r.valor / v0 - 1)}" if v0 else ""
            partes.append(f"{r.produto} ({_rs(r.valor)}{var})")
        conc = top["valor"].sum() / atual[CRITICA] if atual[CRITICA] else 0
        alertas.append(f"**Top 3 do slow moving**: {'; '.join(partes)}. Juntos são {_pct_abs(conc)} do estoque crítico.")
        acoes.append(f"Plano de desova para os 3 maiores: {', '.join(top['produto'])}. "
                     "Use a aba Clientes para o slow para ver quem já comprou o item ou um parecido.")

    if ant is not None:
        meio = atual[FAIXAS[1]] + atual[FAIXAS[2]]
        acoes.append(f"Atuar no estoque de 31 a 90 dias ({_rs(meio)}) antes que vire crítico: priorizar o faturamento "
                     "desses lotes.")
    if pc > meta:
        acoes.append(f"Índice crítico em {_pct_abs(pc)} contra a meta de {_pct_abs(meta)}: cobrar metas de "
                     "liquidação por SKU e acompanhar no comitê de estoque.")
    if "politica" in foto and len(foto):
        sob = foto[(foto["politica"] == POLITICAS[1]) & (foto["faixa"] == CRITICA)]["valor"].sum()
        if sob > 0:
            acoes.append(f"{_rs(sob)} do estoque crítico são itens sob pedido (pedidos por poucos clientes): "
                         "conferir com o vendedor se o cliente ainda vai retirar.")
    return Diagnostico(alertas, acoes)


# ---------------------------------------------------------------- clientes para o estoque parado
def clientes_exato(slow: pd.DataFrame, cliente_produto: pd.DataFrame | None, ano_desde: int) -> pd.DataFrame:
    """Para cada SKU parado, os clientes que já pediram exatamente esse SKU (desde ano_desde)."""
    if cliente_produto is None or cliente_produto.empty or slow.empty:
        return pd.DataFrame()
    cp = cliente_produto[pd.to_numeric(cliente_produto["ano"], errors="coerce") >= ano_desde]
    cp = cp.groupby(["cod_cliente", "cliente", "representante", "cod_produto"], as_index=False).agg(
        pedidos=("pedidos", "sum"), qtde_pedida=("qtde", "sum"), ultimo_pedido=("ultimo_pedido", "max"))
    out = slow[["cod_produto", "produto", "unidade", "qtde", "valor", "dias_medio"]].merge(cp, on="cod_produto")
    return out.sort_values(["valor", "ultimo_pedido"], ascending=[False, False]).reset_index(drop=True)


def clientes_similares(produtos: pd.DataFrame | None, cliente_produto: pd.DataFrame | None, foto: pd.DataFrame,
                       familia: str, tipo: str | None, larg_max: float | None, fibra_max: float | None,
                       ano_desde: int) -> pd.DataFrame:
    """Clientes que pediram SKUs do mesmo produto e tipo com medidas que cabem no item parado
    (largura e fibra menores ou iguais), como a "Consulta Clientes - Similaridade" da planilha."""
    if produtos is None or produtos.empty or cliente_produto is None or cliente_produto.empty:
        return pd.DataFrame()
    p = produtos[produtos["familia"] == familia]
    if tipo:
        p = p[(p["tipo"] == tipo) | (p["modelo"] == tipo)]
    if larg_max:
        p = p[p["largura"].fillna(np.inf) <= larg_max]
    if fibra_max:
        p = p[p["comprimento"].fillna(np.inf) <= fibra_max]
    cp = cliente_produto[(pd.to_numeric(cliente_produto["ano"], errors="coerce") >= ano_desde)
                         & cliente_produto["cod_produto"].isin(p["cod_produto"])]
    if cp.empty:
        return pd.DataFrame()
    cp = cp.groupby(["cod_cliente", "cliente", "representante", "cod_produto"], as_index=False).agg(
        pedidos=("pedidos", "sum"), qtde_pedida=("qtde", "sum"), ultimo_pedido=("ultimo_pedido", "max"))
    est = foto.groupby("cod_produto")["qtde"].sum().rename("estoque_sku")
    out = (cp.merge(p[["cod_produto", "produto", "tipo", "largura", "comprimento", "unidade"]], on="cod_produto")
           .merge(est, on="cod_produto", how="left"))
    out["estoque_sku"] = out["estoque_sku"].fillna(0.0)
    return out.sort_values(["ultimo_pedido", "qtde_pedida"], ascending=[False, False]).reset_index(drop=True)
