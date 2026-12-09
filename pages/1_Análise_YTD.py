# pages/1_Análise_YTD.py - telas do painel antigo (kpi-dugraf), agora com m² por família
import plotly.express as px
import plotly.graph_objects as go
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
st.subheader("KPIs - período atual vs anterior")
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
st.subheader(f"Pareto (período atual, {moeda})")


def grafico_pareto(t, por, top=30):
    t = t.head(top)
    fig = go.Figure()
    fig.add_bar(x=t[por], y=t[col], name=moeda, marker_color="#2a6fdb")
    fig.add_scatter(x=t[por], y=t["perc_acum"] * 100, name="% acumulado",
                    yaxis="y2", mode="lines+markers", line_color="#f5a623")
    fig.update_layout(
        yaxis=dict(title=moeda),
        yaxis2=dict(title="% acumulado", overlaying="y", side="right", range=[0, 105]),
        xaxis=dict(tickangle=-45), legend=dict(orientation="h"), margin=dict(t=30),
    )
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
        st.plotly_chart(grafico_pareto(t, por), width="stretch")

st.markdown("---")

# ---------- Evolução e composição ----------
mensal = df_p2.assign(mes=df_p2["emissao"].dt.to_period("M").dt.to_timestamp())

st.subheader("Evolução de m² por família (período atual)")
m2_mes = mensal[mensal["m2"] > 0].groupby(["mes", "familia"], as_index=False)["m2"].sum()
fig = px.line(m2_mes, x="mes", y="m2", color="familia", markers=True,
              labels={"mes": "Mês", "m2": "m²", "familia": "Família"})
fig.update_yaxes(matches=None)
st.plotly_chart(fig, width="stretch")
st.caption("Cada família tem sua própria escala de m²; compare a tendência, não o tamanho entre famílias.")

e, d = st.columns(2)
with e:
    st.subheader(f"Por filial ({moeda})")
    t = df_p2.groupby("filial", as_index=False)[col].sum()
    st.plotly_chart(px.pie(t, names="filial", values=col, hole=0.4), width="stretch")
with d:
    st.subheader(f"Por segmento ({moeda})")
    t = df_p2.groupby("segmento", as_index=False)[col].sum()
    st.plotly_chart(px.pie(t, names="segmento", values=col, hole=0.4), width="stretch")

st.subheader(f"Faturamento mensal ({moeda})")
t = mensal.groupby(["mes", "origem"], as_index=False)[col].sum()
st.plotly_chart(px.bar(t, x="mes", y=col, color="origem",
                       labels={"mes": "Mês", col: moeda, "origem": "Origem"}),
                width="stretch")

st.subheader(f"Faturamento por representante ({moeda})")
t = df_p2.groupby("representante", as_index=False)[col].sum().sort_values(col)
st.plotly_chart(px.bar(t, x=col, y="representante", orientation="h",
                       labels={"representante": "", col: moeda}),
                width="stretch")

st.markdown("---")
st.subheader("Dados detalhados (período atual)")
st.dataframe(
    df_p2.sort_values("emissao", ascending=False),
    width="stretch", hide_index=True,
    column_config={"emissao": st.column_config.DateColumn("Emissão", format="DD/MM/YYYY")},
)
