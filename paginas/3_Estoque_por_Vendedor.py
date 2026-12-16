# paginas/3_Estoque_por_Vendedor.py
# "Estoque por vendedor" (antes no Excel/planilha): tudo o que há em estoque disponível e,
# para cada vendedor, os clientes que já pediram cada SKU (potenciais compradores).
# A tabela filtrada vira CSV ou PDF (um PDF por vendedor, num .zip).
import pandas as pd
import streamlit as st

from auth.acesso import origens_permitidas
from components.header import show_header
from data.loaders import (carregar_cliente_produto, carregar_clientes, carregar_estoque,
                          carregar_pedidos_estoque, usando_demo)
from transforms.estoque_vendedor import COLUNAS, NUMERICAS, estoque_por_produto, montar_estoque_vendedor
from utils.formats import fmt_num
from utils.pdf_carteira import nome_arquivo
from utils.pdf_estoque import gerar_pdf, gerar_zip_por_vendedor

show_header("ESTOQUE POR VENDEDOR")
st.logo("assets/logo_dugraf_branco.png", size="large")
origens = origens_permitidas()

if usando_demo():
    st.warning("Modo de teste: clientes, produtos e quantidades abaixo são FICTÍCIOS.", icon="🧪")

estoque, erro_est = carregar_estoque()
historico, erro_hist = carregar_cliente_produto()
if estoque is None or historico is None:
    st.error(
        "Ainda não há estoque (ou histórico de pedidos por cliente) no banco do painel. Copie para o PC "
        "da carga os arquivos novos da pasta `carga` (`carga_senior.py`, `senior_estoque.sql` e "
        "`senior_cliente_produto.sql`), rode a carga uma vez e abra esta página de novo.\n\n"
        f"Detalhe técnico: `{erro_est or erro_hist}`"
    )
    st.stop()
clientes, _ = carregar_clientes()
abertos, _ = carregar_pedidos_estoque()

anos = sorted(int(a) for a in historico["ano"].dropna().unique())
st.sidebar.header("Filtros")
desde = st.sidebar.selectbox("Clientes que pediram desde", anos, index=0) if anos else None
tabela, depositos = montar_estoque_vendedor(historico, estoque, clientes, abertos, desde)
tabela = tabela[tabela["visao"].isin(origens)]
estoque_em = pd.to_datetime(estoque["carregado_em"]).max() if len(estoque) else None
if estoque_em is not None and pd.notna(estoque_em) and estoque_em.tzinfo is not None:
    estoque_em = estoque_em.tz_convert("America/Sao_Paulo")

# ---------------------------------------------------------------- filtros
escolhas: dict[str, list[str]] = {}
for coluna, rotulo in (("vendedor", "Vendedor"), ("familia", "Família")):
    escolha = st.sidebar.multiselect(rotulo, sorted(tabela[coluna].dropna().unique()), placeholder="Todos")
    if escolha:
        tabela = tabela[tabela[coluna].isin(escolha)]
        escolhas[rotulo] = escolha

dep = st.sidebar.multiselect("Com estoque no depósito", depositos, placeholder="Qualquer depósito",
                             format_func=lambda d: d.replace("Disp. ", ""))
if dep:
    tabela = tabela[(tabela[dep] > 0).any(axis=1)]
    escolhas["Depósito"] = [d.replace("Disp. ", "") for d in dep]

busca_cli = st.sidebar.text_input("Cliente (nome ou código)", placeholder="Ex.: GRAFICA ou 1175")
if busca_cli.strip():
    termo = busca_cli.strip().upper()
    tabela = tabela[tabela["cliente"].str.contains(termo, regex=False) | tabela["cod_cliente"].eq(termo)]
    escolhas["Cliente"] = [busca_cli.strip()]

busca_pro = st.sidebar.text_input("Produto (descrição ou código)", placeholder="Ex.: BLANQUETA ou PBCB")
if busca_pro.strip():
    termo = busca_pro.strip().upper()
    tabela = tabela[tabela["produto"].str.contains(termo, regex=False)
                    | tabela["cod_produto"].str.upper().str.contains(termo, regex=False)]
    escolhas["Produto"] = [busca_pro.strip()]

tabela = tabela.reset_index(drop=True)

# ---------------------------------------------------------------- resumo
extraido_em = pd.Timestamp.now(tz="America/Sao_Paulo").floor("min")
txt_estoque = f"{estoque_em:%d/%m/%Y %H:%M}" if estoque_em is not None and pd.notna(estoque_em) else "não informada"
st.caption(f"Data do estoque: {txt_estoque}. Estoque disponível para faturar (estoque - reserva - bloqueio) "
           f"nos depósitos {', '.join(d.replace('Disp. ', '') for d in depositos)}, com uma linha para cada "
           f"cliente que já pediu o produto desde {desde}. Vendedor = o do cadastro do cliente.")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Vendedores", fmt_num(tabela["vendedor"].nunique()))
