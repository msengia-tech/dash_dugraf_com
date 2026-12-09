# Home.py - Visão geral: Brasil x México lado a lado
import plotly.express as px
import streamlit as st

from components.pagina import iniciar_pagina
from transforms.kpis import calcular_faturado, calcular_variacao_perc, m2_por_familia
from utils.formats import fmt_currency, fmt_num, fmt_percent

f = iniciar_pagina("DASHBOARD DUGRAF - VISÃO GERAL")
df_p1, df_p2, col, cod = f["df_p1"], f["df_p2"], f["col_valor"], f["codigo_moeda"]

st.subheader(f"Faturamento ({f['moeda']}) - período atual vs anterior")
origens = sorted(set(df_p2["origem"]) | set(df_p1["origem"]))
cols = st.columns(len(origens) + 1)
for c, origem in zip(cols, origens):
    atual = calcular_faturado(df_p2[df_p2["origem"] == origem], col)
    ant = calcular_faturado(df_p1[df_p1["origem"] == origem], col)
    c.metric(origem, fmt_currency(atual, cod), fmt_percent(calcular_variacao_perc(atual, ant)))
if len(origens) > 1:
    atual, ant = calcular_faturado(df_p2, col), calcular_faturado(df_p1, col)
    cols[-1].metric("GRUPO", fmt_currency(atual, cod), fmt_percent(calcular_variacao_perc(atual, ant)))

st.markdown("---")
st.subheader("m² por família (só se compara dentro da mesma família)")
m2 = (
    df_p2.groupby(["familia", "origem"])["m2"].sum().unstack(fill_value=0)
    .loc[lambda t: t.sum(axis=1) > 0]
)
if m2.empty:
    st.info("Sem m² no período.")
else:
    for familia in m2_por_familia(df_p2).index:
        linha = m2.loc[familia]
        cs = st.columns(len(linha) + 1)
        cs[0].markdown(f"**{familia}**")
        for c, (origem, valor) in zip(cs[1:], linha.items()):
            c.metric(f"{origem}", f"{fmt_num(valor)} m²")

st.markdown("---")
st.subheader(f"Faturamento mensal por origem ({f['moeda']})")
mensal = df_p2.assign(mes=df_p2["emissao"].dt.to_period("M").dt.to_timestamp())
mensal = mensal.groupby(["mes", "origem"], as_index=False)[col].sum()
fig = px.bar(mensal, x="mes", y=col, color="origem", barmode="group",
             labels={"mes": "Mês", col: f["moeda"], "origem": "Origem"})
st.plotly_chart(fig, width="stretch")

st.subheader(f"Faturamento por família e origem ({f['moeda']})")
fam = df_p2.groupby(["familia", "origem"], as_index=False)[col].sum().sort_values(col, ascending=False)
fig = px.bar(fam, x="familia", y=col, color="origem", barmode="group",
             labels={"familia": "Família", col: f["moeda"], "origem": "Origem"})
st.plotly_chart(fig, width="stretch")
