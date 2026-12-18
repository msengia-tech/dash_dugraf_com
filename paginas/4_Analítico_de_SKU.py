# paginas/4_Analítico_de_SKU.py
# "Analítico de SKU", para o gerente de operações: quanto sai de cada SKU (por cliente e mês),
# qual Bobina Ideal comprar para produzi-lo com a menor perda e um farol que compara a média de
# saída com o estoque disponível (onde comprar para não faltar e onde sobra estoque).
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from auth.acesso import origens_permitidas
from components.header import show_header
from data.loaders import (carregar_estoque, carregar_pedidos_estoque, carregar_produtos, carregar_saidas_sku,
                          usando_demo)
from transforms.analitico_sku import (FAROIS, ParametrosFarol, cadastro, compra_por_bobina, farol_por_sku,
                                      meses_disponiveis, rotulo_mes, saidas_por_cliente, serie_mensal)
from utils.formats import fmt_num

show_header("ANALÍTICO DE SKU")
st.logo("assets/logo_dugraf_branco.png", size="large")

# Brasil: Senior (saídas, estoque, Bobina Ideal e farol). México: JetAccess + histórico do MxApp,
# por enquanto só as saídas (sem estoque do México no banco, o farol e a compra por bobina ficam de fora).
origens = origens_permitidas()
PAISES = {"BRASIL": "Brasil (Senior)", "MEXICO": "México (JetAccess)"}
paises = [p for p in PAISES if p in origens]
if not paises:
    st.info("Esta página mostra as saídas do Brasil e do México, que não estão liberadas para você.")
    st.stop()
pais = (st.sidebar.radio("País", paises, format_func=PAISES.get, horizontal=True) if len(paises) > 1
        else paises[0])
mx = pais == "MEXICO"

if usando_demo():
    st.warning("Modo de teste: produtos, clientes, saídas e estoque abaixo são FICTÍCIOS.", icon="🧪")

produtos, erro_pro = carregar_produtos(pais)
saidas, erro_sai = carregar_saidas_sku(pais)
if mx:
    estoque, erro_est = pd.DataFrame(columns=["cod_produto", "produto", "unidade", "familia", "tipo",
                                              "disponivel", "carregado_em"]), None
    abertos = None
else:
    estoque, erro_est = carregar_estoque()
if produtos is None or saidas is None or estoque is None:
    arquivos = ("`carga_mexico.py`" if mx else
                "`carga_senior.py`, `senior_produtos.sql` e `senior_saidas_sku.sql`")
    st.error(
        "Ainda não há saídas por SKU (ou o cadastro de produtos) no banco do painel. Copie para o PC da carga "
        f"os arquivos novos da pasta `carga` ({arquivos}), rode a carga uma vez e abra esta página de novo.\n\n"
        f"Detalhe técnico: `{erro_pro or erro_sai or erro_est}`"
    )
    st.stop()
if not mx:
    abertos, _ = carregar_pedidos_estoque()
prod = cadastro(produtos, estoque, saidas)

NUM = "#,##0.##"


def _n(v, fmt: str = NUM) -> str:
    # " " e não "": com texto vazio a tabela do Streamlit mostra "None" na célula
    return " " if v is None or pd.isna(v) else fmt_num(v, fmt=fmt)


def _clientes_no_periodo(codigos) -> int:
    """Clientes distintos que compraram algum destes SKUs no período escolhido."""
    s = saidas[saidas["cod_produto"].isin(set(codigos))]
    mes = pd.PeriodIndex.from_fields(year=s["ano"].astype(int), month=s["mes"].astype(int), freq="M")
    return int(s.loc[(mes >= ini) & (mes <= fim), "cod_cliente"].nunique())


def _data(d) -> str:
    return f"{d:%d/%m/%Y}" if d is not None and pd.notna(d) else ""


# ---------------------------------------------------------------- filtros
st.sidebar.header("Período das saídas")
meses = meses_disponiveis(saidas)
mes_atual = pd.Timestamp.today().to_period("M")
fim_padrao = mes_atual - 1 if mes_atual - 1 in meses else meses[-1]
ini_padrao = max(meses[0], fim_padrao - 11)
ini, fim = st.sidebar.select_slider(
    "De / até (mês)", options=meses, value=(ini_padrao, fim_padrao), format_func=rotulo_mes,
    help="As médias de saída são calculadas neste período. O padrão são os últimos 12 meses fechados "
         "(o mês corrente ainda está pela metade e puxaria a média para baixo).")
