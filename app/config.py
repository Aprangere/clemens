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


# ── Language model ────────────────────────────────────────────────────────────

LLM_MODEL = _setting("LLM_MODEL", "Qwen/Qwen3-4B-Instruct-2507")
LLM_4BIT = _setting("LLM_4BIT", "1") != "0"  # compress the local model on GPU
LLM_MAX_TOKENS = int(_setting("LLM_MAX_TOKENS", "500"))

# Leave empty to run the model on this machine. Otherwise: an OpenAI-compatible server.
LLM_API_BASE = _setting("LLM_API_BASE")
LLM_API_KEY = _setting("LLM_API_KEY")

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
