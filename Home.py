# Home.py - Visão geral: Brasil x México lado a lado
import plotly.express as px
import streamlit as st

from components.pagina import iniciar_pagina
from transforms.kpis import calcular_faturado, calcular_variacao_perc, m2_por_familia
from utils.formats import fmt_currency, fmt_num, fmt_percent

f = iniciar_pagina("DASHBOARD DUGRAF - VISÃO GERAL")
df_p1, df_p2, col, cod = f["df_p1"], f["df_p2"], f["col_valor"], f["codigo_moeda"]

st.subheader(f"Faturamento ({f['moeda']}) - período atual vs anterior")
visoes = sorted(set(df_p2["visao"]) | set(df_p1["visao"]))
cols = st.columns(len(visoes) + 1)
for c, visao in zip(cols, visoes):
    atual = calcular_faturado(df_p2[df_p2["visao"] == visao], col)
    ant = calcular_faturado(df_p1[df_p1["visao"] == visao], col)
    c.metric(visao, fmt_currency(atual, cod), fmt_percent(calcular_variacao_perc(atual, ant)))
if len(visoes) > 1:
    atual, ant = calcular_faturado(df_p2, col), calcular_faturado(df_p1, col)
    cols[-1].metric("GRUPO", fmt_currency(atual, cod), fmt_percent(calcular_variacao_perc(atual, ant)))

st.markdown("---")
st.subheader("m² por família (só se compara dentro da mesma família)")
m2 = (
    df_p2.groupby(["familia", "visao"])["m2"].sum().unstack(fill_value=0)
    .loc[lambda t: t.sum(axis=1) > 0]
)
if m2.empty:
    st.info("Sem m² no período.")
else:
    for familia in m2_por_familia(df_p2).index:
        linha = m2.loc[familia]
        cs = st.columns(len(linha) + 1)
        cs[0].markdown(f"**{familia}**")
        for c, (visao, valor) in zip(cs[1:], linha.items()):
            c.metric(f"{visao}", f"{fmt_num(valor)} m²")

st.markdown("---")
st.subheader(f"Faturamento mensal por visão ({f['moeda']})")
mensal = df_p2.assign(mes=df_p2["emissao"].dt.to_period("M").dt.to_timestamp())
mensal = mensal.groupby(["mes", "visao"], as_index=False)[col].sum()
fig = px.bar(mensal, x="mes", y=col, color="visao", barmode="group",
             labels={"mes": "Mês", col: f["moeda"], "visao": "Visão"})
st.plotly_chart(fig, width="stretch")

st.subheader(f"Faturamento por família e visão ({f['moeda']})")
fam = df_p2.groupby(["familia", "visao"], as_index=False)[col].sum().sort_values(col, ascending=False)
fig = px.bar(fam, x="familia", y=col, color="visao", barmode="group",
             labels={"familia": "Família", col: f["moeda"], "visao": "Visão"})
st.plotly_chart(fig, width="stretch")