n_meses = len(pd.period_range(ini, fim, freq="M"))
st.sidebar.caption(f"{n_meses} {'mês' if n_meses == 1 else 'meses'}: média mensal = total do período ÷ {n_meses}.")
comp_ini, comp_fim = st.sidebar.select_slider(
    "Período comparativo (mês)", options=meses, value=(max(meses[0], fim_padrao - 2), fim_padrao),
    format_func=rotulo_mes,
    help="Segunda média de saída, para comparar com a do período (ex.: os últimos 3 meses, ou os mesmos "
         "meses do ano passado). Pode ficar dentro ou fora do período acima.")
n_comp = len(pd.period_range(comp_ini, comp_fim, freq="M"))
txt_comp = (rotulo_mes(comp_ini) if comp_ini == comp_fim else f"{rotulo_mes(comp_ini)} a {rotulo_mes(comp_fim)}")
st.sidebar.caption(f"Média comparativa = total de {txt_comp} ÷ {n_comp}.")

st.sidebar.header("Filtros")
escolhas: dict[str, list[str]] = {}
filtrado = prod
filtros_prod = (("familia", "Produto (família)"), ("modelo", "Tipo" if mx else "Modelo"))
if not mx:
    filtros_prod += (("bobina_ideal", "Bobina ideal"),)
for coluna, rotulo in filtros_prod:
    opcoes = sorted(v for v in filtrado[coluna].dropna().unique() if v)
    escolha = st.sidebar.multiselect(rotulo, opcoes, placeholder="Todos")
    if escolha:
        filtrado = filtrado[filtrado[coluna].isin(escolha)]
        escolhas[rotulo] = escolha
busca = st.sidebar.text_input("SKU (descrição ou código)", placeholder="Ex.: 1.96MM ou P0006")
if busca.strip():
    termo = busca.strip().upper()
    filtrado = filtrado[filtrado["produto"].str.upper().str.contains(termo, regex=False)
                        | filtrado["cod_produto"].str.upper().str.contains(termo, regex=False)]
    escolhas["SKU"] = [busca.strip()]
skus = set(filtrado["cod_produto"])

if mx:  # sem estoque do México: o farol não é mostrado, só as médias de saída
    par = ParametrosFarol()
    prazo, seguranca, meses_compra, excesso = par.prazo, par.seguranca, par.meses_compra, par.excesso
else:
    with st.sidebar.expander("⚙️ Regras do farol", expanded=False):
        prazo = st.number_input("Prazo de reposição (meses)", 0.0, 12.0, 2.0, 0.5,
                                help="Tempo entre pedir a bobina e ter o SKU pronto para vender.")
        seguranca = st.number_input("Estoque de segurança (meses)", 0.0, 12.0, 1.0, 0.5)
        meses_compra = st.number_input("Cada compra cobre (meses)", 0.5, 24.0, 3.0, 0.5,
                                       help="Quantos meses de saída a compra sugerida deve cobrir depois de chegar.")
        excesso = st.number_input("Excesso acima de (meses de estoque)", 1.0, 60.0, 6.0, 0.5)
        media = st.radio("Média usada no farol", ["maior", "periodo", "comparativo"], index=0,
                         format_func={"maior": "A maior: período ou comparativo",
                                      "periodo": "Média do período",
                                      "comparativo": "Média do período comparativo"}.get,
                         help="'A maior' é a mais conservadora: se o SKU acelerou no período comparativo, "
                              "o farol já considera.")
    par = ParametrosFarol(prazo=prazo, seguranca=seguranca, meses_compra=meses_compra, excesso=excesso, media=media)

estoque_em = pd.to_datetime(estoque["carregado_em"]).max() if len(estoque) else None
if estoque_em is not None and pd.notna(estoque_em) and estoque_em.tzinfo is not None:
    estoque_em = estoque_em.tz_convert("America/Sao_Paulo")

