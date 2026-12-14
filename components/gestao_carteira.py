# components/gestao_carteira.py
# Bloco "Gestão da carteira" da aba Analítico de Carteira: KPIs no topo e gráficos em abas.
# Tudo respeita os filtros da barra lateral (recebe só os clientes filtrados).
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from data.padronizacao import FAMILIA
from transforms.gestao_carteira import (
    curva_abc,
    data_referencia,
    dias_de_compra,
    mix_por_familia,
    perfil_clientes,
    positivacao_mensal,
    resumo_vendedores,
)
from utils.formats import fmt_currency, fmt_num, fmt_percent

# cores (tema escuro do painel): série 1 azul, série 2 laranja, status atenção/risco
AZUL, LARANJA = "#338ced", "#e76624"
ATENCAO, RISCO = "#fbb315", "#dc3c3d"
GRADE = "#303030"
MESES_ABREV = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
MESES_NOME = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
              "setembro", "outubro", "novembro", "dezembro"]


def _pct(v) -> str:
    return "-" if v is None or pd.isna(v) else fmt_percent(float(v))


def _compacto(v: float, cod_moeda: str) -> str:
    """R$ 13,8 mi / R$ 950 mil: cabe no quadro do KPI."""
    simb = "R$" if cod_moeda == "BRL" else "US$"
    if abs(v) >= 1e6:
        return f"{simb} {fmt_num(v / 1e6, fmt='#,##0.0')} mi"
    if abs(v) >= 1e4:
        return f"{simb} {fmt_num(v / 1e3, fmt='#,##0')} mil"
    return fmt_currency(v, cod_moeda)


def _layout(fig, altura=380):
    fig.update_layout(height=altura, margin=dict(t=56, l=10, r=10, b=10),
                      legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title_text=""),
                      hoverlabel=dict(namelength=-1))
    fig.update_xaxes(gridcolor=GRADE)
    fig.update_yaxes(gridcolor=GRADE)
    return fig


