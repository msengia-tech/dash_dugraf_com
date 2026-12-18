# paginas/1_Análise_YTD.py - telas do painel antigo (kpi-dugraf), agora com m² por família
import plotly.express as px
from plotly.subplots import make_subplots
import streamlit as st

from components.pagina import iniciar_pagina
from transforms.kpis import (
    calcular_faturado,
    calcular_variacao_perc,
    m2_por_familia,
    pareto,
    ticket_medio,
)
from utils.formats import fmt_currency, fmt_num, fmt_percent

f = iniciar_pagina("ANÁLISE YTD")
df_p1, df_p2, col, cod, moeda = f["df_p1"], f["df_p2"], f["col_valor"], f["codigo_moeda"], f["moeda"]

# ---------- KPIs ----------
st.subheader(f"KPIs - {f['periodo']} vs {f['periodo_ant'].replace('De', 'de')}")
c1, c2, c3, c4 = st.columns(4)
for c, coluna, codigo in ((c1, "valor_usd", "USD"), (c2, "valor_brl", "BRL")):
    atual, ant = calcular_faturado(df_p2, coluna), calcular_faturado(df_p1, coluna)
    c.metric(f"{'US$' if codigo == 'USD' else 'R$'} Faturado", fmt_currency(atual, codigo),
             fmt_percent(calcular_variacao_perc(atual, ant)))
tm_atual, tm_ant = ticket_medio(df_p2, col), ticket_medio(df_p1, col)
c3.metric(f"Ticket médio por NF ({moeda})", fmt_currency(tm_atual, cod),
          fmt_percent(calcular_variacao_perc(tm_atual, tm_ant)))
nf_atual, nf_ant = df_p2["nota_fiscal"].nunique(), df_p1["nota_fiscal"].nunique()
c4.metric("Notas fiscais", fmt_num(nf_atual), fmt_percent(calcular_variacao_perc(nf_atual, nf_ant)))

st.markdown("**m² por família**")
m2_atual, m2_ant = m2_por_familia(df_p2), m2_por_familia(df_p1)
if m2_atual.empty:
    st.info("Sem m² no período.")
else:
    cols = st.columns(min(len(m2_atual), 4))
    for i, (familia, valor) in enumerate(m2_atual.items()):
        cols[i % len(cols)].metric(
            familia, f"{fmt_num(valor)} m²",
            fmt_percent(calcular_variacao_perc(valor, float(m2_ant.get(familia, 0)))),
        )

st.markdown("---")

# ---------- Pareto ----------
st.subheader(f"Pareto ({moeda}) - {f['periodo']}")


def grafico_pareto(t, por, top=30):
    t = t.head(top)
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_bar(x=t[por], y=t[col], name=moeda, marker_color="#2a6fdb", secondary_y=False)
    fig.add_scatter(x=t[por], y=t["perc_acum"] * 100, name="% acumulado",
                    mode="lines+markers", line_color="#f5a623", secondary_y=True)
    fig.update_yaxes(title_text=moeda, secondary_y=False)
    fig.update_yaxes(title_text="% acumulado", range=[0, 105], autorange=False,
                     ticksuffix="%", showgrid=False, tickmode="array",
                     tickvals=[0, 20, 40, 60, 80, 100], secondary_y=True)
    fig.update_layout(xaxis=dict(tickangle=-45), legend=dict(orientation="h"), margin=dict(t=30),
                      template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    return fig


aba_cli, aba_prod = st.tabs(["Por cliente", "Por produto"])
for aba, por in ((aba_cli, "cliente"), (aba_prod, "produto")):
    with aba:
        t = pareto(df_p2, por, col)
        if t.empty:
            st.info("Sem vendas no período.")
            continue
        a = (t["classe"] == "A").sum()
        st.caption(f"{a} de {len(t)} {por}s fazem 80% do faturamento (classe A).")
        st.plotly_chart(grafico_pareto(t, por), width="stretch", theme=None)

st.markdown("---")

# ---------- Evolução e composição ----------
mensal = df_p2.assign(mes=df_p2["emissao"].dt.to_period("M").dt.to_timestamp())

st.subheader(f"Evolução de m² por família - {f['periodo']}")
m2_mes = mensal.groupby(["mes", "familia"], as_index=False)["m2"].sum()
m2_mes = m2_mes[m2_mes["familia"].isin(m2_mes.groupby("familia")["m2"].sum().loc[lambda s: s > 0].index)]
n_fam = max(m2_mes["familia"].nunique(), 1)
fig = px.line(m2_mes, x="mes", y="m2", color="familia", facet_row="familia", markers=True,
              height=220 * n_fam, labels={"mes": "Mês", "m2": "m²", "familia": "Família"})
fig.update_yaxes(matches=None, title_text="m²")
fig.for_each_annotation(lambda a: a.update(text=a.text.split("=")[-1]))
fig.update_layout(showlegend=False)
st.plotly_chart(fig, width="stretch")
st.caption("Cada família tem o seu próprio gráfico e a sua própria escala de m².")

e, d = st.columns(2)
with e:
    st.subheader(f"Por filial ({moeda}) - {f['periodo']}")
    t = df_p2.groupby("filial", as_index=False)[col].sum()
    st.plotly_chart(px.pie(t, names="filial", values=col, hole=0.4), width="stretch")
with d:
    st.subheader(f"Por segmento ({moeda}) - {f['periodo']}")
    t = df_p2.groupby("segmento", as_index=False)[col].sum()
    st.plotly_chart(px.pie(t, names="segmento", values=col, hole=0.4), width="stretch")

st.subheader(f"Faturamento mensal ({moeda}) - {f['periodo']}")
t = mensal.groupby(["mes", "visao"], as_index=False)[col].sum()
st.plotly_chart(px.bar(t, x="mes", y=col, color="visao",
                       labels={"mes": "Mês", col: moeda, "visao": "Visão"}),
                width="stretch")

st.subheader(f"Faturamento por vendedor ({moeda}) - {f['periodo']}")
st.caption("Cada venda conta para o vendedor ATUAL do cliente (a carteira de hoje), mesmo que outro "
           "vendedor tenha feito a venda. Quem fez cada venda está na coluna \"Vendedor da venda\" abaixo.")
# sem a coluna (servidor ainda com a versão antiga dos módulos em memória): usa o vendedor da venda
vend = "vendedor_atual" if "vendedor_atual" in df_p2.columns else "representante"
t = df_p2.groupby(vend, as_index=False)[col].sum().sort_values(col)
st.plotly_chart(px.bar(t, x=col, y=vend, orientation="h",
                       labels={vend: "", col: moeda}),
                width="stretch")

def _ordem_detalhe(colunas) -> list[str]:
    """Vendedor atual logo depois do vendedor da venda."""
    ordem = [c for c in colunas if c != "vendedor_atual"]
    if "representante" in ordem and "vendedor_atual" in colunas:
        ordem.insert(ordem.index("representante") + 1, "vendedor_atual")
    return ordem


st.markdown("---")
st.subheader(f"Dados detalhados - {f['periodo']}")
st.dataframe(
    df_p2.sort_values("emissao", ascending=False),
    width="stretch", hide_index=True,
    column_config={"emissao": st.column_config.DateColumn("Emissão", format="DD/MM/YYYY"),
                   "representante": "Vendedor da venda", "vendedor_atual": "Vendedor atual"},
    column_order=_ordem_detalhe(df_p2.columns),
)
