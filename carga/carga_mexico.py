"""
Carga das vendas do México (JetAccess) para o banco do painel.

Enquanto o JetAccess não tem API, o Martinho exporta à mão e salva na pasta MX_PASTA (do .env;
padrão C:\\dugraf_carga\\mexico), SEM abrir nem converter:
  - o relatório "Facturación por Producto"   (nome com "invoice_by_product")
  - os catálogos de produtos                  (nomes com "catalog_produzidos" e "catalog_comprados")
A carga pega sempre o arquivo mais novo de cada um.

Regras (iguais à planilha "Dashboard México v01 - JetAccess"):
  - medidas saem da DESCRIÇÃO do catálogo (P = produzidos, C = comprados): "1052x840MM" -> 1,052 x 0,840 m
  - comprado sem "LxC" (rolo): só tem a largura; se a unidade for M2, a quantidade já é o m², senão m² fica em branco
  - Pesos -> US$ e R$ pela cotação do peso do Banco Central do Brasil; US$ -> R$ pela PTAX; sempre do dia da fatura

Uso:
    python carga_mexico.py --teste   -> só confere e salva teste_mexico.csv
    python carga_mexico.py           -> grava no banco (troca as faturas do período do relatório)
"""
import argparse
import datetime as dt
import os
import re
import sys
import warnings
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

from carga_senior import COLUNAS_FATO, PASTA, ler_ptax, log

warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")

RE_LXC = re.compile(r"(\d+(?:\.\d+)?)\s*[xX]\s*(\d+(?:\.\d+)?)")
RE_MM = re.compile(r"(?:^|.*\D)(\d+(?:\.\d+)?)\s*[mM]{2}")
FAMILIA_MX = {"MANTILLA": "BLANQUETA", "PLACA": "CHAPA"}


def _pasta() -> Path:
    return Path(os.environ.get("MX_PASTA", "").strip().strip('"') or PASTA / "mexico")


def _mais_novo(trecho: str) -> Path:
    achados = [p for p in _pasta().glob(f"*{trecho}*") if p.suffix.lower() in (".xls", ".xlsx")]
    if not achados:
        raise SystemExit(f"Não achei em {_pasta()} nenhum .xls/.xlsx com '{trecho}' no nome.")
    return max(achados, key=lambda p: p.stat().st_mtime)


def ler_relatorio(caminho: Path) -> tuple[pd.DataFrame, dt.date | None, dt.date | None]:
    """Relatório do JetAccess: cabeçalho com Desde/Hasta e a tabela começando na linha 'Moneda'."""
    bruto = pd.read_excel(caminho, header=None, dtype=object)
    primeira = bruto.iloc[:, 0].astype(str).str.strip()
    linha = primeira.index[primeira.eq("Moneda")][0]
    desde = hasta = None
    for _, r in bruto.iloc[:linha].iterrows():
        valores = [str(v).strip() for v in r.tolist()]
        for i, v in enumerate(valores[:-1]):
            if v.startswith("Desde"):
                desde = pd.to_datetime(valores[i + 1], dayfirst=True).date()
            if v.startswith("Hasta"):
                hasta = pd.to_datetime(valores[i + 1], dayfirst=True).date()
    df = bruto.iloc[linha + 1:].copy()
    df.columns = [str(c).strip() for c in bruto.iloc[linha]]
    df = df[df["Factura"].notna() & df["Producto"].notna()].reset_index(drop=True)
    return df, desde, hasta


def ler_catalogo(caminho: Path) -> pd.DataFrame:
    c = pd.read_excel(caminho, dtype=object)
    c.columns = [str(x).strip() for x in c.columns]
    return c[["Producto", "Descripción", "SubLínea de Producto", "Unidad"]].rename(
        columns={"Descripción": "desc_catalogo", "SubLínea de Producto": "sublinea", "Unidad": "unidad"})


def medidas(desc, codigo: str) -> tuple[float | None, float | None]:
    desc = "" if pd.isna(desc) else str(desc)
    m = RE_LXC.search(desc)
    if m:
        return float(m.group(1)) / 1000, float(m.group(2)) / 1000
    if codigo.startswith("C"):
        m = RE_MM.match(desc)
        if m:
            return float(m.group(1)) / 1000, None
    return None, None


