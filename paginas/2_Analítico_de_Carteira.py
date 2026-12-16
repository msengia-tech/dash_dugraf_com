# paginas/2_Analítico_de_Carteira.py
# "Relatório Analítico de Carteira" da planilha: um cliente por linha (cadastro do Senior,
# sem os clientes do representante 1 "própria empresa"), com as vendas do ano mês a mês.
# A tabela filtrada vira PDF para mandar a cada vendedor.
import datetime

import pandas as pd
import streamlit as st

from auth.acesso import origens_permitidas
from components.header import show_header
from data.loaders import (
    carregar_clientes,
    carregar_vendas_carteira,
    ultima_atualizacao_vendas,
    usando_demo,
)
from components.curva_abc import mostrar_curva_abc
from components.gestao_carteira import mostrar_gestao
from transforms.carteira import COLUNAS_CADASTRO, MESES, ligar_clientes, montar_carteira, preparar_clientes
from utils.formats import fmt_num
from utils.pdf_carteira import gerar_pdf, gerar_zip_por_vendedor, nome_arquivo

show_header("ANALÍTICO DE CARTEIRA")
st.logo("assets/logo_dugraf_branco.png", size="large")
origens = origens_permitidas()

if usando_demo():
    st.warning("Modo de teste: clientes e números abaixo são FICTÍCIOS.", icon="🧪")

cli, erro = carregar_clientes()
if cli is None:
    st.error(
        "Ainda não há cadastro de clientes no banco do painel. Rode a carga do Senior uma vez "
        "(no PC da carga: `rodar_carga.bat --desde 2026-01-01`) e abra esta página de novo.\n\n"
        f"Detalhe técnico: `{erro}`"
    )
    st.stop()

cli = preparar_clientes(cli)
cli = cli[cli["visao"].isin(origens)]
if cli.empty:
    st.info("Seu acesso não inclui clientes do Brasil nem da LATAM.")
    st.stop()

# ---------------------------------------------------------------- filtros
hoje = datetime.date.today()
st.sidebar.header("Filtros")
c1, c2 = st.sidebar.columns(2)
ano = c1.selectbox("Ano das vendas", list(range(hoje.year, 2019, -1)))
moeda = c2.radio("Moeda", ["R$", "US$"], horizontal=True)
col_valor, cod_moeda = ("valor_brl", "BRL") if moeda == "R$" else ("valor_usd", "USD")

vendas = ligar_clientes(cli, carregar_vendas_carteira(ano))
tabela = montar_carteira(cli, vendas, col_valor, ano)

escolhas: dict[str, list[str]] = {}
for coluna, rotulo in (
    ("vendedor", "Vendedor"),
    ("regiao", "Região"),
    ("uf", "Estado (UF)"),
    ("cidade", "Cidade"),
    ("segmento", "Segmento"),
    ("pais", "País"),
):
    opcoes = sorted(tabela[coluna].dropna().unique())
    escolha = st.sidebar.multiselect(rotulo, opcoes, placeholder="Todos")
    if escolha:
        tabela = tabela[tabela[coluna].isin(escolha)]
        escolhas[rotulo] = escolha

busca = st.sidebar.text_input("Cliente (nome, código ou CNPJ)", placeholder="Ex.: GRAFICA ou 1175")
if busca.strip():
    termo = busca.strip().upper()
    digitos = "".join(ch for ch in termo if ch.isdigit())
    achou = tabela["cliente"].str.contains(termo, regex=False) | tabela["cod_cliente"].eq(termo)
    if len(digitos) >= 4:
        achou |= tabela["cnpj"].str.replace(r"\D", "", regex=True).str.contains(digitos, regex=False)
    tabela = tabela[achou]

compra = st.sidebar.radio("Compras no ano", ["Todos", "Com compra", "Sem compra"], horizontal=True)
if compra == "Com compra":
    tabela = tabela[tabela["Total"].round(2) != 0]
elif compra == "Sem compra":
    tabela = tabela[tabela["Total"].round(2) == 0]

tabela = tabela.reset_index(drop=True)

# ---------------------------------------------------------------- resumo
extraido_em = pd.Timestamp.now(tz="America/Sao_Paulo").floor("min")
atualizado_em = ultima_atualizacao_vendas()
txt_atualizado = f"{atualizado_em:%d/%m/%Y %H:%M}" if atualizado_em is not None else "não informada"
st.caption(f"Vendas de {ano} em {moeda} (com IPI, já descontadas as devoluções). "
           f"Última atualização de vendas: {txt_atualizado}.")

if tabela.empty:
    st.info("Nenhum cliente com esses filtros.")
else:
    mostrar_gestao(tabela, vendas, ano, col_valor, cod_moeda)
    st.markdown("---")
    mostrar_curva_abc(tabela, vendas, ano, col_valor, cod_moeda)
    st.markdown("---")

