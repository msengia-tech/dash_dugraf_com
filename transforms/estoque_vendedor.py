# transforms/estoque_vendedor.py
# "Estoque por vendedor": tudo o que há em estoque e quais clientes são potenciais compradores.
# Para cada SKU com estoque disponível, uma linha para CADA cliente que já pediu esse SKU
# (5 clientes do vendedor já pediram o SKU = 5 linhas), com o vendedor do cliente.
# Ordem da planilha: vendedor, maior estoque, cliente.
# Diferença: a planilha pegava o 1º depósito que achava (PROCX); aqui soma os depósitos
# e mostra quanto há em cada um.
import pandas as pd

from data.padronizacao import definir_visao

# Rótulo na tela / CSV / PDF -> coluna
COLUNAS = {
    "Cod Cliente": "cod_cliente",
    "Cliente": "cliente",
    "Vendedor": "vendedor",
    "Cod Produto": "cod_produto",
    "Produto": "produto",
    "Família": "familia",
    "UM": "unidade",
    "Último Pedido": "ultimo_pedido",
    "Qtde Já Pedida": "qtde",
    "Em Aberto": "qtde_aberta",
    "Qtde Estoque Disponível": "disponivel",
}
NUMERICAS = ["Qtde Já Pedida", "Em Aberto", "Qtde Estoque Disponível"]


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


def _codigo(s: pd.Series) -> pd.Series:
    return s.astype("string").str.strip().str.replace(r"\.0$", "", regex=True).fillna("")


def montar_estoque_vendedor(historico: pd.DataFrame, estoque: pd.DataFrame, clientes: pd.DataFrame | None,
                            pedidos_abertos: pd.DataFrame | None, desde_ano: int | None = None
                            ) -> tuple[pd.DataFrame, list[str]]:
    """historico: cliente x produto x ano (fato_cliente_produto). Devolve uma linha por
    cliente x SKU com estoque disponível > 0, com o vendedor do cadastro do cliente."""
    prod, deps = estoque_por_produto(estoque)
    h = historico.copy()
    if desde_ano:
        h = h[h["ano"] >= desde_ano]
    h["cod_cliente"] = _codigo(h["cod_cliente"])
    h["cod_produto"] = h["cod_produto"].astype(str).str.strip()
    h = h.sort_values("ultimo_pedido")
    t = h.groupby(["cod_cliente", "cod_produto"], as_index=False).agg(
        cliente=("cliente", "last"), produto=("produto", "last"), familia=("familia", "last"),
        unidade=("unidade", "last"), representante=("representante", "last"),
        pais_cliente=("pais_cliente", "last"), qtde=("qtde", "sum"), pedidos=("pedidos", "sum"),
        ultimo_pedido=("ultimo_pedido", "max"))
    t = t.merge(prod, on="cod_produto", how="inner")
    t = t[t["disponivel"].round(4) > 0].copy()
    t[deps] = t[deps].fillna(0.0)

    # vendedor = o do cadastro do cliente (como na carteira); sem cadastro, o do último pedido
    t["vendedor"] = t["representante"]
    if clientes is not None and len(clientes):
        cad = clientes.assign(cod_cliente=_codigo(clientes["cod_cliente"])).drop_duplicates("cod_cliente")
        vend = cad.set_index("cod_cliente")["vendedor"].astype(str).str.strip().str.upper()
        vend = vend[~vend.isin(["", "NÃO INFORMADO", "NAN", "NONE"])]
        t["vendedor"] = t["cod_cliente"].map(vend).fillna(t["representante"])

    # quanto o cliente já tem em pedido aberto desse SKU
    t["qtde_aberta"] = 0.0
    if pedidos_abertos is not None and len(pedidos_abertos) and "cod_produto" in pedidos_abertos:
        ab = pedidos_abertos.assign(cod_cliente=_codigo(pedidos_abertos["cod_cliente"]),
                                    cod_produto=pedidos_abertos["cod_produto"].astype("string").str.strip())
        ab = ab.groupby(["cod_cliente", "cod_produto"])["qtde_aberta"].sum()
        idx = pd.MultiIndex.from_frame(t[["cod_cliente", "cod_produto"]])
        t["qtde_aberta"] = ab.reindex(idx).fillna(0.0).to_numpy()

    t["visao"] = definir_visao(t.assign(origem="BRASIL"))
    t = t.sort_values(["vendedor", "disponivel", "cod_produto", "cliente"], ascending=[True, False, True, True])
    return t.reset_index(drop=True), deps
