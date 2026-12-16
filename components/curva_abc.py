# components/curva_abc.py
# "Curva ABC & Pareto da carteira" (aba Analítico de Carteira), no formato da planilha
# Dashboard Performance: período por mês inicial e final, KPIs, resumo por classe e ranking.
# Respeita os filtros da barra lateral (vendedor, região, segmento...).
import datetime

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.gestao_carteira import _compacto
from transforms.gestao_carteira import resumo_abc, ranking_abc
from utils.formats import fmt_currency, fmt_num, fmt_percent

MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto",
         "Setembro", "Outubro", "Novembro", "Dezembro"]
# fundo das classes na tabela (como na planilha) e faixas do gráfico
COR_CLASSE = {"A": "#1e6b3a", "B": "#7a5c00", "C": "#7a2626"}
LINHA = "#338ced"
GRADE = "#303030"


def _estilo_classe(col: pd.Series) -> list[str]:
    return [f"background-color: {COR_CLASSE.get(v, '')}; color: #fff; font-weight: 700; text-align: center"
            for v in col]


def mostrar_curva_abc(tabela: pd.DataFrame, vendas: pd.DataFrame, ano: int, col_valor: str, cod_moeda: str):
    st.subheader("Curva ABC e Pareto da carteira")
    hoje = datetime.date.today()
    ultimo_mes = hoje.month if ano == hoje.year else 12
    c1, c2, c3 = st.columns([1, 1, 2])
    mes_ini = c1.selectbox("Mês inicial", range(1, 13), index=0, format_func=lambda m: MESES[m - 1], key="abc_ini")
    mes_fim = c2.selectbox("Mês final", range(1, 13), index=ultimo_mes - 1,
                           format_func=lambda m: MESES[m - 1], key="abc_fim")
    if mes_fim < mes_ini:
        mes_ini, mes_fim = mes_fim, mes_ini
    c3.markdown("<div style='padding-top:2.1rem'>Regra ABC: <b>A</b> até 80% do faturamento · "
                "<b>B</b> de 80% a 95% · <b>C</b> acima de 95%</div>", unsafe_allow_html=True)

    inicio = pd.Timestamp(ano, mes_ini, 1)
    fim = pd.Timestamp(ano, mes_fim, 1) + pd.offsets.MonthEnd(0)
    r = ranking_abc(tabela, vendas, col_valor, inicio, fim)
    periodo = (f"{MESES[mes_ini - 1]} de {ano}" if mes_ini == mes_fim
               else f"{MESES[mes_ini - 1]} a {MESES[mes_fim - 1]} de {ano}")
    if r.empty:
        st.info(f"Sem faturamento em {periodo.lower()} para esses filtros.")
        return

    total = r["faturamento"].sum()
    a = r[r["classe"] == "A"]
    k = st.columns(4)
    k[0].metric("Faturamento total", _compacto(total, cod_moeda),
                help=f"{fmt_currency(total, cod_moeda)} faturados em {periodo.lower()}.")
    k[1].metric("Clientes ativos", fmt_num(len(r)), help="Clientes com compra no período.")
    k[2].metric("Ticket médio por cliente", fmt_currency(total / len(r), cod_moeda),
                help="Faturamento ÷ clientes com compra no período.")
    k[3].metric(f"Participação classe A ({fmt_num(len(a))} clientes)", fmt_percent(a["faturamento"].sum() / total),
                help=f"{fmt_num(len(a))} clientes, {fmt_percent(len(a) / len(r), fmt='#,##0%')} dos clientes ativos, "
                     "fazem esta parte do faturamento.")

    esq, dir_ = st.columns([1, 1])
    with dir_:
        resumo = resumo_abc(r)
        st.dataframe(
            resumo, hide_index=True, width="stretch",
            column_config={
                "classe": "Classe", "clientes": "Qtd. clientes",
                "faturamento": st.column_config.NumberColumn(f"Faturamento ({'R$' if cod_moeda == 'BRL' else 'US$'})",
                                                             format="localized"),
                "part": st.column_config.NumberColumn("Part. (%)", format="percent"),
                "ticket": st.column_config.NumberColumn("Ticket médio", format="localized"),
            },
        )
    with esq:
        # Pareto: % dos clientes (do maior para o menor) x % acumulado do faturamento
        x = r["ranking"] / len(r) * 100
        fig = go.Figure()
        ini = 0.0
        for classe in ("A", "B", "C"):
            p = r[r["classe"] == classe]
            if p.empty:
                continue
            fim_x = p["ranking"].max() / len(r) * 100
            fig.add_vrect(x0=ini, x1=fim_x, fillcolor=COR_CLASSE[classe], opacity=0.35, line_width=0,
                          annotation_text=classe, annotation_position="top left")
            ini = fim_x
        fig.add_scatter(x=[0, *x], y=[0, *(r["acumulado"] * 100)], mode="lines", line=dict(color=LINHA, width=2),
                        customdata=[["", ""], *r[["cliente", "classe"]].values.tolist()], name="Acumulado",
                        hovertemplate="%{x:.1f}% dos clientes → %{y:.1f}% do faturamento"
                                      "<br>%{customdata[0]} (classe %{customdata[1]})<extra></extra>")
        for y in (80, 95):
            fig.add_hline(y=y, line_dash="dot", line_color="#9c9c9c", line_width=1)
        fig.update_layout(height=300, margin=dict(t=30, l=10, r=10, b=10), showlegend=False)
        fig.update_xaxes(title="% dos clientes (do maior para o menor)", ticksuffix="%", range=[0, 100], gridcolor=GRADE)
        fig.update_yaxes(title="% acumulado do faturamento", ticksuffix="%", range=[0, 101], gridcolor=GRADE)
        st.plotly_chart(fig, width="stretch")

    mostrar = r[["ranking", "cliente", "vendedor", "segmento", "faturamento", "part", "acumulado", "classe"]]
    estilo = (mostrar.style
              .format({"faturamento": lambda v: fmt_num(v, fmt="#,##0.00"),
                       "part": lambda v: fmt_percent(v, fmt="#,##0.00%"),
                       "acumulado": lambda v: fmt_percent(v, fmt="#,##0.00%")})
              .apply(_estilo_classe, subset=["classe"]))
    st.dataframe(
        estilo, hide_index=True, width="stretch", height=420,
        column_config={"ranking": "Ranking", "cliente": "Cliente", "vendedor": "Vendedor", "segmento": "Segmento",
                       "faturamento": f"Faturamento ({'R$' if cod_moeda == 'BRL' else 'US$'})",
                       "part": "Part. %", "acumulado": "Acumulado", "classe": "Classe ABC"},
    )
    csv = r[["ranking", "cod_cliente", "cliente", "vendedor", "segmento", "faturamento", "part", "acumulado",
             "classe"]].to_csv(index=False, sep=";", decimal=",")
    st.download_button("⬇️ Baixar ranking ABC (CSV para Excel)", data=csv.encode("utf-8-sig"),
                       file_name=f"Curva_ABC_{ano}_{mes_ini:02d}-{mes_fim:02d}.csv", mime="text/csv")
