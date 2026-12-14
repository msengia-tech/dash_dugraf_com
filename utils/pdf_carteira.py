# utils/pdf_carteira.py
# PDF do "Analítico de Carteira" (o que vai por e-mail para cada vendedor).
import io
import re
import zipfile
from functools import lru_cache
from pathlib import Path

import pandas as pd
from babel.numbers import format_decimal
from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from transforms.carteira import COLUNAS_CADASTRO, MESES

LOGO = Path(__file__).resolve().parent.parent / "assets" / "logo_dugraf_branco.png"
COR = colors.HexColor("#1F4E5F")        # azul-petróleo do relatório da planilha
ZERO = colors.HexColor("#F4CCCC")       # cliente sem compra no ano (como na planilha)
LISTRA = colors.HexColor("#F3F6F8")
CURTO = {"Cod Cliente": "Cód.", "Estado": "UF", "Complemento": "Compl."}  # títulos no PDF

# Layouts: colunas do cadastro e largura relativa de cada uma
LAYOUTS = {
    "completo": {
        "pagina": landscape(A3), "fonte": 5.6,
        "colunas": {"Cod Cliente": 22, "Cliente": 82, "CNPJ": 64, "Vendedor": 56, "Segmento": 44,
                    "País": 32, "Estado": 14, "Cidade": 52, "Bairro": 42, "Endereço": 70,
                    "Complemento": 32, "CEP": 34, "Fone 1": 50, "Fone 2": 50, "E-mail": 80},
    },
    "resumido": {
        "pagina": landscape(A4), "fonte": 5.4,
        "colunas": {"Cod Cliente": 22, "Cliente": 88, "Vendedor": 50, "Segmento": 40,
                    "Estado": 18, "Cidade": 52, "Fone 1": 46},
    },
}


def _num(v: float) -> str:
    return format_decimal(v or 0.0, locale="pt_BR", format="#,##0.00")


@lru_cache(maxsize=1)
def _logo() -> tuple[ImageReader, float] | None:
    """Logo branco recortado (sem a margem transparente) e a proporção largura/altura."""
    try:
        from PIL import Image

        im = Image.open(LOGO).convert("RGBA")
        caixa = im.getchannel("A").getbbox()
        if caixa:
            im = im.crop(caixa)
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        buf.seek(0)
        return ImageReader(buf), im.width / im.height
    except Exception:
        return None