c2.metric("Clientes", fmt_num(tabela["cod_cliente"].nunique()))
c3.metric("Produtos em estoque com cliente", fmt_num(tabela["cod_produto"].nunique()))
c4.metric("Linhas (cliente x produto)", fmt_num(len(tabela)))

st.subheader("Produtos em estoque por vendedor")
mostrar_cols = list(COLUNAS) + depositos
mostrar = tabela[[COLUNAS.get(c, c) for c in mostrar_cols]].set_axis(mostrar_cols, axis=1)
numericas = NUMERICAS + depositos
st.dataframe(
    mostrar.style.format(lambda v: fmt_num(v, fmt="#,##0.##"), subset=numericas)
    .format(lambda d: f"{d:%d/%m/%Y}" if pd.notna(d) else "", subset=["Último Pedido"]),
    hide_index=True, width="stretch", height=560,
)

# ---------------------------------------------------------------- downloads
escolhas = {"Pediram desde": [str(desde)], **escolhas}
filtros_txt = "  |  ".join(f"{k}: {', '.join(v)}" for k, v in escolhas.items())
filtros_sem_vendedor = "  |  ".join(f"{k}: {', '.join(v)}" for k, v in escolhas.items() if k != "Vendedor")
data = f"{extraido_em:%Y-%m-%d}"
vendedores = tabela["vendedor"].unique()
titulo = vendedores[0] if len(vendedores) == 1 else ""


@st.cache_data(ttl=600, show_spinner="Gerando o PDF...")
def _pdf(tabela: pd.DataFrame, filtros: str, **kwargs) -> bytes:
    return gerar_pdf(tabela, filtros=filtros, **kwargs)


@st.cache_data(ttl=600, show_spinner="Gerando um PDF por vendedor...")
def _zip(tabela: pd.DataFrame, filtros: str, **kwargs) -> bytes:
    return gerar_zip_por_vendedor(tabela, filtros=filtros, **kwargs)


st.subheader("Baixar")
if tabela.empty:
    st.info("Nenhum produto em estoque com esses filtros.")
else:
    kwargs = dict(depositos=depositos, extraido_em=extraido_em, estoque_em=estoque_em)
    csv = mostrar.assign(**{"Último Pedido": pd.to_datetime(mostrar["Último Pedido"]).dt.strftime("%d/%m/%Y")}).to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")
    b1, b2, b3 = st.columns(3)
    b1.download_button(f"📑 CSV da tabela filtrada ({len(tabela)} linhas)", data=csv,
                       file_name=nome_arquivo("Estoque_por_vendedor", titulo, data).replace(".pdf", ".csv"),
                       mime="text/csv", width="stretch")
    b2.download_button(f"📄 PDF da tabela filtrada", data=_pdf(tabela, filtros_txt, **kwargs),
                       file_name=nome_arquivo("Estoque_por_vendedor", titulo, data),
                       mime="application/pdf", type="primary", width="stretch")
    if len(vendedores) > 1:
        assinatura = (tuple(tabela["cod_cliente"] + "|" + tabela["cod_produto"]), filtros_sem_vendedor)
        if b3.button(f"🗂️ Preparar um PDF por vendedor ({len(vendedores)} vendedores)", width="stretch"):
            st.session_state["zip_estoque"] = (assinatura, _zip(tabela, filtros_sem_vendedor, **kwargs))
        pronto = st.session_state.get("zip_estoque")
        if pronto and pronto[0] == assinatura:
            b3.download_button("⬇️ Baixar .zip com os PDFs", data=pronto[1],
                               file_name=f"Estoque_por_vendedor_{data}.zip", mime="application/zip",
                               width="stretch")

# ---------------------------------------------------------------- estoque completo
with st.expander("Estoque disponível completo (todos os produtos, com ou sem cliente que já pediu)"):
    prod, _ = estoque_por_produto(estoque)
    prod = prod[prod["disponivel"].round(4) > 0].sort_values("disponivel", ascending=False)
    cols = {"cod_produto": "Cod Produto", "produto_estoque": "Produto", "familia_estoque": "Família",
            "unidade_estoque": "UM", "disponivel": "Qtde Estoque Disponível"}
    completo = prod[list(cols) + depositos].rename(columns=cols)
    st.dataframe(completo.style.format(lambda v: fmt_num(v, fmt="#,##0.##"),
                                       subset=["Qtde Estoque Disponível"] + depositos),
                 hide_index=True, width="stretch", height=400)
    st.download_button("📑 CSV do estoque completo",
                       data=completo.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
                       file_name=f"Estoque_disponivel_{data}.csv", mime="text/csv")