st.subheader("Clientes da carteira")

# ---------------------------------------------------------------- tabela
rotulos = {v: k for k, v in COLUNAS_CADASTRO.items()}
mostrar = tabela[list(COLUNAS_CADASTRO.values()) + MESES + ["Total"]].rename(columns=rotulos)


def _destaque_zero(col: pd.Series) -> list[str]:
    return ["background-color: #f4cccc; color: #000; font-weight: 600" if round(v, 2) == 0 else "font-weight: 600"
            for v in col]


def _fmt_valor(v: float) -> str:
    return fmt_num(v, fmt="#,##0.00")


estilo = mostrar.style.format(_fmt_valor, subset=MESES + ["Total"]).apply(_destaque_zero, subset=["Total"])
st.dataframe(estilo, hide_index=True, width="stretch", height=560)

# ---------------------------------------------------------------- PDF
@st.cache_data(ttl=600, show_spinner="Gerando o PDF...")
def _pdf(tabela: pd.DataFrame, filtros: str, **kwargs) -> bytes:
    return gerar_pdf(tabela, filtros=filtros, **kwargs)


@st.cache_data(ttl=600, show_spinner="Gerando um PDF por vendedor...")
def _zip(tabela: pd.DataFrame, filtros: str, **kwargs) -> bytes:
    return gerar_zip_por_vendedor(tabela, filtros=filtros, **kwargs)


st.subheader("Baixar em PDF")
filtros_txt = "  |  ".join(f"{k}: {', '.join(v)}" for k, v in escolhas.items())
if busca.strip():
    filtros_txt += ("  |  " if filtros_txt else "") + f"Cliente: {busca.strip()}"
if compra != "Todos":
    filtros_txt += ("  |  " if filtros_txt else "") + compra
filtros_sem_vendedor = "  |  ".join(
    p for p in filtros_txt.split("  |  ") if p and not p.startswith("Vendedor:"))

layout = st.radio(
    "Formato", ["completo", "resumido"], horizontal=True,
    format_func=lambda x: {"completo": "Completo (A3, com endereço e contatos)",
                           "resumido": "Resumido (A4, sem endereço)"}[x],
)
if tabela.empty:
    st.info("Nenhum cliente com esses filtros.")
else:
    kwargs = dict(ano=ano, moeda=moeda, extraido_em=extraido_em, atualizado_em=atualizado_em, layout=layout)
    data = f"{extraido_em:%Y-%m-%d}"
    b1, b2 = st.columns(2)
    vendedores = tabela["vendedor"].unique()
    titulo = vendedores[0] if len(vendedores) == 1 else ""
    nome_pdf = nome_arquivo("Analitico_Carteira", titulo, str(ano), data)
    rotulo_pdf = f"📄 PDF da tabela filtrada ({len(tabela)} clientes)"
    if len(tabela) <= 800:  # rápido: o PDF já fica pronto para baixar
        b1.download_button(rotulo_pdf, data=_pdf(tabela, filtros_txt, **kwargs), file_name=nome_pdf,
                           mime="application/pdf", type="primary", width="stretch")
    else:  # carteira grande: só gera quando pedir (pode levar uns 20 segundos)
        assinatura_pdf = (tuple(tabela["cod_cliente"]), filtros_txt, ano, moeda, layout)
        if b1.button(f"Preparar {rotulo_pdf}", type="primary", width="stretch"):
            st.session_state["pdf_carteira"] = (assinatura_pdf, _pdf(tabela, filtros_txt, **kwargs))
        pronto_pdf = st.session_state.get("pdf_carteira")
        if pronto_pdf and pronto_pdf[0] == assinatura_pdf:
            b1.download_button("⬇️ Baixar o PDF", data=pronto_pdf[1], file_name=nome_pdf,
                               mime="application/pdf", width="stretch")
    if len(vendedores) > 1:
        # o .zip só é montado quando pedido (é o mais demorado); muda o filtro, pede de novo
        assinatura = (tuple(tabela["cod_cliente"]), filtros_sem_vendedor, ano, moeda, layout)
        if b2.button(f"🗂️ Preparar um PDF por vendedor ({len(vendedores)} vendedores)", width="stretch"):
            st.session_state["zip_carteira"] = (assinatura, _zip(tabela, filtros_sem_vendedor, **kwargs))
        pronto = st.session_state.get("zip_carteira")
        if pronto and pronto[0] == assinatura:
            b2.download_button(
                "⬇️ Baixar .zip com os PDFs", data=pronto[1],
                file_name=f"Analitico_Carteira_por_vendedor_{ano}_{data}.zip",
                mime="application/zip", width="stretch",
            )
    st.caption("Clientes em vermelho não compraram no ano. A data da extração é a hora em que o PDF foi gerado.")
