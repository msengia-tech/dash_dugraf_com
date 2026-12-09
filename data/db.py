# data/db.py
# Conexão com o banco novo da Dugraf (PostgreSQL dentro da empresa).
import streamlit as st
from sqlalchemy import create_engine
from urllib.parse import quote_plus


def tem_segredo(nome: str) -> bool:
    """True se existir a seção `nome` nos Secrets do Streamlit."""
    try:
        return nome in st.secrets
    except Exception:  # sem arquivo de secrets nenhum
        return False


def get_engine():
    """
    Cria o engine do PostgreSQL a partir de st.secrets["database"].
    Veja .streamlit/secrets.toml.example para o formato.
    A URL entra na chave do cache: trocar a senha nos Secrets cria uma conexão nova.
    """
    db = st.secrets["database"]
    senha = quote_plus(str(db["password"]).strip())
    # aceita o host colado "sujo" (com postgresql://, usuário@, :5432/neondb, ?sslmode...)
    host = str(db["host"]).strip().split("://")[-1].split("@")[-1].split("/")[0].split("?")[0].split(":")[0]
    banco = str(db.get("database", "neondb")).strip().split("/")[-1].split("?")[0].split(":")[0] or "neondb"
    url = (
        f"postgresql+psycopg2://{str(db['user']).strip()}:{senha}@{host}:"
        f"{int(db.get('port', 5432))}/{banco}"
        f"?sslmode={db.get('sslmode', 'require')}"  # Neon exige conexão segura
    )
    return _engine(url)


@st.cache_resource
def _engine(url: str):
    return create_engine(url, pool_pre_ping=True)
