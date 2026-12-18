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
  - histórico do MxApp (jan/2025 a set/2026): historico_mx_mxapp.csv na mesma pasta, já em US$ (total com IVA)
  - valores COM IVA (16%), que é o que financeiro e comercial acompanham
  - Pesos -> US$ pela cotação do dia (FIX Banxico se houver BANXICO_TOKEN no .env; senão, Banco Central Europeu);
    US$ -> R$ pela PTAX do dia

Uso:
    python carga_mexico.py --teste   -> só confere e salva teste_mexico.csv
    python carga_mexico.py           -> grava no banco (troca as faturas do período do relatório)
"""
import argparse
import datetime as dt
import os
import re
import sys
import unicodedata
import warnings
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

from carga_senior import COLUNAS_FATO, PASTA, ler_ptax, log

warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")

RE_LXC = re.compile(r"(\d+(?:\.\d+)?)\s*[xX]\s*(\d+(?:\.\d+)?)")
RE_MM = re.compile(r"(?:^|.*\D)(\d+(?:\.\d+)?)\s*[mM]{2}")
# espessura na descrição: "1.95MM", "1,96 mm" (até 5 mm; acima disso é largura de rolo)
RE_ESP = re.compile(r"(?<![\d.,])(\d[.,]\d{1,3})\s*[mM]{2}")
FAMILIA_MX = {"MANTILLA": "BLANQUETA", "PLACA": "CHAPA"}
# O "Importe" do JetAccess vem SEM IVA (confirmado com o provedor em 14/12/2026).
# Financeiro e comercial veem o faturado COM IVA (como o Brasil, que soma com IPI).
IVA_MX = 1.16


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


def ler_usd_mxn(ini: dt.date, fim: dt.date) -> pd.DataFrame:
    """Pesos por dólar, por dia.
    Com BANXICO_TOKEN no .env: FIX do Banxico (série SF43718), na data em que sai no DOF (= cotação oficial).
    Sem token: taxa de referência do Banco Central Europeu (site frankfurter, grátis e sem cadastro).
    (O Banco Central do Brasil não publica cotação do peso mexicano.)"""
    ini = ini - dt.timedelta(days=10)
    token = os.environ.get("BANXICO_TOKEN", "").strip()
    if token:
        url = f"https://www.banxico.org.mx/SieAPIRest/service/v1/series/SF43718/datos/{ini:%Y-%m-%d}/{fim:%Y-%m-%d}"
        r = requests.get(url, params={"token": token}, timeout=60)
        r.raise_for_status()
        datos = r.json()["bmx"]["series"][0]["datos"]
        t = pd.DataFrame(datos)
        t = t[pd.to_numeric(t["dato"], errors="coerce").notna()]
        # o DOF publica no dia útil seguinte a FIX determinada hoje: data = dia da publicação no DOF,
        # que é a cotação oficial que a empresa usa para a fatura daquele dia
        fix = pd.to_datetime(t["fecha"], dayfirst=True)
        t = pd.DataFrame({"data": fix + pd.offsets.BDay(1), "usd_mxn": t["dato"].astype(float)})
        fonte = "FIX Banxico, data do DOF"
    else:
        url = f"https://api.frankfurter.app/{ini:%Y-%m-%d}..{fim:%Y-%m-%d}"
        r = requests.get(url, params={"from": "USD", "to": "MXN"}, timeout=60)
        r.raise_for_status()
        taxas = r.json()["rates"]
        t = pd.DataFrame({"data": pd.to_datetime(list(taxas)), "usd_mxn": [v["MXN"] for v in taxas.values()]})
        fonte = "Banco Central Europeu"
    if t.empty:
        raise RuntimeError("Não veio nenhuma cotação do peso para o período")
    log.info("Câmbio do peso: %s (%s dias, último %s = %.4f MXN/US$)",
             fonte, len(t), t["data"].max().date(), t.sort_values("data")["usd_mxn"].iloc[-1])
    return t.sort_values("data")


def transformar(df: pd.DataFrame, catalogo: pd.DataFrame, ptax: pd.DataFrame, usd_mxn: pd.DataFrame) -> pd.DataFrame:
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
    df = pd.merge_asof(df.drop(columns=["data"]), usd_mxn.sort_values("data"), left_on="emissao", right_on="data",
                       direction="backward")
    moeda = df["Moneda"].astype(str).str.upper().str.strip()
    em_dolar = moeda.str.startswith("USD") | moeda.str.startswith("DOL")
    # pesos -> US$ pela cotação do dia; US$ -> R$ pela PTAX do dia
    com_iva = df["Importe"] * IVA_MX
    df["valor_usd"] = com_iva.where(em_dolar, com_iva / df["usd_mxn"]).round(2)
    df["taxa_usd"] = df["usd_brl"]
    df["valor_brl"] = (df["valor_usd"] * df["taxa_usd"]).round(2)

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
    df["cod_produto"] = df["Producto"]
    df["emissao"] = df["emissao"].dt.date
    for c in ("cliente", "representante", "segmento", "familia", "tipo", "produto", "unidade"):
        df[c] = df[c].fillna("NÃO INFORMADO").astype(str).str.strip().str.upper()
    return df[COLUNAS_FATO + ["cod_produto"]]


def _num(serie: pd.Series) -> pd.Series:
    """'1.428,77' -> 1428.77"""
    return pd.to_numeric(serie.astype(str).str.replace(".", "", regex=False).str.replace(",", ".", regex=False),
                         errors="coerce")


def _segmento(serie: pd.Series) -> pd.Series:
    """'DRY-OFFSET , METALGRAFIA' -> 'DRY OFFSET' (fica o 1º ramo, com o nome usado no Brasil)."""
    return (serie.fillna("NÃO INFORMADO").astype(str).str.split(",").str[0].str.strip().str.upper()
            .str.replace("-", " ", regex=False))


def ler_historico_mxapp() -> pd.DataFrame | None:
    achados = sorted(_pasta().glob("historico_mx_mxapp*.csv"))
    if not achados:
        log.info("México: sem historico_mx_mxapp.csv na pasta; histórico do MxApp não foi mexido")
        return None
    h = pd.read_csv(achados[-1], dtype=str)
    h = h[h["status_nf"].astype(str).str.upper().eq("TRUE") & h["nro_nf"].notna()].copy()
    return h


def transformar_mxapp(h: pd.DataFrame, catalogo: pd.DataFrame, depara: pd.DataFrame | None,
                      ptax: pd.DataFrame) -> pd.DataFrame:
    """MxApp (jan/2025 a set/2026): valores já em US$; usa o total COM IVA da própria fatura (ValorTotalIVA)."""
    h = h.copy()
    h["qtde"] = _num(h["Quantidade"]).fillna(0.0)
    sem_iva = h["qtde"] * _num(h["ValorUnitario"]).fillna(0.0)
    h["valor_usd"] = _num(h["ValorTotalIVA"]).fillna(sem_iva * IVA_MX).round(2)
    h["m2"] = _num(h["m2"])
    h["emissao"] = pd.to_datetime(h["data_fatura"], dayfirst=True).dt.normalize()
    # tipo com o mesmo nome do JetAccess, pelo de-para MxApp -> JetAccess -> catálogo
    h["codpro"] = h["codpro"].astype(str).str.strip()
    h["sublinea"] = None
    h["cod_produto"] = "MXAPP-" + h["codpro"]  # sem de-para: fica o código antigo, marcado
    if depara is not None:
        dp = depara.rename(columns={depara.columns[0]: "codpro", depara.columns[1]: "Producto"})
        dp = dp.assign(codpro=dp["codpro"].astype(str).str.strip(), Producto=dp["Producto"].astype(str).str.strip())
        cat = catalogo.assign(Producto=catalogo["Producto"].astype(str).str.strip()).drop_duplicates("Producto")
        mapa = dp.drop_duplicates("codpro").merge(cat[["Producto", "sublinea"]], on="Producto", how="left")
        h = h.drop(columns=["sublinea"]).merge(mapa[["codpro", "Producto", "sublinea"]], on="codpro", how="left")
        h["cod_produto"] = h["Producto"].fillna(h["cod_produto"])  # mesmo SKU do JetAccess
    # tipo do MxApp ("DURADOT 628") sem sublínea no catálogo (SKU fora do de-para ou fora do catálogo):
    # usa a sublínea mais comum dos itens do mesmo tipo que têm ("DURADOT 628 1.96"), para o mesmo tipo
    # não aparecer com dois nomes no painel
    tipo_mx = h["tipo"].fillna("").astype(str).str.strip().str.upper()
    com_sub = h["sublinea"].notna() & tipo_mx.ne("")
    if com_sub.any():
        de_para_tipo = (h[com_sub].assign(tipo_mx=tipo_mx[com_sub]).groupby("tipo_mx")["sublinea"]
                        .agg(lambda x: x.value_counts().index[0]))
        h["sublinea"] = h["sublinea"].fillna(tipo_mx.map(de_para_tipo))
    sem_de_para = h["cod_produto"].astype(str).str.startswith("MXAPP-")
    if sem_de_para.any():
        faltam = (h[sem_de_para].groupby(["codpro", "descpro"], dropna=False).size()
                  .rename("itens").reset_index())
        faltam.to_csv(PASTA / "mexico_sem_de_para.csv", index=False, sep=";", encoding="utf-8-sig")
        log.warning("México: %s códigos do MxApp sem de-para para o JetAccess (%s itens); o histórico deles "
                    "fica num SKU separado (MXAPP-...). Lista em mexico_sem_de_para.csv: complete o "
                    "de_para_mxapp_jetaccess.csv.", len(faltam), int(sem_de_para.sum()))
    h["tipo"] = h["sublinea"].fillna(h["tipo"])
    h = h.sort_values("emissao")
    h = pd.merge_asof(h, ptax.sort_values("data"), left_on="emissao", right_on="data", direction="backward")
    h["taxa_usd"] = h["usd_brl"]
    h["valor_brl"] = (h["valor_usd"] * h["taxa_usd"]).round(2)
    h["origem"] = "MEXICO"
    h["sistema_fonte"] = "MXAPP"
    h["chave_item"] = h["Id"].astype(str)
    h["filial"] = "MÉXICO"
    h["nota_fiscal"] = "MXAPP-" + h["nro_nf"].astype(str).str.strip()
    h["cliente"] = h["nom_cli"].fillna("RFC " + h["rfc_cli"].fillna("NÃO INFORMADO"))
    h["pais_cliente"] = "MÉXICO"
    h["representante"] = h["vendedor"]
    h["segmento"] = _segmento(h["ramo_atividade"])
    h["familia"] = h["produto"]
    h["produto"] = h["descpro"]
    h["unidade"] = h["Unidade"]
    h["emissao"] = h["emissao"].dt.date
    for c in ("cliente", "representante", "segmento", "familia", "tipo", "produto", "unidade"):
        h[c] = h[c].fillna("NÃO INFORMADO").astype(str).str.strip().str.upper()
    return h[COLUNAS_FATO + ["cod_produto"]]


def _palavras(nome: str) -> list[str]:
    return re.findall(r"[A-Z0-9ÁÉÍÓÚÂÊÔÃÕÇÑÜ]+", str(nome).upper())


def _mesmo_cliente(curto: str, longo: str) -> bool:
    """Nome do JetAccess (curto) dentro do nome do MxApp (longo): cada palavra do curto é uma palavra
    do longo, ou uma inicial de uma palavra do longo (ex.: "ANA M SILVA" x "ANA MARIA SILVA SA DE CV")."""
    pc, pl = _palavras(curto), _palavras(longo)
    if not pc or not pl or pc == pl:
        return False
    restantes = list(pl)
    for w in pc:
        achou = next((x for x in restantes if x == w or (len(w) == 1 and x.startswith(w))), None)
        if achou is None:
            return False
        restantes.remove(achou)
    return any(len(w) > 1 for w in pc)


def unificar_clientes(hist: pd.DataFrame, nomes_jet: set[str]) -> pd.DataFrame:
    """O MxApp tem a razão social ("XYZ MEXICO SA DE CV") e o JetAccess o nome curto ("XYZ"): sem isso, o
    mesmo cliente aparece em duas linhas (histórico numa, atual na outra). Troca o nome do MxApp pelo do
    JetAccess quando só um nome do JetAccess cabe nele. de_para_clientes_mx.csv (mxapp;jetaccess) manda
    mais que a regra automática."""
    if hist is None or hist.empty or not nomes_jet:
        return hist
    jet = sorted({str(n).strip().upper() for n in nomes_jet if n and str(n).strip()})
    mapa: dict[str, str] = {}
    for nome in sorted(set(hist["cliente"]) - set(jet)):
        cand = [j for j in jet if _mesmo_cliente(j, nome)]
        if len(cand) == 1:
            mapa[nome] = cand[0]
    manual = sorted(_pasta().glob("de_para_clientes_mx*.csv"))
    if manual:
        m = pd.read_csv(manual[-1], dtype=str, sep=None, engine="python")
        mapa.update({str(a).strip().upper(): str(b).strip().upper()
                     for a, b in zip(m.iloc[:, 0], m.iloc[:, 1]) if pd.notna(a) and pd.notna(b)})
    if mapa:
        log.info("México: %s clientes do MxApp com o nome do JetAccess: %s", len(mapa),
                 "; ".join(f"{a} -> {b}" for a, b in sorted(mapa.items())))
    hist = hist.copy()
    hist["cliente"] = hist["cliente"].replace(mapa)
    return hist


def corrigir_vendedor_historico(hist: pd.DataFrame | None) -> pd.DataFrame | None:
    """Correção do vendedor gravado nas notas do MxApp (erro de lançamento do sistema antigo):
    correcao_vendedor_historico_mx*.csv na pasta mexico, com o cliente (nome como no JetAccess) na 1ª coluna
    e o vendedor certo na 2ª. Todas as vendas do MxApp desse cliente passam para esse vendedor.
    O JetAccess não é mexido: lá vale o que está na nota."""
    achados = sorted(_pasta().glob("correcao_vendedor_historico_mx*.csv"))
    if hist is None or hist.empty or not achados:
        return hist
    t = pd.read_csv(achados[-1], dtype=str, sep=None, engine="python", encoding="utf-8-sig")
    mapa = {str(a).strip().upper(): str(b).strip().upper()
            for a, b in zip(t.iloc[:, 0], t.iloc[:, 1]) if pd.notna(a) and pd.notna(b) and str(b).strip()}
    hist = hist.copy()
    novo = hist["cliente"].map(mapa)
    troca = novo.notna() & novo.ne(hist["representante"])
    if troca.any():
        resumo = (hist[troca].groupby(["cliente", "representante"]).size().reset_index(name="n")
                  .assign(txt=lambda d: d["cliente"] + ": " + d["representante"] + " (" + d["n"].astype(str)
                          + " itens) -> " + d["cliente"].map(mapa)))
        log.info("México: vendedor corrigido no histórico do MxApp: %s", "; ".join(resumo["txt"]))
    sem = sorted(set(mapa) - set(hist["cliente"]))
    if sem:
        log.warning("México: clientes de %s que não estão no histórico (confira o nome): %s",
                    achados[-1].name, ", ".join(sem))
    hist.loc[troca, "representante"] = novo[troca]
    return hist


def _sem_acento(texto) -> str:
    t = unicodedata.normalize("NFKD", str(texto).upper().strip())
    return re.sub(r"\s+", " ", "".join(c for c in t if not unicodedata.combining(c)))


def padrao_jetaccess(serie: pd.Series, nomes_jet: set[str]) -> pd.Series:
    """Mesma grafia do JetAccess (o sistema atual) para nomes que só diferem em acento ou espaço
    ("ANGELES ESQUIVEL" -> "ANGELES ESQUÍVEL"). Sem esse nome no JetAccess, usa a grafia com acento
    mais comum do próprio histórico, para o mesmo nome não aparecer de dois jeitos."""
    chave = serie.map(_sem_acento)
    ref = {}
    for nome, k in zip(serie, chave):  # do histórico: prefere a grafia com acento
        if pd.notna(nome) and (k not in ref or (ref[k] == k and nome != k)):
            ref[k] = nome
    for nome in nomes_jet:  # o JetAccess manda
        if nome:
            ref[_sem_acento(nome)] = str(nome).strip().upper()
    novo = chave.map(ref).where(serie.notna(), serie)
    trocas = sorted({(a, b) for a, b in zip(serie, novo) if pd.notna(a) and a != b})
    if trocas:
        log.info("México: grafia do JetAccess no histórico: %s", "; ".join(f"{a} -> {b}" for a, b in trocas))
    return novo


def clientes_jet_no_banco() -> set[str]:
    """Nomes de cliente de todos os relatórios do JetAccess já gravados (não só o desta carga)."""
    return _nomes_jet_no_banco("cliente")


def vendedores_jet_no_banco() -> set[str]:
    return _nomes_jet_no_banco("representante")


def _nomes_jet_no_banco(coluna: str) -> set[str]:
    try:
        from sqlalchemy import create_engine, text
        url = os.environ["PAINEL_URL"].strip().strip("'\"")
        for prefixo in ("postgresql://", "postgres://"):
            if url.startswith(prefixo):
                url = "postgresql+psycopg2://" + url[len(prefixo):]
        with create_engine(url, pool_pre_ping=True).connect() as conn:
            linhas = conn.execute(text(f"SELECT DISTINCT {coluna} FROM fato_vendas WHERE sistema_fonte = 'JETACCESS'"))
            return {r[0] for r in linhas if r[0]}
    except Exception as e:  # sem banco (ou no --teste sem PAINEL_URL): usa só o relatório desta carga
        log.info("México: não li os nomes do JetAccess no banco (%s); uso só os do relatório",
                 str(e).splitlines()[0][:120])
        return set()


RFC_GENERICOS = ("XEXX", "XAXX")  # RFC genérico de cliente estrangeiro / público em geral: não identifica


def ler_cadastro_clientes() -> pd.DataFrame | None:
    """Cadastro de clientes do JetAccess (rpt_clients_report.xlsx, o mais novo da pasta mexico):
    Cliente (nome curto, o mesmo das notas), Compañía (razão social), Vendedor (o atual) e RFC."""
    achados = [p for p in _pasta().glob("*clients_report*") if p.suffix.lower() in (".xls", ".xlsx")]
    if not achados:
        return None
    arq = max(achados, key=lambda a: a.stat().st_mtime)
    c = pd.read_excel(arq, dtype=str)
    col = {str(k).strip().lower(): k for k in c.columns}
    falta = [k for k in ("cliente", "vendedor", "rfc") if k not in col]
    if falta:
        log.warning("México: %s sem as colunas %s; cadastro de clientes ignorado", arq.name, ", ".join(falta))
        return None
    t = pd.DataFrame({
        "cliente": c[col["cliente"]], "vendedor": c[col["vendedor"]], "rfc": c[col["rfc"]],
        "razao_social": c[col["compañía"]] if "compañía" in col else None,
    })
    for k in t.columns:
        t[k] = t[k].astype("string").str.strip().str.upper().replace("", pd.NA)
    sem = t["vendedor"].isna() | t["vendedor"].str.contains("ACTUALIZAR", na=False)
    if sem.any():
        log.info("México: clientes sem vendedor no cadastro (fica o da última nota): %s",
                 ", ".join(t.loc[sem, "cliente"].dropna()))
    t.loc[sem, "vendedor"] = pd.NA
    t = t.dropna(subset=["cliente"]).drop_duplicates("cliente", keep="last")
    log.info("México: %s clientes no cadastro %s", len(t), arq.name)
    return t


def nomes_por_rfc(h: pd.DataFrame, cadastro: pd.DataFrame | None) -> pd.DataFrame:
    """Histórico do MxApp com o nome do cliente do JetAccess, pelo RFC (mais seguro que comparar nomes:
    "EMPRESA XYZ SA DE CV" no MxApp -> "XYZ" no JetAccess). RFC genérico ou repetido no cadastro não serve."""
    if h is None or cadastro is None or "rfc_cli" not in h:
        return h
    cad = cadastro.dropna(subset=["rfc"])
    cad = cad[~cad["rfc"].str.startswith(RFC_GENERICOS)].drop_duplicates("rfc", keep=False)
    mapa = cad.set_index("rfc")["cliente"]
    rfc = h["rfc_cli"].astype("string").str.strip().str.upper()
    novo = rfc.map(mapa)
    h = h.copy()
    antes = h["nom_cli"].astype("string").str.strip().str.upper()
    trocas = sorted({(a, b) for a, b in zip(antes.fillna("(sem nome)"), novo) if pd.notna(b) and a != b})
    if trocas:
        log.info("México: %s clientes do MxApp com o nome do JetAccess pelo RFC: %s", len(trocas),
                 "; ".join(f"{a} -> {b}" for a, b in trocas))
    h["nom_cli"] = novo.astype("object").fillna(h["nom_cli"])
    return h


def ler_vendedores_clientes(cadastro: pd.DataFrame | None = None,
                            vendedores_jet: set[str] | None = None) -> pd.DataFrame | None:
    """Vendedor ATUAL de cada cliente do México: o do cadastro de clientes do JetAccess
    (rpt_clients_report.xlsx) e, mandando mais que ele, vendedores_clientes_mx*.csv ou .xlsx (cliente na
    1ª coluna, vendedor na 2ª). Sem nenhum dos dois, o painel usa o vendedor da nota mais recente."""
    partes = []
    if cadastro is not None:
        partes.append(cadastro.dropna(subset=["vendedor"]))
    achados = sorted(_pasta().glob("vendedores_clientes_mx*.csv")) + sorted(_pasta().glob("vendedores_clientes_mx*.xlsx"))
    if achados:
        arq = max(achados, key=lambda a: a.stat().st_mtime)
        t = (pd.read_excel(arq, dtype=str) if arq.suffix.lower() == ".xlsx"
             else pd.read_csv(arq, dtype=str, sep=None, engine="python", encoding="utf-8-sig"))
        t = t.iloc[:, :2].set_axis(["cliente", "vendedor"], axis=1).dropna()
        for c in ("cliente", "vendedor"):
            t[c] = t[c].astype(str).str.strip().str.upper()
        t = t[t["cliente"].ne("") & t["vendedor"].ne("")]
        log.info("México: %s clientes com vendedor em %s (manda mais que o cadastro)", len(t), arq.name)
        partes.append(t)
    if not partes:
        return None
    t = pd.concat(partes, ignore_index=True)
    for c in ("rfc", "razao_social"):
        if c not in t:
            t[c] = pd.NA
    t = t.groupby("cliente", as_index=False).agg(  # a tabela manual (última) manda no vendedor
        vendedor=("vendedor", "last"), rfc=("rfc", "first"), razao_social=("razao_social", "first"))
    t["vendedor"] = padrao_jetaccess(t["vendedor"].astype("object"), vendedores_jet or set())
    log.info("México: %s clientes com vendedor atual", len(t))
    return t[["cliente", "vendedor", "rfc", "razao_social"]]


CRIAR_CLIENTES_MX = """
CREATE TABLE IF NOT EXISTS dim_cliente_mx (
    cliente text PRIMARY KEY, vendedor text, carregado_em timestamptz DEFAULT now()
);
ALTER TABLE dim_cliente_mx ADD COLUMN IF NOT EXISTS rfc text;
ALTER TABLE dim_cliente_mx ADD COLUMN IF NOT EXISTS razao_social text;
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'painel_leitura') THEN
    GRANT SELECT ON dim_cliente_mx TO painel_leitura;
  END IF;
