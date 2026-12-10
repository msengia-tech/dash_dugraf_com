"""
Histórico do SII (2020 a 19/12/2025) para o banco do painel. Roda UMA vez (ou de novo, se precisar corrigir).

Precisa, na pasta C:\\dugraf_carga:
  - o CSV da aba sii_db_vendas   (nome com "sii_db_vendas" e terminado em .csv)
  - de_para_codpro_senior_sii.csv (código SII -> código Senior)
  - o mesmo .env da carga do Senior (Oracle + PAINEL_URL)

O que ele faz:
  - lê as vendas do SII e aplica as mesmas regras do Senior:
      tira a Dugraf Comércio e as 21 NFs canceladas à mão no SII (Dugraf México e LLC ficam, como no Senior)
  - usa o cadastro do Senior (via de-para) para família, tipo, cliente, país, segmento e representante,
    para os nomes ficarem iguais aos de 2026
  - converte para US$ com a PTAX venda do próprio dia da emissão (mesma regra do Senior)

Uso:
    rodar_historico.bat --teste   -> só confere e salva teste_historico.csv (não grava nada no banco)
    rodar_historico.bat           -> grava no banco (troca todo o histórico SII de uma vez)
"""
import argparse
import datetime as dt
import os
import sys

import pandas as pd
from dotenv import load_dotenv

from carga_senior import COLUNAS_FATO, PASTA, _conectar_oracle, ler_ptax, log

FILIAIS_SII = {"SC": "1", "SP": "2", "MG": "3"}

# Dugraf Comércio sai sempre (igual ao Senior). Dugraf México e Dugraf LLC FICAM (decisão de 10/12/2026).
# 18978 (Novalata, NF única) já saía no painel antigo.
CLIENTES_FORA = {"12977", "18978"}
# NFs canceladas/devolvidas que o SII não tinha como marcar (controle manual do painel antigo)
NFS_FORA = {"14548", "14549", "14550", "14552", "14556", "14539", "25420", "12237", "12254", "25961",
            "26049", "27266", "27403", "17052", "28578", "28416", "17585", "17877", "17950", "29286", "29290"}

SQL_PRODUTOS = """
SELECT pro.CodPro AS cod_senior, ori.DesOri AS origem_produto, fam.DesFam AS familia_senior,
       pro.DesPro AS produto_senior, pro.UniMed AS unidade_senior, pro.LarPro AS largura, pro.ComPro AS comprimento
FROM E075PRO pro
LEFT JOIN E012FAM fam ON fam.CodEmp = pro.CodEmp AND fam.CodFam = pro.CodFam
LEFT JOIN E083ORI ori ON ori.CodEmp = pro.CodEmp AND ori.CodOri = pro.CodOri
ORDER BY pro.CodEmp
"""
SQL_CLIENTES = """
SELECT cli.NomCli AS nome, cli.ApeCli AS apelido, cli.TipMer AS tipo_mercado, cli.SigUfs AS uf_senior,
       pai.NomPai AS nome_pais, ram.DesRam AS segmento_senior
FROM E085CLI cli
LEFT JOIN E006PAI pai ON pai.CodPai = cli.CodPai
LEFT JOIN E026RAM ram ON ram.CodRam = cli.CodRam
"""
SQL_REPRESENTANTES = "SELECT NomRep AS nome, ApeRep AS apelido FROM E090REP"


def _numero(serie: pd.Series) -> pd.Series:
    """'3.563,74' -> 3563.74"""
    return pd.to_numeric(serie.astype(str).str.replace(".", "", regex=False).str.replace(",", ".", regex=False),
                         errors="coerce").fillna(0.0)


def _chave_nome(serie: pd.Series) -> pd.Series:
    return serie.fillna("").astype(str).str.upper().str.replace(r"\s+", " ", regex=True).str.strip()


def _achar_arquivo(trecho: str) -> os.PathLike:
    achados = sorted(PASTA.glob(f"*{trecho}*.csv"))
    if not achados:
        raise SystemExit(f"Não achei na pasta {PASTA} um arquivo .csv com '{trecho}' no nome.")
    return achados[-1]


