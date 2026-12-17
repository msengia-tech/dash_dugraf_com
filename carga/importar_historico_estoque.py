"""
Importa o histórico de fotos de estoque da planilha "Dashboard Gestão de Estoque" (aba db_slow)
para a tabela fato_estoque_foto do painel. Assim a aba Gestão de estoque já abre com a evolução
das últimas semanas, em vez de começar do zero.

Rode UMA vez, no PC da carga:
  1. Na planilha, abra a aba db_slow e use Arquivo > Fazer download > Valores separados por vírgula (.csv).
  2. Salve o arquivo em C:\\dugraf_carga.
  3. venv\\Scripts\\python importar_historico_estoque.py "nome do arquivo.csv"
     (acrescente --teste para só conferir, sem gravar)

Só grava as datas de saldo que ainda não existem no banco: as fotos que a carga já tirou não mudam.
"""
import argparse
import datetime as dt
import logging
import os
import sys
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

PASTA = Path(__file__).resolve().parent
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("historico_estoque")

# coluna da planilha -> coluna do banco (a planilha tem duas colunas "Origem": código e descrição)
COLUNAS = {
    "Deposito": "deposito", "Código Produto": "cod_produto", "Descrição": "produto", "UM": "unidade",
    "Lote": "lote", "Largura": "largura", "Fibra": "comprimento", "Quantidade": "qtde", "CMC": "cmc",
    "Valor Total": "valor", "Ulima Entrada": "ultima_entrada", "Ultima Saida": "ultima_saida",
    "Dias sem Movimentação": "dias_sem_mov", "Modelo": "tipo", "origem_icms": "nacional_importado",
    "qtde": "m2", "Data Saldo": "data_foto",
}


def _numero(s: pd.Series) -> pd.Series:
    """Aceita 1234.56 e 1.234,56 (o CSV do Google sai no formato da planilha)."""
    t = s.astype(str).str.strip().str.replace("R$", "", regex=False).str.replace(" ", "", regex=False)
    br = t.str.contains(",", regex=False)
    t = t.where(~br, t.str.replace(".", "", regex=False).str.replace(",", ".", regex=False))
    return pd.to_numeric(t, errors="coerce")


def _data(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s, errors="coerce", dayfirst=True).dt.date


def ler_planilha(arquivo: Path) -> pd.DataFrame:
    bruto = pd.read_csv(arquivo, dtype=str, header=None)
    cab = bruto.iloc[0].fillna("").str.strip().tolist()
    bruto = bruto.iloc[1:].reset_index(drop=True)
    # 2ª coluna "Origem" (descrição, ex. BLANQUETA COMPRADA); a 1ª é o código
    i_origem = [i for i, c in enumerate(cab) if c == "Origem"]
    df = pd.DataFrame()
    df["origem"] = bruto[i_origem[-1]] if i_origem else "NÃO INFORMADO"
    df["cod_origem"] = bruto[i_origem[0]] if len(i_origem) > 1 else ""
    for nome, destino in COLUNAS.items():
        if nome in cab:
            df[destino] = bruto[cab.index(nome)]
        else:
            df[destino] = None
    df = df[df["cod_produto"].notna() & df["data_foto"].notna()]
    for c in ("largura", "comprimento", "qtde", "cmc", "valor", "m2", "dias_sem_mov"):
        df[c] = _numero(df[c])
    for c in ("data_foto", "ultima_entrada", "ultima_saida"):
        df[c] = _data(df[c])
    df = df[df["data_foto"].notna()]
    for c in ("origem", "produto", "unidade", "tipo", "nacional_importado", "deposito", "lote", "cod_produto"):
        df[c] = df[c].fillna("").astype(str).str.strip().str.upper()
    df["origem"] = df["origem"].replace("", "NÃO INFORMADO")
    df["familia"] = df["origem"].str.split().str[0]
    df["dias_sem_mov"] = df["dias_sem_mov"].round().astype("Int64")
    df["qtde_reservada"] = 0.0  # a planilha não tem reserva
    df["valor_reservado"] = 0.0
    df["fonte"] = "PLANILHA"
    return df


def main() -> int:
    load_dotenv(PASTA / ".env")
    p = argparse.ArgumentParser()
    p.add_argument("arquivo", help="CSV da aba db_slow")
    p.add_argument("--teste", action="store_true", help="só confere, não grava")
    a = p.parse_args()
    df = ler_planilha(Path(a.arquivo))
    resumo = df.groupby("data_foto").agg(lotes=("lote", "size"), valor=("valor", "sum"))
    log.info("Fotos encontradas na planilha:\n%s", resumo.to_string())
    if a.teste:
        log.info("TESTE: nada foi gravado.")
        return 0

    from sqlalchemy import create_engine, text

    sys.path.insert(0, str(PASTA))
    from carga_senior import COLUNAS_ESTOQUE_FOTO, CRIAR_ESTOQUE_FOTO

    url = os.environ["PAINEL_URL"].strip().strip("'\"")
    for prefixo in ("postgresql://", "postgres://"):
        if url.startswith(prefixo):
            url = "postgresql+psycopg2://" + url[len(prefixo):]
    engine = create_engine(url, pool_pre_ping=True)
    with engine.begin() as conn:
        conn.execute(text(CRIAR_ESTOQUE_FOTO))
        existentes = {r[0] for r in conn.execute(text("SELECT DISTINCT data_foto FROM fato_estoque_foto"))}
        novas = df[~df["data_foto"].isin(existentes)]
        if novas.empty:
            log.info("Todas as datas da planilha já estão no banco. Nada a gravar.")
            return 0
        novas[COLUNAS_ESTOQUE_FOTO + ["fonte"]].to_sql("fato_estoque_foto", conn, if_exists="append",
                                                         index=False, method="multi", chunksize=2000)
    log.info("Gravadas %s fotos (%s linhas): %s", novas["data_foto"].nunique(), len(novas),
             ", ".join(f"{d:%d/%m/%Y}" for d in sorted(novas["data_foto"].unique())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