farol = farol_por_sku(saidas, prod, estoque, abertos, ini, fim, par, comp=(comp_ini, comp_fim))
farol = farol[farol["cod_produto"].isin(skus)]
sel_farol = [] if mx else st.sidebar.multiselect("Farol", FAROIS, placeholder="Todos")
if sel_farol:
    farol = farol[farol["farol"].isin(sel_farol)]
    escolhas["Farol"] = sel_farol

if mx:
    st.caption(
        f"México: saídas = vendas faturadas de {rotulo_mes(ini)} a {rotulo_mes(fim)} (histórico do MxApp + "
        "relatórios do JetAccess), sem descontar devoluções. Medidas e espessura tiradas da descrição do produto; "
        "m² = largura × fibra × quantidade (sem as duas medidas, o m² médio das vendas do SKU). "
        "Modelo e Bobina Ideal não existem no JetAccess. Farol e compra por bobina dependem do estoque do México, "
        "que ainda não chega ao painel.")
else:
    st.caption(
        f"Saídas = vendas faturadas (NF de saída) de {rotulo_mes(ini)} a {rotulo_mes(fim)}, produtos acabados "
        f"(origens 001, 011, 021, 050 e 051). Estoque = disponível para faturar nos depósitos 1-100 e 1-200, "
        f"foto de {_data(estoque_em) or 'data não informada'}"
        f"{f' {estoque_em:%H:%M}' if estoque_em is not None and pd.notna(estoque_em) else ''}. "
        f"Cobertura = estoque ÷ média mensal de saída. Farol: 🔴 cobertura menor que {fmt_num(prazo, fmt=NUM)} "
        f"{'mês' if prazo == 1 else 'meses'} (prazo de reposição), 🟡 menor que {fmt_num(prazo + seguranca, fmt=NUM)} "
        f"(prazo + segurança), 🔵 maior que {fmt_num(excesso, fmt=NUM)}, ⚪ tem estoque e não saiu no período."
    )

# ---------------------------------------------------------------- resumo
if mx:
    c = st.columns(3)
    c[0].metric("SKUs com saída no período", fmt_num(len(farol)))
    c[1].metric("Clientes no período", fmt_num(_clientes_no_periodo(farol["cod_produto"])))
    c[2].metric("Saída média (m²/mês)", _n((farol["media_periodo"] * farol["m2_un"]).sum()))
    (aba_sku,) = st.tabs(["📈 Detalhe do SKU"])
    aba_farol = aba_bobina = None
else:
    cont = farol["farol"].value_counts()
    c = st.columns(6)
    c[0].metric("SKUs analisados", fmt_num(len(farol)))
    for col, f in zip(c[1:], FAROIS):
        col.metric(f, fmt_num(cont.get(f, 0)))
    aba_farol, aba_bobina, aba_sku = st.tabs(
        ["🚦 Farol de criticidade", "🧵 Compra por bobina ideal", "📈 Detalhe do SKU"])
# a tabela completa (dados brutos da planilha) fica sempre visível, abaixo das abas,
# para o gerente conferir o farol a partir das saídas mês a mês
area_saidas = st.container()
data_arq = f"{pd.Timestamp.now(tz='America/Sao_Paulo'):%Y-%m-%d}"