def ler_sii() -> pd.DataFrame:
    arq = _achar_arquivo("sii_db_vendas")
    log.info("Lendo %s", arq.name)
    df = pd.read_csv(arq, dtype=str, encoding="utf-8")
    df["emissao"] = pd.to_datetime(df["data_emissao"], dayfirst=True)
    for c in ("qtde", "m2", "total_r"):
        df[c] = _numero(df[c])
    df["nota_fiscal"] = df["nota_fiscal"].astype(str).str.strip()
    df["codigo_cliente"] = df["codigo_cliente"].astype(str).str.strip()
    total = len(df)
    fora_cli = (df["codigo_cliente"].isin(CLIENTES_FORA)
                | df["razao_social"].fillna("").str.upper().str.startswith("DUGRAF COMERCIO"))
    fora_nf = df["nota_fiscal"].isin(NFS_FORA)
    log.info("SII: %s itens; saem %s da Dugraf Comércio/Novalata e %s das NFs canceladas à mão",
             total, int(fora_cli.sum()), int((fora_nf & ~fora_cli).sum()))
    return df[~fora_cli & ~fora_nf].copy()


def familia_pelo_sii(desfam: pd.Series) -> pd.Series:
    """Sem de-para: 'BLANQUETAS PHOENIX' -> BLANQUETA, 'CHAPAS FOTOPOLIMERAS TORAY' -> CHAPA."""
    primeira = desfam.fillna("NÃO INFORMADO").astype(str).str.upper().str.split().str[0]
    singular = {"BLANQUETAS": "BLANQUETA", "CHAPAS": "CHAPA", "PANOS": "PANO", "QUIMICOS": "QUIMICO",
                "PAPEIS": "PAPEL", "BARRAS": "BARRA", "PECAS": "PECA", "INSUMOS": "INSUMO",
                "PRODUTOS": "PRODUTO", "SERVIÇOS": "SERVIÇO"}
    return primeira.replace(singular)


