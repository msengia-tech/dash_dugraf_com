# transforms/estoque_vendedor.py
# "Estoque por vendedor" (antes na planilha): para cada item de pedido em aberto, quanto do
# produto há disponível para faturar. Mesma lógica da planilha:
#   Kanban = disponível do produto (aba Estoque Produzido)  ->  WHERE Kanban > 0
#   GROUP BY cliente, vendedor, produto  ->  ORDER BY vendedor, estoque desc
# Diferença: a planilha pegava o 1º depósito que achava (PROCX); aqui soma os depósitos
# e mostra quanto há em cada um.
import pandas as pd

# Rótulo na tela / CSV / PDF -> coluna
COLUNAS = {
    "Cod Cliente": "cod_cliente",
    "Cliente": "cliente",
    "Vendedor": "vendedor",
    "Cod Produto": "cod_produto",
    "Produto": "produto",
    "Família": "familia",
    "UM": "unidade",
    "Qtde em Aberto": "qtde_aberta",
    "Qtde Estoque Disponível": "disponivel",
}


def estoque_por_produto(estoque: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Uma linha por produto: disponível total e por depósito ("Disp. 1-100", ...)."""
    e = estoque.copy()
    e["cod_produto"] = e["cod_produto"].astype(str).str.strip()
    total = e.groupby("cod_produto", as_index=False).agg(
        produto_estoque=("produto", "first"), familia_estoque=("familia", "first"),
        unidade_estoque=("unidade", "first"), disponivel=("disponivel", "sum"))
    por_dep = e.pivot_table(index="cod_produto", columns="deposito", values="disponivel",
                            aggfunc="sum", fill_value=0.0)
    deps = [f"Disp. {d}" for d in sorted(por_dep.columns)]
    por_dep.columns = [f"Disp. {d}" for d in por_dep.columns]
    return total.merge(por_dep[deps].reset_index(), on="cod_produto", how="left"), deps


def montar_estoque_vendedor(pedidos: pd.DataFrame, estoque: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Itens de pedidos em aberto cujo produto tem estoque disponível (> 0), um por
    cliente x vendedor x produto, ordenados por vendedor e maior estoque."""
    prod, deps = estoque_por_produto(estoque)
    p = pedidos.copy()
    p["cod_produto"] = p["cod_produto"].astype("string").str.strip()
    p["cod_cliente"] = (p["cod_cliente"].astype("string").str.strip()
                        .str.replace(r"\.0$", "", regex=True).fillna(""))
    p = p.rename(columns={"representante": "vendedor"})
    chave = ["cod_cliente", "cliente", "vendedor", "cod_produto"]
    agrup = p.groupby(chave, as_index=False, dropna=False).agg(
        produto=("produto", "first"), familia=("familia", "first"), unidade=("unidade", "first"),
        visao=("visao", "first"), qtde_aberta=("qtde_aberta", "sum"), pedidos=("nro_pedido", "nunique"))
    t = agrup.merge(prod, on="cod_produto", how="inner")
    t = t[t["disponivel"].round(4) > 0].copy()
    t["produto"] = t["produto"].where(t["produto"].ne("NÃO INFORMADO"), t["produto_estoque"])
    t = t.drop(columns=["produto_estoque", "familia_estoque", "unidade_estoque"])
    t[deps] = t[deps].fillna(0.0)
    t = t.sort_values(["vendedor", "disponivel", "cliente"], ascending=[True, False, True])
    return t.reset_index(drop=True), deps