def mostrar_gestao(tabela: pd.DataFrame, vendas: pd.DataFrame, ano: int, col_valor: str, cod_moeda: str):
    """tabela = clientes já filtrados (com Total do ano); vendas = vendas ligadas ao cod_cliente."""
    ref = data_referencia(ano)
    cli = tabela[["cod_cliente", "cliente", "vendedor", "segmento", "uf", "regiao", "cidade"]]
    vendas = vendas[vendas["cod_cliente"].isin(cli["cod_cliente"])]
    compras = dias_de_compra(vendas, col_valor, ref)
    perfil = perfil_clientes(cli, compras, ano, ref)
    vendas_ano = vendas[vendas["emissao"].dt.year == ano].assign(
        familia=lambda d: d["familia"].fillna("NÃO INFORMADO").str.upper().replace(FAMILIA))
    n = max(len(perfil), 1)
    mes_nome = MESES_NOME[ref.month - 1]

    # ---------------------------------------------------------------- KPIs
    posit = positivacao_mensal(cli, compras, ano)
    p_ref = posit[(posit["ano"] == ref.year) & (posit["mes"] == ref.month)]["positivacao"].sum()
    # média dos 12 meses anteriores ao mês de referência
    meses_ant = pd.period_range(ref.to_period("M") - 12, ref.to_period("M") - 1, freq="M")
    c12 = compras[compras["emissao"].dt.to_period("M").isin(meses_ant)]
    media_posit = c12.groupby(c12["emissao"].dt.to_period("M"))["cod_cliente"].nunique().reindex(
        meses_ant, fill_value=0).mean() / n
    base_churn = int(perfil["base_churn"].sum())
    churn = perfil["churn"].sum() / base_churn if base_churn else None
    vendido = float(tabela["Total"].sum())
    nfs = int(perfil["nfs_ano"].fillna(0).sum())
    em_risco = perfil[perfil["faixa_risco"] != ""]
    com_compra = int((tabela["Total"].round(2) != 0).sum())

    st.subheader("Gestão da carteira")
    st.caption(f"Data de referência: {ref:%d/%m/%Y}. Cada cliente conta para o vendedor da carteira (cadastro).")
    k = st.columns(5)
    k[0].metric("Clientes na carteira", fmt_num(len(perfil)))
    k[1].metric(f"Com compra em {ano}", fmt_num(com_compra), help="Clientes com venda líquida no ano.")
    k[2].metric("Ativos (12 meses)", _pct(perfil["ativo"].sum() / n),
                help=f"{fmt_num(perfil['ativo'].sum())} clientes compraram nos últimos 12 meses.")
    k[3].metric(f"Positivação de {mes_nome}", _pct(p_ref),
                f"{(p_ref - media_posit) * 100:+.1f}".replace(".", ",") + " p.p. vs média de 12 meses",
                help="% da carteira que comprou no mês, comparado com a média dos 12 meses anteriores.")
    k[4].metric("Churn (12 meses)", _pct(churn), delta_color="inverse",
                help="Dos clientes que compraram entre 24 e 12 meses atrás, % que não compraram mais "
                     f"nos últimos 12 meses ({fmt_num(perfil['churn'].sum())} de {fmt_num(base_churn)}).")
    k = st.columns(5)
    k[0].metric(f"Vendido em {ano}", _compacto(vendido, cod_moeda), help=fmt_currency(vendido, cod_moeda))
    k[1].metric("Ticket médio por NF", fmt_currency(vendido / nfs, cod_moeda) if nfs else "-",
                help="Vendido no ano ÷ notas fiscais do ano.")
    k[2].metric(f"Clientes novos em {ano}", fmt_num(perfil["novo"].sum()),
                help="Primeira compra no ano (sem compras nos 2 anos anteriores).")
    k[3].metric(f"Recuperados em {ano}", fmt_num(perfil["recuperado"].sum()),
                help="Voltaram a comprar no ano depois de 12 meses ou mais sem comprar.")
    k[4].metric("Clientes em risco", fmt_num(len(em_risco)),
                help="Compravam com frequência (3+ meses nos últimos 12) e estão há 60 dias ou mais sem comprar.")

    abas = st.tabs(["Vendedores", "Positivação", "Clientes em risco", "Novos e recuperados",
                    "Concentração (ABC)", "Mix por família", "Regiões"])

    # ---------------------------------------------------------------- vendedores
    with abas[0]:
        r = resumo_vendedores(perfil, vendas_ano, col_valor)
        fig = px.bar(r.sort_values("vendido_ano"), x="vendido_ano", y="vendedor", orientation="h",
                     labels={"vendido_ano": f"Vendido em {ano}", "vendedor": ""},
                     color_discrete_sequence=[AZUL])
        fig.update_traces(hovertemplate="%{y}<br>%{x:,.2f}<extra></extra>", marker_cornerradius=4)
        st.plotly_chart(_layout(fig, max(300, 26 * len(r) + 80)), width="stretch")
        st.dataframe(
            r[["vendedor", "clientes", "pct_ativos", "positivacao_mes", "churn", "vendido_ano",
               "ticket_medio", "top5", "em_risco", "novos", "recuperados"]],
            hide_index=True, width="stretch",
            column_config={
                "vendedor": "Vendedor", "clientes": "Clientes",
                "pct_ativos": st.column_config.ProgressColumn("% ativos (12m)", format="percent", min_value=0, max_value=1),
                "positivacao_mes": st.column_config.ProgressColumn(f"Positivação {MESES_ABREV[ref.month - 1]}", format="percent", min_value=0, max_value=1),
                "churn": st.column_config.NumberColumn("Churn 12m", format="percent"),
                "vendido_ano": st.column_config.NumberColumn(f"Vendido {ano}", format="localized"),
                "ticket_medio": st.column_config.NumberColumn("Ticket médio", format="localized"),
                "top5": st.column_config.NumberColumn("5 maiores clientes", format="percent",
                                                      help="Parte do vendido no ano que vem dos 5 maiores clientes."),
                "em_risco": "Em risco", "novos": "Novos", "recuperados": "Recuperados",
            },
        )
        st.caption("Meta por vendedor ainda não entra: falta saber onde as metas ficam.")

    # ---------------------------------------------------------------- positivação
    with abas[1]:
        fig = go.Figure()
        for a, cor in ((ano - 1, LARANJA), (ano, AZUL)):
            d = posit[posit["ano"] == a].set_index("mes").reindex(range(1, 13))
            if a == ano and ref.year == ano:
                d = d.loc[: ref.month]
            fig.add_scatter(x=[MESES_ABREV[m - 1] for m in d.index], y=d["positivacao"] * 100, name=str(a),
                            mode="lines+markers", line=dict(color=cor, width=2), marker=dict(size=8),
                            hovertemplate=f"{a} %{{x}}: %{{y:.1f}}%<extra></extra>")
        fig.update_yaxes(ticksuffix="%", rangemode="tozero", title="% da carteira que comprou no mês")
        st.plotly_chart(_layout(fig), width="stretch")
        st.caption("Clientes que compraram no mês ÷ clientes na carteira de hoje (com os filtros escolhidos).")

    # ---------------------------------------------------------------- risco
    with abas[2]:
        if em_risco.empty:
            st.info("Nenhum cliente recorrente está há 60 dias ou mais sem comprar.")
        else:
            cont = em_risco.groupby(["vendedor", "faixa_risco"]).size().reset_index(name="clientes")
            fig = px.bar(cont, x="clientes", y="vendedor", color="faixa_risco", orientation="h",
                         labels={"clientes": "Clientes", "vendedor": "", "faixa_risco": ""},
                         color_discrete_map={"Atenção (60 a 89 dias)": ATENCAO, "Risco (90+ dias)": RISCO},
                         category_orders={"faixa_risco": ["Atenção (60 a 89 dias)", "Risco (90+ dias)"]})
            fig.update_traces(marker_line_width=2, marker_line_color="#0e1117")
            fig.update_xaxes(tickformat=",d", dtick=1 if cont.groupby("vendedor")["clientes"].sum().max() <= 10 else None)
            st.plotly_chart(_layout(fig, max(260, 26 * cont["vendedor"].nunique() + 100)), width="stretch")
            lista = em_risco.sort_values("valor_12m", ascending=False)
            st.dataframe(
                lista[["faixa_risco", "cod_cliente", "cliente", "vendedor", "uf", "cidade", "ultima",
                       "dias_sem_compra", "intervalo_medio", "valor_12m"]],
                hide_index=True, width="stretch",
                column_config={
                    "faixa_risco": "Situação", "cod_cliente": "Cód.", "cliente": "Cliente",
                    "vendedor": "Vendedor", "uf": "UF", "cidade": "Cidade",
                    "ultima": st.column_config.DateColumn("Última compra", format="DD/MM/YYYY"),
                    "dias_sem_compra": "Dias sem comprar",
                    "intervalo_medio": st.column_config.NumberColumn("Compra a cada (dias)", format="%.0f"),
                    "valor_12m": st.column_config.NumberColumn("Comprou nos últimos 12m", format="localized"),
                },
            )
            st.caption("Lista de ligação: ordenada por quanto o cliente comprou nos últimos 12 meses.")
        atrasados = perfil[perfil["atrasado"] & (perfil["faixa_risco"] == "")]
        if not atrasados.empty:
            with st.expander(f"Compra atrasada pelo ritmo do próprio cliente ({len(atrasados)})"):
                st.dataframe(
                    atrasados.sort_values("valor_12m", ascending=False)[
                        ["cod_cliente", "cliente", "vendedor", "ultima", "dias_sem_compra", "intervalo_medio", "valor_12m"]],
                    hide_index=True, width="stretch",
                    column_config={
                        "cod_cliente": "Cód.", "cliente": "Cliente", "vendedor": "Vendedor",
                        "ultima": st.column_config.DateColumn("Última compra", format="DD/MM/YYYY"),
                        "dias_sem_compra": "Dias sem comprar",
                        "intervalo_medio": st.column_config.NumberColumn("Compra a cada (dias)", format="%.0f"),
                        "valor_12m": st.column_config.NumberColumn("Comprou nos últimos 12m", format="localized"),
                    },
                )
                st.caption("Clientes que costumam comprar com frequência e já passaram 1,5 vez do intervalo normal deles.")

    # ---------------------------------------------------------------- novos e recuperados
    with abas[3]:
        nr = perfil[perfil["novo"] | perfil["recuperado"]].copy()
        if nr.empty:
            st.info(f"Nenhum cliente novo ou recuperado em {ano}.")
        else:
            nr["tipo"] = nr["novo"].map({True: "Novo", False: "Recuperado"})
            # mês da 1ª compra no ano
            primeiro = (compras[compras["emissao"].dt.year == ano].groupby("cod_cliente")["emissao"].min())
            nr["mes"] = nr["cod_cliente"].map(primeiro).dt.month
            cont = nr.groupby(["mes", "tipo"]).size().reset_index(name="clientes")
            cont["mes_nome"] = cont["mes"].map(lambda m: MESES_ABREV[int(m) - 1])
            fig = px.bar(cont, x="mes_nome", y="clientes", color="tipo", barmode="group",
                         category_orders={"mes_nome": MESES_ABREV, "tipo": ["Novo", "Recuperado"]},
                         labels={"mes_nome": "", "clientes": "Clientes", "tipo": ""},
                         color_discrete_map={"Novo": AZUL, "Recuperado": LARANJA})
            fig.update_traces(marker_cornerradius=4)
            st.plotly_chart(_layout(fig), width="stretch")
            st.dataframe(
                nr.sort_values("valor_ano", ascending=False)[
                    ["tipo", "cod_cliente", "cliente", "vendedor", "uf", "cidade", "valor_ano"]],
                hide_index=True, width="stretch",
                column_config={"tipo": "Tipo", "cod_cliente": "Cód.", "cliente": "Cliente",
                               "vendedor": "Vendedor", "uf": "UF", "cidade": "Cidade",
                               "valor_ano": st.column_config.NumberColumn(f"Comprou em {ano}", format="localized")},
            )

    # ---------------------------------------------------------------- concentração
    with abas[4]:
        abc = curva_abc(perfil)
        if abc.empty:
            st.info(f"Sem vendas em {ano} para esses filtros.")
        else:
            soma = abc.groupby(["vendedor", "classe"])["valor_ano"].sum().reset_index()
            qtd = abc.groupby(["vendedor", "classe"]).size().rename("clientes").reset_index()
            soma = soma.merge(qtd, on=["vendedor", "classe"])
            soma["pct"] = soma["valor_ano"] / soma.groupby("vendedor")["valor_ano"].transform("sum")
            fig = px.bar(soma, x="clientes", y="vendedor", color="classe", orientation="h",
                         custom_data=["pct"],
                         category_orders={"classe": ["A", "B", "C"]},
                         color_discrete_map={"A": "#1757ac", "B": "#519ced", "C": "#9dc8f7"},
                         labels={"clientes": "Clientes com compra no ano", "vendedor": "", "classe": "Classe"})
            fig.update_traces(marker_line_width=2, marker_line_color="#0e1117",
                              hovertemplate="%{y}<br>%{x} clientes<br>%{customdata[0]:.0%} do vendido<extra></extra>")
            fig.update_xaxes(tickformat=",d")
            st.plotly_chart(_layout(fig, max(300, 26 * soma["vendedor"].nunique() + 100)), width="stretch")
            st.caption("Classe A = clientes que somam os primeiros 80% do vendido de cada carteira; "
                       "B = até 95%; C = o resto. Poucos clientes A = carteira concentrada.")

    # ---------------------------------------------------------------- mix
    with abas[5]:
        mix = mix_por_familia(vendas_ano, perfil, col_valor)
        if mix.empty:
            st.info(f"Sem vendas em {ano} para esses filtros.")
        else:
            mix = mix[mix.sum().sort_values(ascending=False).index]
            fig = px.imshow(mix * 100, aspect="auto", text_auto=".0f",
                            color_continuous_scale=["#0e3d7e", "#2370cd", "#6aabf1", "#cce3fd"],
                            labels=dict(color="% do vendido", x="", y=""))
            fig.update_traces(hovertemplate="%{y}<br>%{x}: %{z:.1f}% do vendido<extra></extra>")
            st.plotly_chart(_layout(fig, max(320, 28 * len(mix) + 120)), width="stretch")
            st.caption("Quanto do vendido no ano de cada carteira vem de cada família. Família fraca numa "
                       "carteira e forte nas outras é oportunidade de venda cruzada.")

    # ---------------------------------------------------------------- regiões
    with abas[6]:
        reg = perfil.assign(inativo=~perfil["ativo"]).groupby("uf").agg(
            vendido=("valor_ano", "sum"), clientes=("cod_cliente", "size"), inativos=("inativo", "sum")
        ).reset_index()
        reg["pct_inativos"] = reg["inativos"] / reg["clientes"]
        c1, c2 = st.columns(2)
        fig = px.bar(reg.sort_values("vendido", ascending=False), x="uf", y="vendido",
                     labels={"uf": "", "vendido": f"Vendido em {ano}"}, color_discrete_sequence=[AZUL])
        fig.update_traces(marker_cornerradius=4, hovertemplate="%{x}: %{y:,.2f}<extra></extra>")
        c1.plotly_chart(_layout(fig, 340), width="stretch")
        fig = px.bar(reg.sort_values("inativos", ascending=False), x="uf", y="inativos", custom_data=["pct_inativos"],
                     labels={"uf": "", "inativos": "Clientes sem compra há 12 meses"},
                     color_discrete_sequence=[LARANJA])
        fig.update_traces(marker_cornerradius=4,
                          hovertemplate="%{x}: %{y} inativos (%{customdata[0]:.0%} da UF)<extra></extra>")
        c2.plotly_chart(_layout(fig, 340), width="stretch")
