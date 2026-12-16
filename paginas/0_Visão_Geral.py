# paginas/0_Visão_Geral.py - Visão geral: Brasil x México lado a lado
import pandas as pd
import plotly.express as px
import streamlit as st

from components.pagina import iniciar_pagina
from data.loaders import carregar_peso, carregar_ptax
from transforms.kpis import calcular_faturado, calcular_variacao_perc, m2_por_familia
from utils.formats import fmt_currency, fmt_num, fmt_percent

f = iniciar_pagina("DASHBOARD DUGRAF - VISÃO GERAL", com_pedidos=True)
df_p1, df_p2, col, cod = f["df_p1"], f["df_p2"], f["col_valor"], f["codigo_moeda"]

# ---------------------------------------------------------------- visão do Comercial
ano = f["fim_p2"].year
st.subheader(f"Comercial ({f['moeda']}) - faturado + pedidos colocados - {f['periodo']}")
faturado = calcular_faturado(df_p2, col)
ped = f["pedidos"]
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Faturado", fmt_currency(faturado, cod), help="Período atual escolhido nos filtros.")
if ped is None:
    c2.metric("Pedidos colocados", "-")
    c3.metric("Faturado + Pedidos", "-")
else:
    ped_ano = ped[ped["data_entrega"].dt.year == ano]
    pedidos = calcular_faturado(ped_ano, col)
    c2.metric(f"Pedidos colocados (entrega {ano})", fmt_currency(pedidos, cod),
              help="Pedidos em aberto (situação 1 ou 2, finalidade 1), valor líquido do item, "
                   f"com data de entrega em {ano}. Foto da última carga.")
    c3.metric("Faturado + Pedidos", fmt_currency(faturado + pedidos, cod))

# PTAX média = média simples da PTAX venda de cada dia útil do período atual (Banco Central).
media_ptax = None
ptax = carregar_ptax()
if ptax is not None and not ptax.empty:
    dias = ptax[(ptax["data"] >= pd.Timestamp(f["ini_p2"])) & (ptax["data"] <= pd.Timestamp(f["fim_p2"]))]
    if not dias.empty:
        media_ptax = float(dias["usd_brl"].mean())
ajuda = "Média simples da PTAX venda de cada dia útil do período atual (Banco Central)."
if media_ptax is None:
    ajuda += " A tabela de PTAX ainda não está liberada para o painel."
c4.metric("PTAX média do período", f"R$ {fmt_num(media_ptax, fmt='#,##0.0000')}" if media_ptax else "-", help=ajuda)
usd, usd_ant = calcular_faturado(df_p2, "valor_usd"), calcular_faturado(df_p1, "valor_usd")
c5.metric("Faturado US$ vs período anterior", fmt_currency(usd, "USD"),
          fmt_percent(calcular_variacao_perc(usd, usd_ant)))

if media_ptax is not None:
    with st.expander("Ver câmbio dia a dia do período (PTAX e peso mexicano)"):
        tabela = dias.copy()
        peso, erro_peso = carregar_peso()
        texto = f"Média do período: PTAX venda **R$ {fmt_num(media_ptax, fmt='#,##0.0000')}**"
        if peso is not None and not peso.empty:
            p = peso[(peso["data"] >= pd.Timestamp(f["ini_p2"])) & (peso["data"] <= pd.Timestamp(f["fim_p2"]))]
            tabela = tabela.merge(p, on="data", how="outer")
            if not p.empty:
                texto += f" · peso **{fmt_num(float(p['usd_mxn'].mean()), fmt='#,##0.0000')} MXN por US$**"
        st.markdown(texto)
        if peso is None:
            st.caption(f"Peso mexicano indisponível: `{erro_peso}`")
        st.caption("PTAX: Banco Central do Brasil. Peso: FIX do Banxico na data do DOF (ou Banco Central Europeu, sem token).")
        st.dataframe(tabela.sort_values("data", ascending=False), hide_index=True,
                     column_config={"data": st.column_config.DateColumn("Data", format="DD/MM/YYYY"),
                                    "usd_brl": st.column_config.NumberColumn("PTAX venda (R$/US$)", format="%.4f"),
                                    "usd_mxn": st.column_config.NumberColumn("Peso (MXN/US$)", format="%.4f")})

if f.get("aviso_pedidos"):
    st.caption("Pedidos colocados ainda não aparecem: o painel não conseguiu ler a tabela de pedidos "
               f"(rode a carga e o GRANT do passo a passo). Detalhe: `{f['aviso_pedidos']}`")
elif ped is not None and not ped.empty:
    atualizado = pd.to_datetime(ped["carregado_em"]).max()
    if pd.notna(atualizado):
        if atualizado.tzinfo is not None:
            atualizado = atualizado.tz_convert("America/Sao_Paulo")
        st.caption(f"Carteira de pedidos atualizada em {atualizado:%d/%m/%Y %H:%M}.")
    with st.expander(f"Ver pedidos colocados com entrega em {ano}"):
        tabela = (ped[ped["data_entrega"].dt.year == ano]
                  .groupby(["visao", "nro_pedido", "cliente", "emissao_pedido", "data_entrega"], as_index=False)[col].sum()
                  .sort_values("data_entrega"))
        st.dataframe(tabela, hide_index=True, width="stretch",
                     column_config={"emissao_pedido": st.column_config.DateColumn("Emissão", format="DD/MM/YYYY"),
                                    "data_entrega": st.column_config.DateColumn("Entrega", format="DD/MM/YYYY"),
                                    col: st.column_config.NumberColumn(f["moeda"], format="%.2f")})

st.markdown("---")

st.subheader(f"Faturamento ({f['moeda']}) - {f['periodo']} vs {f['periodo_ant'].replace('De', 'de')}")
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
st.subheader(f"m² por família - {f['periodo']}")
st.caption("m² só se compara dentro da mesma família.")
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
st.subheader(f"Faturamento mensal por visão ({f['moeda']}) - {f['periodo']}")
mensal = df_p2.assign(mes=df_p2["emissao"].dt.to_period("M").dt.to_timestamp())
mensal = mensal.groupby(["mes", "visao"], as_index=False)[col].sum()
fig = px.bar(mensal, x="mes", y=col, color="visao", barmode="group",
             labels={"mes": "Mês", col: f["moeda"], "visao": "Visão"})
st.plotly_chart(fig, width="stretch")

st.subheader(f"Faturamento por família e visão ({f['moeda']}) - {f['periodo']}")
fam = df_p2.groupby(["familia", "visao"], as_index=False)[col].sum().sort_values(col, ascending=False)
fig = px.bar(fam, x="familia", y=col, color="visao", barmode="group",
             labels={"familia": "Família", col: f["moeda"], "visao": "Visão"})
st.plotly_chart(fig, width="stretch")