END $$;
"""


def segmento_por_cliente(jet: pd.DataFrame, hist: pd.DataFrame | None) -> pd.DataFrame:
    """O JetAccess não traz o ramo: usa o do mesmo cliente no histórico do MxApp."""
    if hist is None or hist.empty:
        return jet
    mapa = (hist[hist["segmento"] != "NÃO INFORMADO"].groupby("cliente")["segmento"]
            .agg(lambda s: s.value_counts().index[0]))
    novo = jet["cliente"].map(mapa)
    jet = jet.copy()
    jet["segmento"] = novo.fillna(jet["segmento"])
    return jet


def espessura(desc) -> float | None:
    if pd.isna(desc):
        return None
    for m in RE_ESP.finditer(str(desc)):
        v = float(m.group(1).replace(",", "."))
        if 0.1 <= v <= 5:
            return v
    return None


def cadastro_produtos_mx(catalogo: pd.DataFrame, vendas: pd.DataFrame) -> pd.DataFrame:
    """Cadastro dos SKUs do México para o Analítico de SKU (dim_produto_mx).
    Medidas e espessura saem da descrição do catálogo (o JetAccess não tem campo próprio).
    Modelo e Bobina Ideal ficam em branco: não existem no JetAccess.
    m2_un = m² de 1 unidade; quando não há medida, usa o m² médio das vendas do próprio SKU."""
    cat = catalogo.assign(Producto=catalogo["Producto"].astype(str).str.strip()).drop_duplicates("Producto")
    v = vendas.sort_values("emissao")
    ult = v.groupby("cod_produto").agg(produto=("produto", "last"), unidade=("unidade", "last"),
                                       familia=("familia", "last"), tipo=("tipo", "last"),
                                       m2=("m2", "sum"), qtde=("qtde", "sum"))
    p = pd.DataFrame({"cod_produto": sorted(set(cat["Producto"]) | set(ult.index))})
    p = p.merge(cat.rename(columns={"Producto": "cod_produto"}), on="cod_produto", how="left")
    p = p.merge(ult, left_on="cod_produto", right_index=True, how="left")
    p["produto"] = p["desc_catalogo"].fillna(p["produto"]).astype(str).str.strip().str.upper()
    p["unidade"] = p["unidad"].fillna(p["unidade"]).astype(str).str.strip().str.upper()
    p["tipo"] = p["sublinea"].fillna(p["tipo"]).fillna("NÃO INFORMADO").astype(str).str.strip().str.upper()
    p["familia"] = p["familia"].fillna("NÃO INFORMADO")
    med = [medidas(d, c) for d, c in zip(p["produto"], p["cod_produto"])]
    p["largura"] = [m[0] for m in med]
    p["comprimento"] = [m[1] for m in med]
    p["espessura"] = p["produto"].map(espessura)
    p["m2_un"] = (p["m2"] / p["qtde"]).where((p["qtde"] > 0) & (p["m2"] > 0))
    p["cod_origem"] = None
    p["modelo"] = ""
    p["bobina_ideal"] = ""
    p["desc_bobina_ideal"] = ""
    return p[["cod_produto", "produto", "unidade", "cod_origem", "familia", "tipo", "modelo", "largura",
              "comprimento", "espessura", "bobina_ideal", "desc_bobina_ideal", "m2_un"]]


# Analítico de SKU do México: tabelas próprias (a carga do Senior apaga e regrava as do Brasil).
# As saídas são montadas a partir de fato_vendas, assim entram todos os meses já gravados
# (histórico do MxApp + todos os relatórios do JetAccess), não só o relatório desta carga.
CRIAR_SKU_MX = """
ALTER TABLE fato_vendas ADD COLUMN IF NOT EXISTS cod_produto text;
CREATE TABLE IF NOT EXISTS dim_produto_mx (
    cod_produto text PRIMARY KEY, produto text, unidade text, cod_origem text, familia text, tipo text,
    modelo text, largura numeric, comprimento numeric, espessura numeric, bobina_ideal text,
    desc_bobina_ideal text, m2_un numeric, carregado_em timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS fato_saida_sku_mx (
    cod_produto text, cod_cliente text, cliente text, segmento text, ano integer, mes integer,
    qtde numeric, nfs integer, ultima_saida date, carregado_em timestamptz DEFAULT now()
);
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'painel_leitura') THEN
    GRANT SELECT ON dim_produto_mx, fato_saida_sku_mx TO painel_leitura;
  END IF;