def transformar_sii(df: pd.DataFrame, produtos: pd.DataFrame, clientes: pd.DataFrame,
                    reps: pd.DataFrame, depara: pd.DataFrame, ptax: pd.DataFrame) -> pd.DataFrame:
    df = df.reset_index(drop=True)

    # --- produto: SII -> Senior -> família/tipo do Senior (mesma regra da carga do Senior)
    depara = depara.assign(IDEPRO=depara["IDEPRO"].str.strip(), CODPRO=depara["CODPRO"].str.strip())
    depara = depara.drop_duplicates("IDEPRO")
    produtos = produtos.assign(cod_senior=produtos["cod_senior"].astype(str).str.strip()).drop_duplicates("cod_senior")
    df["codpro"] = df["codpro"].astype(str).str.strip()
    df = df.merge(depara.rename(columns={"IDEPRO": "codpro", "CODPRO": "cod_senior"}), on="codpro", how="left")
    df = df.merge(produtos, on="cod_senior", how="left")
    casou = df["origem_produto"].notna()
    log.info("De-para de produtos: %.1f%% do valor casou com o Senior",
             100 * df.loc[casou, "total_r"].sum() / max(df["total_r"].sum(), 1))
    df["familia"] = df["origem_produto"].fillna("").astype(str).str.strip().str.split().str[0]
    df["tipo"] = (df["familia_senior"].fillna("").astype(str).str.strip()
                  .str.replace(r"\s+PROD(\s+(M2|UN))?\s*$", "", regex=True))
    df.loc[~casou | (df["familia"] == ""), "familia"] = familia_pelo_sii(df["desfam"])
    df.loc[~casou | (df["tipo"] == ""), "tipo"] = df["desfam"]
    df["produto"] = df["produto_senior"].fillna(df["codpro"])

    # m²: com o produto do Senior, mesma regra da carga do Senior; sem ele, o m² que o SII já trazia
    area = pd.to_numeric(df["largura"], errors="coerce").fillna(0) * pd.to_numeric(df["comprimento"], errors="coerce").fillna(0)
    un_senior = df["unidade_senior"].fillna("").astype(str).str.upper().str.strip()
    un_sii = df["unimed"].fillna("").astype(str).str.upper().str.strip()
    m2_senior = (area * df["qtde"]).where(un_senior != "M2", df["qtde"].where(un_sii == "M2"))
    usar = casou & m2_senior.notna() & ((un_senior == "M2") | (area > 0))
    df.loc[usar, "m2"] = m2_senior[usar]

    # --- cliente: pelo nome (razão social) no cadastro do Senior -> apelido, país e segmento
    clientes = clientes.assign(k=_chave_nome(clientes["nome"])).drop_duplicates("k")
    df["k"] = _chave_nome(df["razao_social"])
    df = df.merge(clientes.drop(columns=["nome"]), on="k", how="left")
    achou = df["apelido"].notna()
    log.info("Clientes achados no Senior pelo nome: %.1f%% do valor",
             100 * df.loc[achou, "total_r"].sum() / max(df["total_r"].sum(), 1))
    df["cliente"] = df["apelido"].fillna(df["razao_social"])
    externo_sii = df["uf"].fillna("").str.upper().eq("EX")
    externo_senior = df["tipo_mercado"].fillna("").str.upper().eq("E") | df["uf_senior"].fillna("").str.upper().eq("EX")
    externo = externo_sii | (achou & externo_senior)
    df["pais_cliente"] = "BRASIL"
    df.loc[externo, "pais_cliente"] = df.loc[externo, "nome_pais"].fillna("EXTERIOR")
    df["segmento"] = df["segmento_senior"].fillna(df["ramo"]).fillna("NÃO INFORMADO")

    # --- representante: nome completo do SII -> apelido do Senior
    reps = reps.assign(k=_chave_nome(reps["nome"])).drop_duplicates("k")
    df["k"] = _chave_nome(df["nome_representante"])
    df = df.merge(reps.drop(columns=["nome"]).rename(columns={"apelido": "rep_senior"}), on="k", how="left")
    df["representante"] = df["rep_senior"].fillna(df["nome_representante"])

    # --- US$: PTAX venda do próprio dia (sem PTAX no dia: a última publicada)
    df = df.sort_values("emissao")
    df = pd.merge_asof(df, ptax.sort_values("data"), left_on="emissao", right_on="data",
                       direction="backward", allow_exact_matches=True)
    df["valor_brl"] = df["total_r"].round(2)
    df["taxa_usd"] = df["usd_brl"]
    df["valor_usd"] = (df["valor_brl"] / df["taxa_usd"]).round(2)

    fil = df["filial"].astype(str).str.strip().str.upper().map(FILIAIS_SII).fillna(df["filial"].astype(str))
    df["origem"] = "BRASIL"
    df["sistema_fonte"] = "SII"
    df["nota_fiscal"] = fil + "-SII-" + df["nota_fiscal"]
    df["filial"] = "FILIAL " + fil
    df = df.sort_values(["nota_fiscal", "codpro"], kind="stable")
    df["chave_item"] = df["empresa"].astype(str) + "|" + df["nota_fiscal"] + "|" + (df.groupby("nota_fiscal").cumcount() + 1).astype(str)
    df["unidade"] = df["unimed"]
    df["emissao"] = df["emissao"].dt.date
    for c in ("cliente", "pais_cliente", "representante", "segmento", "familia", "tipo", "produto", "unidade"):
        df[c] = df[c].fillna("NÃO INFORMADO").astype(str).str.strip().str.upper()
    return df[COLUNAS_FATO]


def ler_ptax_historico(ini: dt.date, fim: dt.date) -> pd.DataFrame:
    partes = []
    for ano in range(ini.year, fim.year + 1):
        a, b = max(ini, dt.date(ano, 1, 1)), min(fim, dt.date(ano, 12, 31))
        partes.append(ler_ptax(a, b))
    return pd.concat(partes).drop_duplicates("data").sort_values("data")