def ler_peso_bcb(ini: dt.date, fim: dt.date) -> pd.DataFrame:
    """Cotação de venda do peso mexicano em R$ (boletim de fechamento do Banco Central do Brasil)."""
    url = ("https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
           "CotacaoMoedaPeriodo(moeda=@moeda,dataInicial=@dataInicial,dataFinalCotacao=@dataFinalCotacao)")
    params = {"@moeda": "'MXN'", "@dataInicial": f"'{(ini - dt.timedelta(days=10)):%m-%d-%Y}'",
              "@dataFinalCotacao": f"'{fim:%m-%d-%Y}'", "$format": "json",
              "$select": "cotacaoVenda,dataHoraCotacao,tipoBoletim"}
    r = requests.get(url, params=params, timeout=60)
    r.raise_for_status()
    t = pd.DataFrame(r.json()["value"])
    t["data"] = pd.to_datetime(t["dataHoraCotacao"]).dt.normalize()
    fech = t[t["tipoBoletim"].str.lower().eq("fechamento")]
    t = (fech if not fech.empty else t).groupby("data", as_index=False)["cotacaoVenda"].last()
    return t.rename(columns={"cotacaoVenda": "mxn_brl"})


def transformar(df: pd.DataFrame, catalogo: pd.DataFrame, ptax: pd.DataFrame, peso: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["Producto"] = df["Producto"].astype(str).str.strip()
    catalogo = catalogo.assign(Producto=catalogo["Producto"].astype(str).str.strip()).drop_duplicates("Producto")
    df = df.merge(catalogo, on="Producto", how="left")
    sem_cat = df["desc_catalogo"].isna()
    if sem_cat.any():
        log.warning("Produtos fora dos catálogos (m² em branco; exporte os catálogos de novo): %s",
                    ", ".join(sorted(df.loc[sem_cat, "Producto"].unique())))

    for c in ("Cantidad", "Importe"):
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)
    med = [medidas(d, c) for d, c in zip(df["desc_catalogo"], df["Producto"])]
    df["ancho"] = [a for a, _ in med]
    df["largo"] = [b for _, b in med]
    df["m2"] = pd.to_numeric(df["ancho"]) * pd.to_numeric(df["largo"]) * df["Cantidad"]
    em_m2 = df["unidad"].fillna("").astype(str).str.upper().str.replace("²", "2").str.strip().eq("M2")
    df.loc[df["m2"].isna() & em_m2, "m2"] = df["Cantidad"]
    sem_m2 = df["m2"].isna() & df["Grupo"].astype(str).str.upper().isin(FAMILIA_MX)
    if sem_m2.any():
        log.info("Itens sem m² (descrição sem medidas): %s",
                 ", ".join(sorted(df.loc[sem_m2, "Producto"].unique())))

    df["emissao"] = pd.to_datetime(df["Fecha"], dayfirst=True).dt.normalize()
    df = df.sort_values("emissao")
    df = pd.merge_asof(df, ptax.sort_values("data"), left_on="emissao", right_on="data", direction="backward")
    df = pd.merge_asof(df.drop(columns=["data"]), peso.sort_values("data"), left_on="emissao", right_on="data",
                       direction="backward")
    moeda = df["Moneda"].astype(str).str.upper().str.strip()
    em_dolar = moeda.str.startswith("USD") | moeda.str.startswith("DOL")
    df["valor_brl"] = df["Importe"].where(em_dolar, 0) * df["usd_brl"] + df["Importe"].where(~em_dolar, 0) * df["mxn_brl"]
    df["valor_brl"] = df["valor_brl"].round(2)
    df["taxa_usd"] = df["usd_brl"]
    df["valor_usd"] = (df["valor_brl"] / df["taxa_usd"]).round(2)
    df.loc[em_dolar, "valor_usd"] = df.loc[em_dolar, "Importe"].round(2)

    df["origem"] = "MEXICO"
    df["sistema_fonte"] = "JETACCESS"
    df["filial"] = "MÉXICO"
    df["nota_fiscal"] = df["Factura"].astype(str).str.strip()
    df = df.sort_values(["nota_fiscal", "Producto"], kind="stable")
    df["chave_item"] = df["nota_fiscal"] + "|" + (df.groupby("nota_fiscal").cumcount() + 1).astype(str)
    df["cliente"] = df["Cliente"]
    df["pais_cliente"] = "MÉXICO"
    df["representante"] = df["Vendedor"]
    df["segmento"] = "NÃO INFORMADO"
    df["familia"] = df["Grupo"].astype(str).str.upper().str.strip().replace(FAMILIA_MX)
    df["tipo"] = df["sublinea"].fillna(df["Grupo"])
    df["produto"] = df["desc_catalogo"].fillna(df["Descripción"])
    df["qtde"] = df["Cantidad"]
    df["unidade"] = df["unidad"]
    df["emissao"] = df["emissao"].dt.date
    for c in ("cliente", "representante", "segmento", "familia", "tipo", "produto", "unidade"):
        df[c] = df[c].fillna("NÃO INFORMADO").astype(str).str.strip().str.upper()
    return df[COLUNAS_FATO]


