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
    url = (
        f"postgresql+psycopg2://{db['user']}:{senha}@{db['host']}:"
        f"{int(db.get('port', 5432))}/{db['database']}"
        f"?sslmode={db.get('sslmode', 'require')}"  # Neon exige conexão segura
    )
    return _engine(url)


@st.cache_resource
def _engine(url: str):
    return create_engine(url, pool_pre_ping=True)