def gerar_pdf(tabela: pd.DataFrame, *, ano: int, moeda: str, extraido_em: pd.Timestamp,
              atualizado_em: pd.Timestamp | None, filtros: str = "", layout: str = "completo") -> bytes:
    cfg = LAYOUTS[layout]
    pagina = cfg["pagina"]
    fonte = cfg["fonte"]
    margem = 8 * mm
    cad = dict(cfg["colunas"])
    if layout == "completo" and tabela["pais"].nunique() <= 1:
        cad.pop("País")  # carteira só do Brasil: a coluna País não diz nada

    largura_util = pagina[0] - 2 * margem
    larg_valor = 38 if layout == "completo" else 34
    larguras = list(cad.values()) + [larg_valor] * 12 + [larg_valor + 6]
    escala = largura_util / sum(larguras)
    larguras = [w * escala for w in larguras]

    st_txt = ParagraphStyle("t", fontName="Helvetica", fontSize=fonte, leading=fonte + 1.4)
    st_cab = ParagraphStyle("c", parent=st_txt, fontName="Helvetica-Bold", textColor=colors.white)
    st_cab_num = ParagraphStyle("cn", parent=st_cab, alignment=2)

    cab = [Paragraph(CURTO.get(c, c), st_cab) for c in cad] + [Paragraph(m, st_cab_num) for m in MESES + ["Total"]]
    linhas = [cab]
    cabe = [w - 4.5 for w in larguras[: len(cad)]]  # espaço útil da célula (tira o padding)

    def _celula(v, largura):
        # texto que cabe numa linha vai como texto simples (bem mais rápido);
        # só o que não cabe vira parágrafo e quebra a linha
        s = "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v)
        if stringWidth(s, "Helvetica", fonte) <= largura:
            return s
        return Paragraph(_esc(s), st_txt)

    colunas_cad = [COLUNAS_CADASTRO[c] for c in cad]
    for r in tabela[colunas_cad + MESES + ["Total"]].itertuples(index=False):
        texto = [_celula(v, w) for v, w in zip(r[: len(cad)], cabe)]
        linhas.append(texto + [_num(v) for v in r[len(cad):]])
    soma = tabela[MESES + ["Total"]].sum()
    linhas.append([Paragraph(f"<b>TOTAL ({len(tabela)} clientes)</b>", st_txt)] + [""] * (len(cad) - 1)
                  + [_num(soma[m]) for m in MESES] + [_num(soma["Total"])])

    n_cad = len(cad)
    estilo = [
        ("BACKGROUND", (0, 0), (-1, 0), COR),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), fonte),
        ("ALIGN", (n_cad, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("FONTNAME", (-1, 1), (-1, -1), "Helvetica-Bold"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#C9D3DA")),
        ("TOPPADDING", (0, 0), (-1, -1), 1.6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1.6),
        ("LEFTPADDING", (0, 0), (-1, -1), 2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
        ("SPAN", (0, -1), (n_cad - 1, -1)),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#DCE5EA")),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
    ]
    for i, total in enumerate(tabela["Total"].tolist(), start=1):
        if round(total, 2) == 0:
            estilo.append(("BACKGROUND", (-1, i), (-1, i), ZERO))
        if i % 2 == 0:
            estilo.append(("BACKGROUND", (0, i), (-2, i), LISTRA))

    t = LongTable(linhas, colWidths=larguras, repeatRows=1)
    t.setStyle(TableStyle(estilo))

    extraido = f"{extraido_em:%d/%m/%Y %H:%M}"
    atualizado = f"{atualizado_em:%d/%m/%Y %H:%M}" if atualizado_em is not None else "não informada"
    altura_cab = 24 * mm

    def _cabecalho(c, doc):
        c.saveState()
        larg, alt = pagina
        c.setFillColor(COR)
        c.rect(0, alt - altura_cab, larg, altura_cab, stroke=0, fill=1)
        logo = _logo()
        if logo:
            img, prop = logo
            h = 11 * mm
            c.drawImage(img, margem, alt - altura_cab + (altura_cab - h) / 2, width=h * prop, height=h, mask="auto")
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 16)
        c.drawCentredString(larg / 2, alt - 11 * mm, "ANALÍTICO DE CARTEIRA")
        c.setFont("Helvetica", 8.5)
        c.drawCentredString(larg / 2, alt - 16.5 * mm,
                            f"Vendas de {ano} em {moeda} por mês (com IPI, já descontadas as devoluções)")
        if filtros:
            c.setFont("Helvetica", 7.5)
            c.drawCentredString(larg / 2, alt - 20.5 * mm, filtros[:220])
        c.setFont("Helvetica", 8)
        c.drawRightString(larg - margem, alt - 9 * mm, f"Data da extração: {extraido}")
        c.drawRightString(larg - margem, alt - 13.5 * mm, f"Última atualização de vendas: {atualizado}")
        c.setFillColor(colors.HexColor("#666666"))
        c.setFont("Helvetica", 6.5)
        c.drawString(margem, 5 * mm, "Dugraf - uso interno. Clientes em vermelho não compraram no ano.")
        c.drawRightString(larg - margem, 5 * mm, f"Página {doc.page}")
        c.restoreState()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=pagina, leftMargin=margem, rightMargin=margem,
                            topMargin=altura_cab + 4 * mm, bottomMargin=10 * mm,
                            title="Analítico de Carteira", author="Dugraf")
    doc.build([Spacer(1, 1), t], onFirstPage=_cabecalho, onLaterPages=_cabecalho)
    return buf.getvalue()


def _esc(v) -> str:
    s = "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v)
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def nome_arquivo(*partes: str) -> str:
    base = "_".join(p for p in partes if p)
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", base.encode("ascii", "ignore").decode()).strip("_") + ".pdf"


def gerar_zip_por_vendedor(tabela: pd.DataFrame, **kwargs) -> bytes:
    """Um PDF por vendedor, num arquivo .zip, para mandar cada um por e-mail."""
    data = f"{kwargs['extraido_em']:%Y-%m-%d}"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for vendedor, parte in tabela.groupby("vendedor", sort=True):
            outros = kwargs.get("filtros", "")
            filtros = f"Vendedor: {vendedor}" + (f"  |  {outros}" if outros else "")
            pdf = gerar_pdf(parte, filtros=filtros, **{k: v for k, v in kwargs.items() if k != "filtros"})
            z.writestr(nome_arquivo("Analitico_Carteira", vendedor, str(kwargs["ano"]), data), pdf)
    return buf.getvalue()
