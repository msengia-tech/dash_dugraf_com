# paginas/5_Gestão_de_Estoque.py
# "Gestão de estoque": o relatório analítico de estoque que ficava na planilha "Dashboard Gestão de Estoque"
# (Slow Dashboard, Consulta Clientes e Estoque Lista). Idade do estoque a custo médio (CMC) por faixa de dias
# sem movimentação, evolução entre fotos, diagnóstico, slow moving por SKU, separação entre SKUs de estoque e
# sob pedido, e os clientes que já compraram o item parado (ou um parecido).
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from auth.acesso import origens_permitidas
from components.header import show_header
from data.loaders import carregar_cliente_produto, carregar_estoque_fotos, carregar_produtos, usando_demo
from transforms.gestao_estoque import _rs as _rs_texto
from transforms.gestao_estoque import (CRITICA, FAIXAS, POLITICAS, classificar_politica, clientes_exato,
                                       clientes_similares, datas_fotos, diagnostico, evolucao_faixas,
                                       evolucao_por_sku, por_faixa, por_origem, preparar, slow_por_sku)
from utils.formats import fmt_num

show_header("GESTÃO DE ESTOQUE")
st.logo("assets/logo_dugraf_branco.png", size="large")

if "BRASIL" not in origens_permitidas():
    st.info("Esta página mostra o estoque do Brasil, que não está liberado para você.")
    st.stop()
if usando_demo():
    st.warning("Modo de teste: produtos, lotes, custos e clientes abaixo são FICTÍCIOS.", icon="🧪")

N_FOTOS = 12
fotos, erro = carregar_estoque_fotos(N_FOTOS)
if fotos is None or fotos.empty:
    st.error(
        "Ainda não há fotos do estoque por lote no banco do painel. Copie para o PC da carga os arquivos novos "
        "da pasta `carga` (`carga_senior.py`, `senior_estoque_lote.sql`, `senior_estoque_lote_sem_mov_lote.sql`), "
        "rode a carga uma vez e abra esta página de novo. Para trazer o histórico da planilha, use "
        "`importar_historico_estoque.py`.\n\n"
        f"Detalhe técnico: `{erro or 'tabela vazia'}`")
    st.stop()
cli_prod, _ = carregar_cliente_produto()
produtos, _ = carregar_produtos("BRASIL")

CORES = {FAIXAS[0]: "#57bb8a", FAIXAS[1]: "#f6c344", FAIXAS[2]: "#f08a3c", FAIXAS[3]: "#e0453a",
         "Reservado": "#8a8f98"}
ANO = pd.Timestamp.today().year


def _rs(v) -> str:
    return " " if v is None or pd.isna(v) else "R$ " + fmt_num(v, fmt="#,##0")


def _rs_curto(v) -> str:
    """Valor curto para os cartões (R$ 1,13 mi / R$ 369 mil): o valor inteiro fica no ⓘ."""
    return _rs_texto(v, casas_mil=0)


def _delta(v) -> str | None:
    """Variação em R$ para o st.metric: o sinal vem primeiro (o Streamlit pinta a seta por ele)."""
    if v is None or pd.isna(v):
        return None
    return ("+" if v >= 0 else "-") + _rs_curto(abs(v))


def _n(v, fmt: str = "#,##0.##") -> str:
    return " " if v is None or pd.isna(v) else fmt_num(v, fmt=fmt)


def _pct(v) -> str:
    return " " if v is None or pd.isna(v) else fmt_num(v * 100, fmt="#,##0.0") + "%"


def _data(d) -> str:
    return f"{pd.Timestamp(d):%d/%m/%Y}" if d is not None and pd.notna(d) else " "