def _csv(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")


# ---------------------------------------------------------------- farol
if aba_farol is not None:
    with aba_farol:
        st.markdown("Um SKU por linha, do mais crítico para o mais folgado. **Sugestão de compra** = "
                    f"({fmt_num(prazo, fmt=NUM)} prazo + {fmt_num(seguranca, fmt=NUM)} segurança + "
                    f"{fmt_num(meses_compra, fmt=NUM)} da compra) × média − estoque, só nos 🔴 e 🟡.")
        cols = {
            "farol": "Farol", "cod_produto": "Cod Prod", "produto": "Desc Prod", "modelo": "Modelo",
            "largura": "Largura", "comprimento": "Fibra", "espessura": "Espessura", "bobina_ideal": "Bobina Ideal",
            "unidade": "UM", "disponivel": "Estoque Disp.", "em_carteira": "Em Carteira",
            "media_periodo": "Média Período", "media_comp": "Média Comparativa", "cobertura": "Cobertura (meses)",
            "falta_prevista": "Falta Prevista", "sugestao": "Sugestão Compra", "sugestao_m2": "Sugestão m²",
            "excesso_qtde": "Excesso", "clientes": "Clientes", "ultima_saida": "Última Saída",
        }
        mostrar = farol[list(cols)].rename(columns=cols)
        # sem estoque e com saída: já está em falta (a data seria hoje)
        mostrar["Falta Prevista"] = farol["falta_prevista"].map(_data).where(
            ~(farol["disponivel"].le(0) & farol["media_ref"].gt(0)), "JÁ EM FALTA")
        num = ["Estoque Disp.", "Em Carteira", "Média Período", "Média Comparativa", "Sugestão Compra", "Sugestão m²",
               "Excesso"]
        # célula vazia: a tabela do Streamlit escreve "None"; medida sem cadastro vira 0 e aparece em branco
        medidas = ["Largura", "Fibra", "Espessura", "Sugestão m²"]
        tela = mostrar.assign(**{c: mostrar[c].fillna(0.0) for c in medidas})
        tela["Cobertura (meses)"] = mostrar["Cobertura (meses)"].map(lambda v: _n(v, "#,##0.0")).replace(" ", "sem saída")
        st.dataframe(
            tela.style.format(_n, subset=[c for c in num if c not in medidas])
            .format(lambda v: _n(v) if v else " ", subset=["Sugestão m²"])
            .format(lambda v: _n(v, "#,##0.000") if v else " ", subset=["Largura", "Fibra"])
            .format(lambda v: _n(v, "#,##0.00") if v else " ", subset=["Espessura"])
            .format(_data, subset=["Última Saída"]),
            hide_index=True, width="stretch", height=520,
            column_config={"Desc Prod": st.column_config.TextColumn(width="large")},
        )
        st.download_button(f"📑 CSV do farol ({len(mostrar)} SKUs)", data=_csv(mostrar.assign(**{
            "Última Saída": mostrar["Última Saída"].map(_data)})),
            file_name=f"Farol_SKU_{data_arq}.csv", mime="text/csv")
        if (farol["farol"] == FAROIS[4]).any():
            st.caption("⚪ Sem saída: SKUs parados entram na gestão de slow moving (próxima etapa).")

# ---------------------------------------------------------------- saídas (o print da planilha)
with area_saidas:
    st.divider()
    st.subheader("📋 Saídas por SKU e cliente (dados brutos)")
    c1, c2, c3 = st.columns([1, 1, 1])
    em_m2 = c1.radio("Mostrar saídas em", ["Quantidade (UM do SKU)", "m²"], horizontal=True) == "m²"
    tabela, rotulos = saidas_por_cliente(saidas[saidas["cod_produto"].isin(skus)], prod, ini, fim, em_m2)
    if tabela.empty:
        st.info("Nenhuma saída no período com esses filtros.")
    else:
        ramos = c2.multiselect("Ramo de atividade", sorted(tabela["segmento"].dropna().unique()),
                               placeholder="Todos")
        if ramos:
            tabela = tabela[tabela["segmento"].isin(ramos)]
        cli = c3.text_input("Cliente (nome ou código)", placeholder="Ex.: GRAFICA ou 1175")
        if cli.strip():
            termo = cli.strip().upper()
            tabela = tabela[tabela["cliente"].str.contains(termo, regex=False) | tabela["cod_cliente"].eq(termo)]
        if sel_farol:
            tabela = tabela[tabela["cod_produto"].isin(farol["cod_produto"])]
        cols = {"segmento": "Ramo de Atividade", "familia": "Produto", "modelo": "Modelo", "cod_produto": "Cod Prod",
                "produto": "Desc Prod", "largura": "Largura", "comprimento": "Fibra", "espessura": "Espessura",
                "bobina_ideal": "Bobina Ideal", "cliente": "Cliente"}
        extra = []
        if not mx:  # farol do SKU em cada linha, para conferir com as saídas
            tabela = tabela.merge(farol[["cod_produto", "farol", "disponivel"]], on="cod_produto", how="left")
            extra = ["farol", "disponivel"]
        mostrar = tabela[list(cols) + rotulos + ["total", "media"] + extra].rename(
            columns={**cols, "total": "Total", "media": "Média Mensal", "farol": "Farol do SKU",
                     "disponivel": "Estoque Disp. do SKU"})
        st.caption(f"{len(mostrar)} linhas (SKU x cliente), {mostrar['Cod Prod'].nunique()} SKUs, "
                   f"{mostrar['Cliente'].nunique()} clientes. Mês em branco = sem saída.")
        # mês sem saída: zero na tabela (ordena certo) e célula em branco na tela, como na planilha
        tela = mostrar.assign(**{r: mostrar[r].fillna(0.0) for r in rotulos})
        st.dataframe(
            tela.style.format(lambda v: _n(v) if v else " ", subset=rotulos)
            .format(_n, subset=["Total", "Média Mensal"] + (["Estoque Disp. do SKU"] if extra else []))
            .format(lambda v: _n(v, "#,##0.000"), subset=["Largura", "Fibra"])
            .format(lambda v: _n(v, "#,##0.00"), subset=["Espessura"]),
            hide_index=True, width="stretch", height=560,
        )
        st.download_button(f"📑 CSV das saídas ({len(mostrar)} linhas)", data=_csv(mostrar),
                           file_name=f"Saidas_SKU_cliente_{data_arq}.csv", mime="text/csv")

# ---------------------------------------------------------------- compra por bobina
if aba_bobina is not None:
    with aba_bobina:
        st.markdown("Soma, em m², a sugestão de compra dos SKUs 🔴 e 🟡 de cada **Bobina Ideal** (a bobina que dá "
                    "menos perda para cortar o SKU), separada por **produto, tipo e espessura**: a mesma largura de "
                    "bobina serve a tipos diferentes. m² de cada SKU = largura × fibra × quantidade.")
        bob = compra_por_bobina(farol)
        if bob.empty:
            st.success("Nenhum SKU pedindo compra com esses filtros e regras.")
        else:
            cols = {"familia": "Produto", "tipo": "Tipo", "espessura": "Espessura", "bobina_ideal": "Bobina Ideal",
                    "desc_bobina_ideal": "Descrição da Bobina", "skus": "SKUs", "comprar_ja": "🔴 Comprar já",
                    "sugestao_m2": "Comprar (m²)", "media_m2": "Saída Média (m²/mês)",
                    "skus_sem_medida": "SKUs sem medida"}
            if not bob["desc_bobina_ideal"].fillna("").astype(str).str.strip().any():
                cols.pop("desc_bobina_ideal")  # a Bobina Ideal não é código de produto: coluna sempre vazia
            mostrar = bob[list(cols)].rename(columns=cols)
            st.dataframe(mostrar.style.format(_n, subset=["Comprar (m²)", "Saída Média (m²/mês)"])
                         .format(lambda v: _n(v, "#,##0.00") if v else " ", subset=["Espessura"]),
                         hide_index=True, width="stretch", height=min(560, 38 + 35 * len(mostrar)))
            if bob["skus_sem_medida"].sum():
                st.caption("SKUs sem medida: sem largura/fibra no cadastro, ficam fora do m² (veja a quantidade no farol).")
            if (bob["bobina_ideal"] == "SEM BOBINA IDEAL").any():
                st.caption("SEM BOBINA IDEAL: SKUs sem o campo Bobina Ideal preenchido no cadastro do produto no Senior.")
            st.download_button("📑 CSV da compra por bobina", data=_csv(mostrar),
                               file_name=f"Compra_por_bobina_{data_arq}.csv", mime="text/csv")

# ---------------------------------------------------------------- detalhe de um SKU
with aba_sku:
    if farol.empty:
        st.info("Nenhum SKU com esses filtros.")
    else:
        TODOS = "__todos__"
        rot = {TODOS: f"Σ Todos os SKUs do filtro, somados ({fmt_num(len(farol))} SKUs)"}
        rot.update(zip(farol["cod_produto"], farol["farol"] + "  " + farol["cod_produto"] + " - " + farol["produto"]))
        d1, d2 = st.columns([3, 1])
        cod = d1.selectbox("SKU", list(rot), format_func=rot.get,
                           help="'Todos' soma as saídas de todos os SKUs que os filtros da barra lateral deixaram.")
        todos = cod == TODOS
        un_linha = "" if todos else (farol.loc[farol["cod_produto"] == cod, "unidade"].iloc[0] or "UM")
        opcoes_un = ["m²"] if todos else [f"Quantidade ({un_linha})", "m²"]
        em_m2 = d2.radio("Mostrar em", opcoes_un, horizontal=True, key=f"un_{len(opcoes_un)}",
                         help="Somando SKUs, só m²: as unidades (peça, rolo, m²) não se somam.") == "m²"
        codigos = list(farol["cod_produto"]) if todos else [cod]
        sel = farol[farol["cod_produto"].isin(codigos)]
        fator = sel["m2_un"].fillna(0.0) if em_m2 else 1.0
        media_per = float((sel["media_periodo"] * fator).sum())
        media_cmp = float((sel["media_comp"] * fator).sum())
        serie = serie_mensal(saidas, codigos, prod, em_m2=em_m2)
        no_periodo = serie["periodo"].between(ini, fim)
        no_comp = serie["periodo"].between(comp_ini, comp_fim)
        cores = ["#1f77b4" if p else ("#ff7f0e" if c else "#c7c7c7") for p, c in zip(no_periodo, no_comp)]
        x = serie["periodo"].map(rotulo_mes)
        fig = go.Figure()
        fig.add_bar(x=x, y=serie["qtde"], name="Saída no mês", marker_color=cores)
        fig.add_scatter(x=x, y=[media_per] * len(serie), mode="lines", name="Média do período",
                        line=dict(color="#d62728", dash="dash"))
        fig.add_scatter(x=x, y=[media_cmp] * len(serie), mode="lines", name=f"Média comparativa ({txt_comp})",
                        line=dict(color="#2ca02c", dash="dot"))
        fig.update_layout(height=380, margin=dict(l=10, r=10, t=30, b=10), legend=dict(orientation="h", y=1.12),
                          yaxis_title="m²" if em_m2 else un_linha, xaxis_type="category")
        st.plotly_chart(fig, width="stretch")
        legenda = ("Barras azuis: período escolhido; laranja: período comparativo fora dele; cinza: fora dos dois. ")
        sem_m2 = int(sel["m2_un"].isna().sum()) if em_m2 else 0
        if sem_m2:
            legenda += f"{sem_m2} SKU(s) sem medida ficam fora do m². "
        if mx:
            m = st.columns(3)
            m[0].metric("Média do período", _n(media_per))
            m[1].metric(f"Média comparativa ({txt_comp})", _n(media_cmp))
            m[2].metric("Clientes no período", fmt_num(_clientes_no_periodo(codigos)))
            st.caption(legenda + "Estoque, cobertura e sugestão de compra aparecem quando o estoque do México "
                       "chegar ao painel.")
            st.stop()
        if todos:
            m = st.columns(4)
            m[0].metric("Média do período (m²/mês)", _n(media_per))
            m[1].metric(f"Média comparativa (m²/mês)", _n(media_cmp))
            m[2].metric("Estoque disponível (m²)", _n((sel["disponivel"].clip(lower=0) * sel["m2_un"].fillna(0)).sum()))
            m[3].metric("Sugestão de compra (m²)", _n(sel["sugestao_m2"].sum()))
            st.caption(legenda)
            st.stop()
        linha = sel.iloc[0]
        m = st.columns(5)
        m[0].metric("Estoque disponível", _n(linha["disponivel"]))
        m[1].metric("Média usada no farol", _n(linha["media_ref"]))
        m[2].metric("Cobertura (meses)", _n(linha["cobertura"], "#,##0.0").strip() or "—")
        em_falta = linha["disponivel"] <= 0 and linha["media_ref"] > 0
        m[3].metric("Falta prevista", "Já em falta" if em_falta else (_data(linha["falta_prevista"]) or "—"))
        m[4].metric("Sugestão de compra", _n(linha["sugestao"]))
        st.caption(legenda + f"Bobina ideal: {linha['bobina_ideal'] or 'não preenchida'}"
                   f"{' - ' + linha['desc_bobina_ideal'] if linha['desc_bobina_ideal'] else ''}.")
