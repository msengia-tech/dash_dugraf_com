# utils/pdf_estoque.py
# PDF do "Estoque por vendedor": o que cada vendedor tem em pedidos em aberto e já há em estoque.
import io
import zipfile

import pandas as pd
from babel.numbers import format_decimal
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from transforms.estoque_vendedor import COLUNAS, NUMERICAS
from utils.pdf_carteira import COR, LISTRA, _esc, _logo, nome_arquivo

# largura relativa de cada coluna de texto
LARGURAS = {"Cod Cliente": 22, "Cliente": 78, "Vendedor": 48, "Cod Produto": 40, "Produto": 116,
            "Família": 34, "UM": 14, "Último Pedido": 30}


def _num(v: float) -> str:
    return format_decimal(v or 0.0, locale="pt_BR", format="#,##0.##")


def gerar_pdf(tabela: pd.DataFrame, *, depositos: list[str], extraido_em: pd.Timestamp,
              estoque_em: pd.Timestamp | None, filtros: str = "") -> bytes:
    tabela = tabela.assign(ultimo_pedido=pd.to_datetime(tabela["ultimo_pedido"]).dt.strftime("%d/%m/%Y").fillna(""))
    pagina = landscape(A4)
    fonte = 6.2
    margem = 8 * mm
    texto = list(LARGURAS)
    nums = NUMERICAS + depositos
    larguras = [LARGURAS[c] for c in texto] + [28] * len(nums)
    escala = (pagina[0] - 2 * margem) / sum(larguras)
    larguras = [w * escala for w in larguras]

    st_txt = ParagraphStyle("t", fontName="Helvetica", fontSize=fonte, leading=fonte + 1.4)
    st_cab = ParagraphStyle("c", parent=st_txt, fontName="Helvetica-Bold", textColor=colors.white)
    st_cab_num = ParagraphStyle("cn", parent=st_cab, alignment=2)
    titulos = {"Cod Cliente": "Cód.", "Cod Produto": "Cód. Produto", "Qtde Estoque Disponível": "Estoque Disp.",
               "Último Pedido": "Últ. Pedido", "Qtde Já Pedida": "Já Pedido"}
    linhas = [[Paragraph(titulos.get(c, c), st_cab) for c in texto]
              + [Paragraph(titulos.get(c, c), st_cab_num) for c in nums]]
    cabe = [w - 4.5 for w in larguras[: len(texto)]]

    def _celula(v, largura):
        s = "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v)
        return s if stringWidth(s, "Helvetica", fonte) <= largura else Paragraph(_esc(s), st_txt)

    colunas = [COLUNAS[c] for c in texto] + [COLUNAS.get(c, c) for c in nums]
    for r in tabela[colunas].itertuples(index=False):
        linhas.append([_celula(v, w) for v, w in zip(r[: len(texto)], cabe)] + [_num(v) for v in r[len(texto):]])

    n = len(texto)
    estilo = [
        ("BACKGROUND", (0, 0), (-1, 0), COR),
        ("FONTSIZE", (0, 0), (-1, -1), fonte),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTNAME", (n + 2, 1), (n + 2, -1), "Helvetica-Bold"),
        ("ALIGN", (n, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#C9D3DA")),
        ("TOPPADDING", (0, 0), (-1, -1), 1.6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1.6),
        ("LEFTPADDING", (0, 0), (-1, -1), 2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
    ]
    estilo += [("BACKGROUND", (0, i), (-1, i), LISTRA) for i in range(2, len(linhas), 2)]
    t = LongTable(linhas, colWidths=larguras, repeatRows=1)
    t.setStyle(TableStyle(estilo))

    extraido = f"{extraido_em:%d/%m/%Y %H:%M}"
    data_est = f"{estoque_em:%d/%m/%Y %H:%M}" if estoque_em is not None else "não informada"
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
        c.setFont("Helvetica-Bold", 15)
        c.drawCentredString(larg / 2, alt - 11 * mm, "ESTOQUE POR VENDEDOR")
        c.setFont("Helvetica", 8)
        c.drawCentredString(larg / 2, alt - 16 * mm,
                            "O que há em estoque disponível e os clientes que já pediram cada produto")
        if filtros:
            c.setFont("Helvetica", 7)
            c.drawCentredString(larg / 2, alt - 20.5 * mm, filtros[:160])
        c.setFont("Helvetica", 7.5)
        c.drawRightString(larg - margem, alt - 9 * mm, f"Data do estoque: {data_est}")
        c.drawRightString(larg - margem, alt - 13.5 * mm, f"Data da extração: {extraido}")
        c.setFillColor(colors.HexColor("#666666"))
        c.setFont("Helvetica", 6.5)
        c.drawString(margem, 5 * mm, "Dugraf - uso interno. Estoque disponível = estoque - reserva - bloqueio.")
        c.drawRightString(larg - margem, 5 * mm, f"Página {doc.page}")
        c.restoreState()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=pagina, leftMargin=margem, rightMargin=margem,
                            topMargin=altura_cab + 4 * mm, bottomMargin=10 * mm,
                            title="Estoque por vendedor", author="Dugraf")
    doc.build([Spacer(1, 1), t], onFirstPage=_cabecalho, onLaterPages=_cabecalho)
    return buf.getvalue()


def gerar_zip_por_vendedor(tabela: pd.DataFrame, **kwargs) -> bytes:
    """Um PDF por vendedor, num .zip."""
    data = f"{kwargs['extraido_em']:%Y-%m-%d}"
    outros = kwargs.pop("filtros", "")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for vendedor, parte in tabela.groupby("vendedor", sort=True):
            filtros = f"Vendedor: {vendedor}" + (f"  |  {outros}" if outros else "")
            z.writestr(nome_arquivo("Estoque_por_vendedor", vendedor, data), gerar_pdf(parte, filtros=filtros, **kwargs))
    return buf.getvalue()