def resumo(fato: pd.DataFrame) -> None:
    t = fato.assign(ano=pd.to_datetime(fato["emissao"]).dt.year)
    anos = t.groupby("ano").agg(itens=("valor_brl", "size"), reais=("valor_brl", "sum"), dolares=("valor_usd", "sum"))
    log.info("Totais por ano (R$ com IPI, US$ pela PTAX do dia):\n%s", anos.round(2).to_string())
    m2 = t.groupby(["ano", "familia"])["m2"].sum().unstack(fill_value=0).round(0)
    log.info("m² por família:\n%s", m2.loc[:, m2.sum() > 0].to_string())


def gravar(fato: pd.DataFrame, ptax: pd.DataFrame, inicio: dt.datetime) -> None:
    from sqlalchemy import create_engine, text

    url = os.environ["PAINEL_URL"].strip().strip("'\"")
    for prefixo in ("postgresql://", "postgres://"):
        if url.startswith(prefixo):
            url = "postgresql+psycopg2://" + url[len(prefixo):]
    engine = create_engine(url, pool_pre_ping=True)
    with engine.begin() as conn:  # ou grava tudo, ou nada
        conn.execute(text("DELETE FROM fato_vendas WHERE sistema_fonte = 'SII'"))
        fato.to_sql("fato_vendas", conn, if_exists="append", index=False, method="multi", chunksize=2000)
        # PTAX dos anos do histórico (para o card de PTAX média); não mexe nas datas que a carga do Senior já grava
        p = ptax[ptax["data"] < pd.Timestamp("2025-12-01")]
        conn.execute(text("DELETE FROM taxa_cambio WHERE data < DATE '2025-12-01'"))
        p.assign(data=p["data"].dt.date).to_sql("taxa_cambio", conn, if_exists="append", index=False)
        conn.execute(
            text("INSERT INTO log_carga (fonte, data_ini, linhas, inicio) VALUES ('SII', :d, :n, :i)"),
            {"d": min(fato["emissao"]), "n": len(fato), "i": inicio},
        )
    log.info("Banco do painel: %s itens do histórico SII gravados", len(fato))


def main() -> int:
    load_dotenv(PASTA / ".env")
    p = argparse.ArgumentParser(description="Histórico SII -> banco do painel")
    p.add_argument("--teste", action="store_true", help="só confere e salva um CSV; não grava no banco")
    a = p.parse_args()
    inicio = dt.datetime.now(dt.timezone.utc)
    try:
        sii = ler_sii()
        depara = pd.read_csv(_achar_arquivo("de_para_codpro_senior_sii"), sep=";", dtype=str)
        with _conectar_oracle() as conn:
            leitura = {}
            for nome, sql in (("produtos", SQL_PRODUTOS), ("clientes", SQL_CLIENTES), ("reps", SQL_REPRESENTANTES)):
                cur = conn.cursor()
                cur.execute(sql)
                leitura[nome] = pd.DataFrame(cur.fetchall(), columns=[c[0].lower() for c in cur.description])
        log.info("Senior: %s produtos, %s clientes, %s representantes",
                 len(leitura["produtos"]), len(leitura["clientes"]), len(leitura["reps"]))
        ptax = ler_ptax_historico(sii["emissao"].min().date(), sii["emissao"].max().date())
        fato = transformar_sii(sii, leitura["produtos"], leitura["clientes"], leitura["reps"], depara, ptax)
        resumo(fato)
        if a.teste:
            saida = PASTA / "teste_historico.csv"
            fato.to_csv(saida, index=False, sep=";", decimal=",", encoding="utf-8-sig")
            log.info("TESTE: %s itens salvos em %s (nada foi gravado no banco)", len(fato), saida)
        else:
            gravar(fato, ptax, inicio)
        return 0
    except Exception:
        log.exception("A carga do histórico falhou")
        return 1


if __name__ == "__main__":
    sys.exit(main())
