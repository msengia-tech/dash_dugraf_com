# data/vendedor_atual.py
# Duas visões do vendedor (decisão do Martinho, 18/12/2026):
#   - histórico: quem fez cada venda (coluna "representante", o vendedor gravado na nota);
#   - análise de negócio (filtros, gráficos por vendedor): o vendedor ATUAL do cliente
#     (coluna "vendedor_atual"), para a venda aparecer na carteira de quem atende o cliente hoje.
#
# De onde vem o vendedor atual, nesta ordem:
#   Brasil: cadastro do cliente no Senior (dim_cliente), pelo código; sem código (histórico do SII),
#           pelo nome do cliente;
#   México: tabela de vendedor por cliente (dim_cliente_mx), quando existir;
#   os dois: se nada acima resolver, o vendedor da nota mais recente do cliente (no México, a última
#           nota do JetAccess, que é o sistema atual).
import pandas as pd

VAZIOS = {"", "NÃO INFORMADO", "NAN", "NONE"}


def _texto(s: pd.Series) -> pd.Series:
    return s.astype("string").str.strip().str.upper()


def _valido(s: pd.Series) -> pd.Series:
    return s.where(~s.fillna("").isin(VAZIOS))


def _codigo(s: pd.Series) -> pd.Series:
    return s.astype("string").str.strip().str.replace(r"\.0$", "", regex=True)


def ultimo_vendedor(vendas: pd.DataFrame) -> pd.Series:
    """(origem, cliente) -> vendedor da nota mais recente do cliente."""
    v = vendas[["origem", "cliente", "representante", "emissao"]].copy()
    v["representante"] = _valido(_texto(v["representante"]))
    v = v.dropna(subset=["representante"]).sort_values("emissao")
    return v.groupby(["origem", "cliente"])["representante"].last()


def incluir_vendedor_atual(vendas: pd.DataFrame, clientes_br: pd.DataFrame | None,
                           clientes_mx: pd.DataFrame | None) -> pd.DataFrame:
    """Acrescenta a coluna vendedor_atual às vendas."""
    df = vendas.copy()
    chave = pd.MultiIndex.from_frame(df[["origem", "cliente"]])
    atual = pd.Series(ultimo_vendedor(df).reindex(chave).to_numpy(), index=df.index, dtype="object")

    br = df["origem"].eq("BRASIL")
    if clientes_br is not None and len(clientes_br) and br.any():
        cad = clientes_br.assign(cod=_codigo(clientes_br["cod_cliente"]), nome=_texto(clientes_br["cliente"]),
                                 vend=_valido(_texto(clientes_br["vendedor"]))).dropna(subset=["vend"])
        por_cod = cad.drop_duplicates("cod").set_index("cod")["vend"]
        nomes_unicos = cad.drop_duplicates("nome", keep=False)  # nome que se repete no cadastro não serve
        por_nome = nomes_unicos.set_index("nome")["vend"]
        do_cad = pd.Series(pd.NA, index=df.index, dtype="object")
        if "cod_cliente" in df:
            do_cad = _codigo(df["cod_cliente"]).map(por_cod).astype("object")
        do_cad = do_cad.fillna(_texto(df["cliente"]).map(por_nome).astype("object"))
        atual = atual.where(~(br & do_cad.notna()), do_cad)

    mx = df["origem"].eq("MEXICO")
    if clientes_mx is not None and len(clientes_mx) and mx.any():
        tab = clientes_mx.assign(nome=_texto(clientes_mx["cliente"]), vend=_valido(_texto(clientes_mx["vendedor"])))
        tab = tab.dropna(subset=["vend"]).drop_duplicates("nome", keep="last").set_index("nome")["vend"]
        da_tab = _texto(df["cliente"]).map(tab).astype("object")
        atual = atual.where(~(mx & da_tab.notna()), da_tab)

    df["vendedor_atual"] = atual.fillna(df["representante"]).fillna("NÃO INFORMADO").astype(str)
    return df


def vendedor_atual_pedidos(pedidos: pd.DataFrame, vendas: pd.DataFrame) -> pd.DataFrame:
    """Pedidos em aberto com o mesmo vendedor atual das vendas do cliente (sem venda: o do pedido)."""
    p = pedidos.copy()
    mapa = vendas.drop_duplicates(["origem", "cliente"]).set_index(["origem", "cliente"])["vendedor_atual"]
    chave = pd.MultiIndex.from_frame(p[["origem", "cliente"]])
    p["vendedor_atual"] = pd.Series(mapa.reindex(chave).to_numpy(), index=p.index).fillna(p["representante"])
    return p