def gravar(fato: pd.DataFrame, desde: dt.date, hasta: dt.date, inicio: dt.datetime) -> None:
    from sqlalchemy import create_engine, text

    url = os.environ["PAINEL_URL"].strip().strip("'\"")
    for prefixo in ("postgresql://", "postgres://"):
        if url.startswith(prefixo):
            url = "postgresql+psycopg2://" + url[len(prefixo):]
    engine = create_engine(url, pool_pre_ping=True)
    with engine.begin() as conn:
        # troca só o período que o relatório cobre (Desde/Hasta); o que é mais antigo fica
        conn.execute(text("DELETE FROM fato_vendas WHERE sistema_fonte = 'JETACCESS' AND emissao BETWEEN :a AND :b"),
                     {"a": desde, "b": hasta})
        fato.to_sql("fato_vendas", conn, if_exists="append", index=False, method="multi", chunksize=2000)
        conn.execute(
            text("INSERT INTO log_carga (fonte, data_ini, linhas, inicio) VALUES ('JETACCESS', :d, :n, :i)"),
            {"d": desde, "n": len(fato), "i": inicio},
        )
    log.info("Banco do painel: %s itens do México (JetAccess, %s a %s) gravados", len(fato), desde, hasta)


def main() -> int:
    load_dotenv(PASTA / ".env")
    p = argparse.ArgumentParser(description="México (JetAccess) -> banco do painel")
    p.add_argument("--teste", action="store_true", help="só confere e salva um CSV; não grava no banco")
    a = p.parse_args()
    inicio = dt.datetime.now(dt.timezone.utc)
    try:
        arq = _mais_novo("invoice_by_product")
        log.info("México: lendo %s", arq.name)
        df, desde, hasta = ler_relatorio(arq)
        catalogo = pd.concat([ler_catalogo(_mais_novo("catalog_produzidos")),
                              ler_catalogo(_mais_novo("catalog_comprados"))])
        fechas = pd.to_datetime(df["Fecha"], dayfirst=True)
        desde = desde or fechas.min().date()
        hasta = hasta or fechas.max().date()
        ptax = ler_ptax(desde, max(hasta, fechas.max().date()))
        peso = ler_peso_bcb(desde, max(hasta, fechas.max().date()))
        fato = transformar(df, catalogo, ptax, peso)
        resumo = fato.assign(mes=pd.to_datetime(fato["emissao"]).dt.strftime("%Y-%m")).groupby("mes").agg(
            itens=("valor_usd", "size"), dolares=("valor_usd", "sum"), reais=("valor_brl", "sum"), m2=("m2", "sum"))
        log.info("México de %s a %s, por mês:\n%s", desde, hasta, resumo.round(2).to_string())
        if a.teste:
            saida = PASTA / "teste_mexico.csv"
            fato.to_csv(saida, index=False, sep=";", decimal=",", encoding="utf-8-sig")
            log.info("TESTE: %s itens salvos em %s (nada foi gravado no banco)", len(fato), saida)
        else:
            gravar(fato, desde, hasta, inicio)
        return 0
    except SystemExit as e:
        log.error(str(e))
        return 1
    except Exception:
        log.exception("A carga do México falhou")
        return 1


if __name__ == "__main__":
    sys.exit(main())
