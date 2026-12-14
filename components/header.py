import pandas as pd
import streamlit as st
from pathlib import Path
import base64

from data.loaders import procurar_carga_nova, ultimas_atualizacoes


def show_header(titulo: str = "DASHBOARD DUGRAF - COMERCIAL"):
    st.set_page_config(page_title="Dashboard Dugraf", layout="wide")

    # Caminho do logo local
    logo_path = "assets/logo_dugraf_branco.png"

    def img_to_base64(path):
        p = Path(path)
        if not p.exists():
            return ""
        return base64.b64encode(p.read_bytes()).decode()

    logo_b64 = img_to_base64(logo_path)

    st.markdown(
        f"""
        <style>
        /* Container que ocupa largura inteira e mantém o header */
        .single-row-header {{
            position: relative;
            width: 100%;
            height: 100px; /* ajuste a altura total do header aqui */
            display: flex;
            align-items: center; /* alinha verticalmente o conteúdo ao centro da "linha" */
            justify-content: center; /* centraliza o título horizontalmente */
            background: transparent;
            margin-bottom: 12px;
            padding-top: 4px; /* mantém pequeno espaçamento interno se necessário */
        }}

        /* Título centralizado */
        .single-row-header h1 {{
            margin: 0;
            font-size: 34px;
            font-weight: 700;
            text-align: center;
            z-index: 2; /* fica acima do logo se houver sobreposição */
            color: white; /* ajuste conforme seu background */
        }}

        /* Logo posicionado mais à esquerda e um pouco acima da linha central */
        .single-row-logo {{
            position: absolute;
            left: 12px;  /* distância da borda esquerda — aumente/decrease conforme desejar */
            top: -12px;   /* ajuste para "subir" ou "descer" o logo */
            width: 150px; /* controla o tamanho do logo */
            height: auto;
            z-index: 3;
        }}

        /* Responsividade: reduz tamanho / posicionamento em telas pequenas */
        @media (max-width: 800px) {{
            .single-row-header {{ height: 86px; }}
            .single-row-header h1 {{ font-size: 22px; }}
            .single-row-logo {{ left: 10px; width: 110px; top: -8px; }}
        }}
        @media (max-width: 420px) {{
            .single-row-header {{ height: 90px; }}
            .single-row-header h1 {{ font-size: 18px; }}
            .single-row-logo {{ left: 6px; width: 90px; top: 4px; }}
        }}
        </style>

        <div class="single-row-header">
            <!-- Logo embutido em base64 para carregar localmente -->
            <img class="single-row-logo" src="data:image/png;base64,{logo_b64}" alt="Logo" />
            <h1>{titulo}</h1>
        </div>
        """,
        unsafe_allow_html=True,
    )
    barra_atualizacao()
    # botão na área principal (no celular a barra lateral fica escondida)
    if st.button("🔄 Atualizar dados", key="atualizar_dados",
                 help="Procura uma carga nova no banco agora. Sem carga nova, os números não mudam."):
        procurar_carga_nova()
        st.rerun()


def _fmt_data(t) -> str:
    return "-" if t is None or pd.isna(t) else f"{t:%d/%m/%Y}"


def _fmt_carga(t) -> str:
    return "" if t is None or pd.isna(t) else f" <span class='upd-carga'>(atualizado {t:%d/%m/%Y} às {t:%H:%M}h)</span>"


def barra_atualizacao():
    """Faixa abaixo do título: por país, a data da última venda e do último pedido
    que estão no painel, com a data e hora da carga que os trouxe."""
    dados = ultimas_atualizacoes()
    if not dados:
        return
    blocos = []
    for origem, nome, cor in (("BRASIL", "BRASIL", "#1f4e79"), ("MEXICO", "MÉXICO", "#1e6b3a")):
        d = dados.get(origem) or {}
        if d.get("venda") is None and d.get("pedido") is None:
            continue
        linhas = f"<div><b>Última venda em:</b> {_fmt_data(d.get('venda'))}{_fmt_carga(d.get('carga_vendas'))}</div>"
        if d.get("pedido") is not None:
            linhas += (f"<div><b>Último pedido em:</b> {_fmt_data(d.get('pedido'))}"
                       f"{_fmt_carga(d.get('carga_pedidos'))}</div>")
        blocos.append(f"<div class='upd-bloco'><div class='upd-titulo' style='background:{cor}'>{nome}</div>"
                      f"<div class='upd-corpo'>{linhas}</div></div>")
    if not blocos:
        return
    st.markdown(
        """
        <style>
        .upd-faixa { display: flex; gap: 16px; flex-wrap: wrap; margin: 0 0 16px 0; }
        .upd-bloco { flex: 1 1 320px; border: 1px solid rgba(250,250,250,0.15); border-radius: 6px; overflow: hidden; }
        .upd-titulo { color: white; font-weight: 700; text-align: center; padding: 2px 8px; font-size: 14px; }
        .upd-corpo { padding: 6px 12px; font-size: 14px; line-height: 1.6; }
        .upd-carga { opacity: 0.7; font-size: 13px; }
        </style>
        """
        + f"<div class='upd-faixa'>{''.join(blocos)}</div>",
        unsafe_allow_html=True,
    )