def _csv(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")


# ---------------------------------------------------------------- barra lateral
st.sidebar.header("Foto do estoque")
datas = datas_fotos(fotos)
data_sel = st.sidebar.selectbox("Data do saldo", datas[::-1], format_func=_data,
                                help="A carga tira uma foto por dia. Depois de 60 dias fica a última de cada semana.")
fotos = fotos[fotos["data_foto"] <= data_sel]

with st.sidebar.expander("⚙️ Estoque × sob pedido", expanded=False):
    ano_desde = st.number_input("Pedidos desde o ano", 2020, ANO, ANO - 1, 1,
                                help="Olha os pedidos de clientes deste ano em diante.")
    min_cli = st.number_input("SKU de estoque: pedido por pelo menos (clientes)", 1, 20, 2, 1)
    st.caption(f"**Estoque**: {min_cli}+ clientes pediram desde {ano_desde}. **Sob pedido**: menos clientes "
               "(item feito para um cliente). **Sem pedido de cliente**: ninguém pediu (matéria-prima, "
               "como bobinas, ou item parado).")
politica = classificar_politica(cli_prod, int(ano_desde), int(min_cli))
base = preparar(fotos, politica)

st.sidebar.header("Filtros")
escolhas: dict[str, list[str]] = {}
for coluna, rotulo in (("origem", "Origem"), ("tipo", "Família / modelo"), ("deposito", "Depósito"),
                       ("nacional_importado", "Nacional / importado"), ("politica", "Estoque × sob pedido")):
    atual = base[base["data_foto"] == data_sel]
    opcoes = sorted(v for v in atual[coluna].dropna().unique() if v)
    escolha = st.sidebar.multiselect(rotulo, opcoes, placeholder="Todos")
    if escolha:
        base = base[base[coluna].isin(escolha)]
        escolhas[rotulo] = escolha
busca = st.sidebar.text_input("Produto (descrição ou código)", placeholder="Ex.: 1.96MM")
if busca.strip():
    t = busca.strip().upper()
    base = base[base["produto"].str.upper().str.contains(t, regex=False)
                | base["cod_produto"].str.upper().str.contains(t, regex=False)]
meta = st.sidebar.number_input("Meta: estoque acima de 90 dias (% do total)", 0.0, 100.0, 20.0, 1.0) / 100

foto = base[base["data_foto"] == data_sel]
datas = datas_fotos(base)
anterior = datas[-2] if len(datas) >= 2 else None
foto_ant = base[base["data_foto"] == anterior] if anterior is not None else None

st.caption(
    f"Saldo de {_data(data_sel)}, a custo médio (CMC × quantidade), todos os depósitos e origens. "
    "Dias sem movimentação = dias desde a última entrada ou saída do lote. O que já está reservado para "
    "pedidos não conta como parado: fica fora das faixas de idade e do slow moving, mas soma no custo total. "
    + (f"Comparação com a foto de {_data(anterior)}. " if anterior is not None else "")
    + ("Filtros: " + "; ".join(k + ": " + ", ".join(v) for k, v in escolhas.items()) + "." if escolhas else ""))

# ---------------------------------------------------------------- KPIs
fx = por_faixa(foto)
fx_ant = por_faixa(foto_ant) if foto_ant is not None else None
reservado = foto["valor_reservado"].sum()
total = fx["valor"].sum() + reservado
total_ant = None if foto_ant is None else fx_ant["valor"].sum() + foto_ant["valor_reservado"].sum()
c = st.columns(6)
c[0].metric("Custo do estoque", _rs_curto(total), help=f"{_rs(total)}, com {_rs(reservado)} reservados para pedidos",
            delta=None if total_ant is None else _delta(total - total_ant), delta_color="inverse")
for col, r in zip(c[1:5], fx.itertuples()):
    d = None if fx_ant is None else r.valor - fx_ant.loc[fx_ant["faixa"] == r.faixa, "valor"].sum()
    col.metric(r.faixa, _rs_curto(r.valor), delta=_delta(d), delta_color="inverse",
               help=f"{_rs(r.valor)}, {_pct(r.pct)} do custo do estoque")
pc = fx.loc[fx["faixa"] == CRITICA, "pct"].iloc[0] if total else 0.0
pc_ant = fx_ant.loc[fx_ant["faixa"] == CRITICA, "pct"].iloc[0] if total_ant else None
c[5].metric("% acima de 90 dias", _pct(pc), help=f"Meta: abaixo de {_pct(meta)}",
            delta=None if pc_ant is None else f"{(pc - pc_ant) * 100:+.2f}".replace(".", ",") + " p.p.",
            delta_color="inverse")

# estoque x sob pedido
pol = foto.groupby("politica")["valor"].sum()
pol_crit = foto[foto["faixa"] == CRITICA].groupby("politica")["valor"].sum()
c = st.columns(4)
c[3].metric("Reservado para pedidos", _rs_curto(reservado), help=f"{_rs(reservado)}: já separado para pedidos, "
            "fora do slow moving", delta=None if foto_ant is None else _delta(reservado - foto_ant["valor_reservado"].sum()))
for col, p in zip(c, POLITICAS):
    col.metric(p, _rs_curto(pol.get(p, 0.0)), help=_rs(pol.get(p, 0.0)))
    col.caption(f"Acima de 90 dias: {_rs(pol_crit.get(p, 0.0))} "
                f"({_pct(pol_crit.get(p, 0.0) / pol.get(p, 1.0) if pol.get(p, 0.0) else 0)})")

aba_global, aba_diag, aba_slow, aba_cli, aba_lista = st.tabs(
    ["📊 Visão global", "🧭 Diagnóstico", "🐢 Slow moving por SKU", "👥 Clientes para o slow", "📋 Lista de estoque"])

# ---------------------------------------------------------------- visão global
with aba_global:
    g1, g2 = st.columns([1, 1.6])
    with g1:
        rotulos = list(fx["faixa"]) + ["Reservado"]
        fig = go.Figure(go.Pie(labels=rotulos, values=list(fx["valor"]) + [reservado], hole=0.55, sort=False,
                               marker_colors=[CORES[f] for f in rotulos], texttemplate="%{percent:.1%}",
                               hovertemplate="%{label}<br>R$ %{value:,.0f}<extra></extra>"))
        fig.update_layout(title="Custo do estoque por dias sem movimento", height=380, margin=dict(t=50, b=10),
                          legend=dict(orientation="h"), separators=",.")
        st.plotly_chart(fig, width="stretch")
    with g2:
        po = por_origem(foto)
        fig = go.Figure([go.Bar(name=f, y=po.index, x=po[f], orientation="h", marker_color=CORES[f],
                                hovertemplate="%{y}<br>" + f + ": R$ %{x:,.0f}<extra></extra>")
                         for f in FAIXAS + ["Reservado"]])
        fig.update_layout(barmode="stack", title="Custo por origem do produto e faixa de dias sem movimento",
                          height=380, margin=dict(t=50, b=10), yaxis=dict(autorange="reversed"),
                          legend=dict(orientation="h"), separators=",.")
        st.plotly_chart(fig, width="stretch")

    ev = evolucao_faixas(base)
    fig = go.Figure([go.Bar(name=f, x=[_data(d) for d in ev.index], y=ev[f], marker_color=CORES[f],
                            hovertemplate=f + ": R$ %{y:,.0f}<extra></extra>") for f in FAIXAS + ["Reservado"]])
    fig.add_trace(go.Scatter(name="% acima de 90 dias", x=[_data(d) for d in ev.index], y=ev["% crítico"],
                             yaxis="y2", mode="lines+markers+text", line=dict(color="#333", width=3),
                             text=[_pct(v) for v in ev["% crítico"]], textposition="top center",
                             hovertemplate="%{y:.1%}<extra></extra>"))
    fig.add_trace(go.Scatter(name="Meta", x=[_data(d) for d in ev.index], y=[meta] * len(ev), yaxis="y2",
                             mode="lines", line=dict(color="#e0453a", dash="dot")))
    fig.update_layout(barmode="stack", title="Evolução do estoque por idade e % crítico (> 90 dias)", height=420,
                      yaxis=dict(title="Estoque (R$)"), legend=dict(orientation="h"), separators=",.",
                      yaxis2=dict(overlaying="y", side="right", tickformat=".0%", rangemode="tozero",
                                  showgrid=False), margin=dict(t=50, b=10))
    st.plotly_chart(fig, width="stretch")
    tab = ev.reset_index().rename(columns={"data_foto": "Data do saldo"})
    tab["Data do saldo"] = tab["Data do saldo"].map(_data)
    st.dataframe(tab.style.format(_rs, subset=FAIXAS + ["Reservado", "Total"]).format(_pct, subset=["% crítico"]),
                 hide_index=True, width="stretch")
    po_tab = po.reset_index().rename(columns={"origem": "Origem"})
    st.dataframe(po_tab.style.format(_rs, subset=FAIXAS + ["Reservado", "Total"]), hide_index=True, width="stretch")

# ---------------------------------------------------------------- diagnóstico
with aba_diag:
    dg = diagnostico(base, meta)
    d1, d2 = st.columns(2)
    with d1:
        st.subheader("📊 Diagnóstico e alertas")
        for t in dg.alertas:
            st.markdown(f"- {t}")
    with d2:
        st.subheader("🎯 Ações sugeridas")
        for i, t in enumerate(dg.acoes, 1):
            st.markdown(f"{i}. {t}")
    st.caption("Textos gerados automaticamente a partir das duas últimas fotos (na planilha eram escritos à mão). "
               "Respeitam os filtros da barra lateral.")

# ---------------------------------------------------------------- slow moving por SKU
with aba_slow:
    s1, s2 = st.columns([1, 3])
    dias_min = s1.number_input("Dias sem movimento (maior que)", 0, 720, 90, 15)
    n_top = s1.number_input("Mostrar os maiores (SKUs)", 5, 500, 30, 5)
    slow = slow_por_sku(foto, int(dias_min))
    s1.metric("SKUs parados", fmt_num(len(slow)))
    s1.metric("Valor parado", _rs_curto(slow["valor"].sum()), help=_rs(slow["valor"].sum()))
    top = slow.head(int(n_top))
    with s2:
        if top.empty:
            st.info("Nenhum lote parado acima desse número de dias com os filtros atuais.")
        else:
            m2 = top["m2"].fillna(0.0)
            tamanho = 12 + 48 * (m2 / m2.max()) ** 0.5 if m2.max() > 0 else [18] * len(top)
            fig = go.Figure(go.Scatter(
                x=top["dias_medio"], y=top["valor"], mode="markers", text=top["produto"],
                marker=dict(size=tamanho, color=top["valor"], colorscale="OrRd", line=dict(width=1, color="#555")),
                customdata=m2, hovertemplate="%{text}<br>%{x:.0f} dias em média<br>R$ %{y:,.0f}<br>"
                                             "%{customdata:,.1f} m²<extra></extra>"))
            fig.update_layout(title="Valor em estoque × dias sem movimento (tamanho = m²)", height=420,
                              xaxis_title="Dias sem movimento (média dos lotes)", yaxis_title="Valor (R$)",
                              separators=",.", margin=dict(t=50, b=10))
            st.plotly_chart(fig, width="stretch")
    if not top.empty:
        ev_sku = evolucao_por_sku(base, top["cod_produto"].tolist(), int(dias_min))
        datas_ev = [c for c in ev_sku.columns if isinstance(c, pd.Timestamp)]
        tab = top.merge(ev_sku[["status", "ajuste", "evolucao"]], left_on="cod_produto", right_index=True)
        cols = {"cod_produto": "Cód Produto", "produto": "Produto", "origem": "Origem", "tipo": "Família / modelo",
                "politica": "Estoque × sob pedido", "clientes_pedido": "Clientes que pediram", "unidade": "UM",
                "lotes": "Lotes", "qtde": "Qtde livre", "m2": "m²", "dias_medio": "Média dias", "valor": "Valor (R$)",
                "ultima_mov": "Última movimentação", "status": "Status", "ajuste": "% Ajuste",
                "evolucao": f"Evolução ({len(datas_ev)} fotos)"}
        tela = tab[list(cols)].rename(columns=cols)
        tela["Última movimentação"] = tela["Última movimentação"].map(_data)
        st.dataframe(
            tela.style.format(_rs, subset=["Valor (R$)"]).format(_n, subset=["Qtde livre", "m²"])
            .format(lambda v: _n(v, "#,##0"), subset=["Média dias"]).format(_pct, subset=["% Ajuste"]),
            hide_index=True, width="stretch",
            column_config={cols["evolucao"]: st.column_config.LineChartColumn(
                cols["evolucao"], help=" → ".join(_data(d) for d in datas_ev))})
        st.caption("Status e % Ajuste comparam o valor parado na última foto com a anterior. A evolução mostra o "
                   "valor parado (acima do número de dias escolhido) em cada foto.")
        st.download_button("Baixar SKUs parados (CSV)", _csv(slow), f"slow_moving_{data_sel:%Y-%m-%d}.csv",
                           "text/csv")

# ---------------------------------------------------------------- clientes para o slow
with aba_cli:
    st.markdown("**Mesmo SKU**: clientes que já pediram exatamente o item que está parado.")
    k1, k2 = st.columns([1, 3])
    dias_cli = k1.number_input("Parado há mais de (dias)", 0, 720, 60, 15, key="dias_cli")
    ano_cli = k1.number_input("Pedidos desde o ano", 2020, ANO, ANO - 2, 1, key="ano_cli")
    slow_cli = slow_por_sku(foto, int(dias_cli))
    ex = clientes_exato(slow_cli, cli_prod, int(ano_cli))
    with k2:
        if ex.empty:
            st.info("Nenhum cliente pediu os itens parados nesse período.")
        else:
            cols = {"cliente": "Cliente", "cod_cliente": "Cód Cliente", "representante": "Vendedor",
                    "cod_produto": "Cód Produto", "produto": "Produto", "unidade": "UM", "qtde": "Qtde parada",
                    "valor": "Valor parado (R$)", "dias_medio": "Média dias", "pedidos": "Pedidos",
                    "qtde_pedida": "Qtde pedida", "ultimo_pedido": "Último pedido"}
            tela = ex[list(cols)].rename(columns=cols)
            tela["Último pedido"] = tela["Último pedido"].map(_data)
            st.dataframe(tela.style.format(_rs, subset=["Valor parado (R$)"])
                         .format(_n, subset=["Qtde parada", "Qtde pedida"])
                         .format(lambda v: _n(v, "#,##0"), subset=["Média dias"]),
                         hide_index=True, width="stretch", height=360)
            st.download_button("Baixar (CSV)", _csv(tela), f"clientes_slow_{data_sel:%Y-%m-%d}.csv", "text/csv")

    st.divider()
    st.markdown("**Similaridade**: clientes que pediram SKUs do mesmo produto e tipo com medidas que cabem no item "
                "parado (largura e fibra até o tamanho informado), ou seja, que podem ser cortados dele.")
    if produtos is None or produtos.empty:
        st.info("O cadastro dos produtos acabados ainda não está no banco (vem com a carga do Analítico de SKU).")
    else:
        parados = slow_cli.head(200)
        q = st.columns([2, 1, 1, 1, 1])
        item = q[0].selectbox("Partir de um item parado (opcional)", [""] + parados["cod_produto"].tolist(),
                              format_func=lambda c: "Informar à mão" if not c else
                              f"{c} · {parados.loc[parados['cod_produto'] == c, 'produto'].iloc[0]}")
        ref = foto[foto["cod_produto"] == item].iloc[0] if item else None
        familias = sorted(produtos["familia"].dropna().unique())
        fam_pad = ref["familia"] if ref is not None and ref["familia"] in familias else (
            "BLANQUETA" if "BLANQUETA" in familias else familias[0])
        familia = q[1].selectbox("Produto", familias, index=familias.index(fam_pad))
        tipos = sorted(set(produtos.loc[produtos["familia"] == familia, "tipo"].dropna())
                       | set(produtos.loc[produtos["familia"] == familia, "modelo"].dropna()))
        tipo_pad = ref["tipo"] if ref is not None and ref["tipo"] in tipos else ""
        tipo = q[2].selectbox("Tipo / modelo", [""] + tipos, index=([""] + tipos).index(tipo_pad),
                              format_func=lambda t: t or "Todos")
        larg_pad = float(ref["largura"]) if ref is not None and pd.notna(ref["largura"]) and ref["largura"] > 0 else 0.0
        fib_pad = (float(ref["comprimento"]) if ref is not None and pd.notna(ref["comprimento"])
                   and ref["comprimento"] > 0 else 0.0)
        larg = q[3].number_input("Largura até (m)", 0.0, 10.0, larg_pad, 0.01, format="%.3f",
                                 help="0 = qualquer largura")
        fib = q[4].number_input("Fibra até (m)", 0.0, 100.0, fib_pad, 0.01, format="%.3f",
                                help="0 = qualquer fibra (bobina sem comprimento definido)")
        sim = clientes_similares(produtos, cli_prod, foto, familia, tipo or None, larg or None, fib or None,
                                 int(ano_cli))
        if sim.empty:
            st.info("Nenhum cliente pediu SKUs com essas características no período.")
        else:
            cols = {"cliente": "Cliente", "cod_cliente": "Cód Cliente", "representante": "Vendedor",
                    "cod_produto": "Cód Produto", "produto": "Produto", "tipo": "Tipo", "largura": "Largura",
                    "comprimento": "Fibra", "unidade": "UM", "estoque_sku": "Estoque do SKU", "pedidos": "Pedidos",
                    "qtde_pedida": "Qtde pedida", "ultimo_pedido": "Último pedido"}
            tela = sim[list(cols)].rename(columns=cols)
            tela["Último pedido"] = tela["Último pedido"].map(_data)
            st.dataframe(tela.style.format(_n, subset=["Estoque do SKU", "Qtde pedida"])
                         .format(lambda v: _n(v, "#,##0.000"), subset=["Largura", "Fibra"]),
                         hide_index=True, width="stretch", height=360)
            st.caption(f"{sim['cliente'].nunique()} clientes, {sim['cod_produto'].nunique()} SKUs.")
            st.download_button("Baixar (CSV)", _csv(tela), f"clientes_similares_{data_sel:%Y-%m-%d}.csv",
                               "text/csv", key="dl_sim")

# ---------------------------------------------------------------- lista de estoque
with aba_lista:
    l1, l2 = st.columns([1, 3])
    dias_lista = l1.number_input("Só lotes parados há mais de (dias)", 0, 720, 0, 15,
                                 help="0 = todo o estoque. 60 = a antiga aba \"Estoque Lista > 60\".")
    lista = foto[foto["dias_sem_mov"].fillna(10 ** 6) > dias_lista] if dias_lista else foto
    l2.metric("Lotes / valor", f"{fmt_num(len(lista))} · {_rs_curto(lista['valor_total'].sum())}")
    cols = {"deposito": "Depósito", "origem": "Origem", "familia": "Produto", "tipo": "Família / modelo",
            "cod_produto": "Cód Produto", "produto": "Descrição", "politica": "Estoque × sob pedido",
            "nacional_importado": "Nacional / importado", "unidade": "UM", "lote": "Lote", "largura": "Largura",
            "comprimento": "Fibra", "qtde_total": "Quantidade", "qtde_reservada": "Reservada", "m2": "m² livre",
            "cmc": "CMC", "valor_total": "Valor (R$)", "valor": "Valor livre (R$)",
            "ultima_entrada": "Última entrada", "ultima_saida": "Última saída", "dias_sem_mov": "Dias sem mov.",
            "faixa": "Faixa"}
    tela = lista.sort_values("valor_total", ascending=False)[list(cols)].rename(columns=cols)
    for c in ("Última entrada", "Última saída"):
        tela[c] = tela[c].map(_data)
    tela["Faixa"] = tela["Faixa"].astype(str)
    st.dataframe(tela.style.format(_n, subset=["Quantidade", "Reservada", "m² livre", "CMC"])
                 .format(_rs, subset=["Valor (R$)", "Valor livre (R$)"])
                 .format(lambda v: _n(v, "#,##0.000"), subset=["Largura", "Fibra"])
                 .format(lambda v: _n(v, "#,##0"), subset=["Dias sem mov."]),
                 hide_index=True, width="stretch", height=520)
    st.download_button("Baixar lista (CSV)", _csv(tela), f"estoque_{data_sel:%Y-%m-%d}.csv", "text/csv",
                       key="dl_lista")
