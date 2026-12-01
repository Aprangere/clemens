import os

from dotenv import load_dotenv

load_dotenv()


def _setting(name: str, default: str = "") -> str:
    """Read a setting from the environment (.env), then from Streamlit secrets."""
    value = os.getenv(name)
    if value is not None:
        return value
    # Sur Streamlit Cloud, les secrets ne sont pas toujours exposés comme
    # variables d'environnement — repli sur st.secrets. Le try/except couvre
    # les scripts CLI (ingest.py, scrape_sources.py...) qui tournent hors
    # contexte Streamlit et où st.secrets n'est pas disponible.
    try:
        import streamlit as st

        return str(st.secrets.get(name, default))
    except Exception:
        return default


MISTRAL_API_KEY = _setting("MISTRAL_API_KEY")
MISTRAL_MODEL = "mistral-small-latest"

# ── Retrieval ─────────────────────────────────────────────────────────────────

EMBED_MODEL = _setting("EMBED_MODEL", "intfloat/multilingual-e5-base")
RERANK_MODEL = _setting("RERANK_MODEL", "BAAI/bge-reranker-v2-m3")  # "" disables reranking

# Passage size and overlap, in tokens of the embedding model.
CHUNK_SIZE = int(_setting("CHUNK_SIZE", "400"))
CHUNK_OVERLAP = int(_setting("CHUNK_OVERLAP", "60"))

TOP_K = int(_setting("TOP_K", "20"))  # candidates taken from the index
TOP_N = int(_setting("TOP_N", "5"))  # passages given to the language model

# ── Paths ─────────────────────────────────────────────────────────────────────

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DATA_PATH = os.path.join(_BASE_DIR, "data")

# Search index, built locally (not committed).
INDEX_PATH = _setting("INDEX_PATH", os.path.join(_BASE_DIR, "index_db"))

# Committed database holding the original texts. Only read, never written.
LEGACY_CHROMA_PATH = os.path.join(_BASE_DIR, "chroma_db")
LEGACY_CHROMA_COLLECTION = "clemens"