END $$;
"""

# saída = venda faturada, sem descontar devolução (mesma regra do Brasil); o México não tem
# código de cliente no relatório, então o cliente é identificado pelo nome
MONTAR_SAIDAS_MX = """
DELETE FROM fato_saida_sku_mx;
INSERT INTO fato_saida_sku_mx (cod_produto, cod_cliente, cliente, segmento, ano, mes, qtde, nfs, ultima_saida)
SELECT cod_produto, cliente, cliente, MAX(segmento),
       EXTRACT(YEAR FROM emissao)::int, EXTRACT(MONTH FROM emissao)::int,
       SUM(qtde), COUNT(DISTINCT nota_fiscal), MAX(emissao)
FROM fato_vendas
WHERE origem = 'MEXICO' AND cod_produto IS NOT NULL AND qtde > 0
GROUP BY cod_produto, cliente, EXTRACT(YEAR FROM emissao), EXTRACT(MONTH FROM emissao);
"""


CRIAR_TAXA_MXN = """
CREATE TABLE IF NOT EXISTS taxa_cambio_mxn (data date PRIMARY KEY, usd_mxn numeric NOT NULL);
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'painel_leitura') THEN
    GRANT SELECT ON taxa_cambio_mxn TO painel_leitura;
  END IF;
END $$;
"""


def gravar(fato: pd.DataFrame, hist: pd.DataFrame | None, peso: pd.DataFrame, desde: dt.date, hasta: dt.date,
           inicio: dt.datetime, produtos: pd.DataFrame | None = None,
           vendedores: pd.DataFrame | None = None) -> None:
    from sqlalchemy import create_engine, text

    url = os.environ["PAINEL_URL"].strip().strip("'\"")
    for prefixo in ("postgresql://", "postgres://"):
        if url.startswith(prefixo):
            url = "postgresql+psycopg2://" + url[len(prefixo):]
    engine = create_engine(url, pool_pre_ping=True)
    with engine.begin() as conn:
        conn.execute(text(CRIAR_SKU_MX))  # coluna cod_produto em fato_vendas + tabelas do Analítico de SKU
        # troca só o período que o relatório cobre (Desde/Hasta); o que é mais antigo fica
        conn.execute(text("DELETE FROM fato_vendas WHERE sistema_fonte = 'JETACCESS' AND emissao BETWEEN :a AND :b"),
                     {"a": desde, "b": hasta})
        fato.to_sql("fato_vendas", conn, if_exists="append", index=False, method="multi", chunksize=2000)
        # pesos por dólar de cada dia (para o painel mostrar junto com a PTAX)
        conn.execute(text(CRIAR_TAXA_MXN))
        conn.execute(text("DELETE FROM taxa_cambio_mxn WHERE data >= :d"), {"d": peso["data"].min().date()})
        peso.assign(data=peso["data"].dt.date)[["data", "usd_mxn"]].to_sql(
            "taxa_cambio_mxn", conn, if_exists="append", index=False)
        if hist is not None:  # histórico do MxApp: estático, troca inteiro
            conn.execute(text("DELETE FROM fato_vendas WHERE sistema_fonte = 'MXAPP'"))
            hist.to_sql("fato_vendas", conn, if_exists="append", index=False, method="multi", chunksize=2000)
        if produtos is not None and len(produtos):
            conn.execute(text("DELETE FROM dim_produto_mx"))
            produtos.to_sql("dim_produto_mx", conn, if_exists="append", index=False, method="multi", chunksize=2000)
        conn.execute(text(MONTAR_SAIDAS_MX))
        if vendedores is not None and len(vendedores):  # vendedor atual de cada cliente: troca inteira
            conn.execute(text(CRIAR_CLIENTES_MX))
            conn.execute(text("DELETE FROM dim_cliente_mx"))
            vendedores.to_sql("dim_cliente_mx", conn, if_exists="append", index=False, method="multi")
        conn.execute(
            text("INSERT INTO log_carga (fonte, data_ini, linhas, inicio) VALUES ('JETACCESS', :d, :n, :i)"),
            {"d": desde, "n": len(fato), "i": inicio},
        )
    log.info("Banco do painel: %s itens do México (JetAccess, %s a %s) gravados", len(fato), desde, hasta)
    if hist is not None:
        log.info("Banco do painel: %s itens do histórico do MxApp gravados", len(hist))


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
        h_bruto = ler_historico_mxapp()
        cadastro = ler_cadastro_clientes()
        h_bruto = nomes_por_rfc(h_bruto, cadastro)
        ini_ptax = desde
        if h_bruto is not None:
            ini_ptax = min(desde, pd.to_datetime(h_bruto["data_fatura"], dayfirst=True).min().date())
        ptax = ler_ptax(ini_ptax, max(hasta, fechas.max().date()))
        peso = ler_usd_mxn(ini_ptax, max(hasta, fechas.max().date()))
        depara_arq = sorted(_pasta().glob("de_para_mxapp_jetaccess*.csv"))
        depara = pd.read_csv(depara_arq[-1], dtype=str) if depara_arq else None
        hist = transformar_mxapp(h_bruto, catalogo, depara, ptax) if h_bruto is not None else None
        jet = transformar(df, catalogo, ptax, peso)
        vendedores_jet = set(jet["representante"]) | vendedores_jet_no_banco()
        if hist is not None:
            clientes_jet = set(jet["cliente"]) | clientes_jet_no_banco()
            if cadastro is not None:
                clientes_jet |= set(cadastro["cliente"].dropna())
            hist = hist.assign(
                cliente=padrao_jetaccess(hist["cliente"], clientes_jet),
                representante=padrao_jetaccess(hist["representante"], vendedores_jet))
            hist = unificar_clientes(hist, clientes_jet)
            hist = corrigir_vendedor_historico(hist)
        fato = segmento_por_cliente(jet, hist)
        tudo = pd.concat([x for x in (hist, fato) if x is not None])
        resumo = tudo.assign(mes=pd.to_datetime(tudo["emissao"]).dt.strftime("%Y-%m")).groupby("mes").agg(
            itens=("valor_usd", "size"), dolares=("valor_usd", "sum"), reais=("valor_brl", "sum"), m2=("m2", "sum"))
        log.info("México (MxApp + JetAccess), por mês:\n%s", resumo.round(2).to_string())
        produtos = cadastro_produtos_mx(catalogo, tudo)
        com_m2 = (produtos["largura"].notna() & produtos["comprimento"].notna()) | produtos["m2_un"].notna()
        log.info("México: %s SKUs no cadastro do Analítico de SKU (%s com m²)", len(produtos), int(com_m2.sum()))
        vendedores = ler_vendedores_clientes(cadastro, vendedores_jet)
        if a.teste:
            if vendedores is not None:
                vendedores.to_csv(PASTA / "teste_vendedores_mx.csv", index=False, sep=";", encoding="utf-8-sig")
            saida = PASTA / "teste_mexico.csv"
            tudo.to_csv(saida, index=False, sep=";", decimal=",", encoding="utf-8-sig")
            log.info("TESTE: %s itens salvos em %s (nada foi gravado no banco)", len(tudo), saida)
        else:
            gravar(fato, hist, peso, desde, hasta, inicio, produtos, vendedores)
        return 0
    except SystemExit as e:
        log.error(str(e))
        return 1
    except Exception:
        log.exception("A carga do México falhou")
        return 1


if __name__ == "__main__":
    sys.exit(main())
