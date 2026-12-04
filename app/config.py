import os

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))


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

# "auto": local model if there is a GPU, API otherwise or on failure.
# "local" or "api" force one of the two.
LLM_BACKEND = _setting("LLM_BACKEND", "auto").lower()
LLM_MAX_TOKENS = int(_setting("LLM_MAX_TOKENS", "500"))

# Local model
LLM_MODEL = _setting("LLM_MODEL", "Qwen/Qwen3-4B-Instruct-2507")
LLM_4BIT = _setting("LLM_4BIT", "1") != "0"  # compress the local model on GPU

# API: any OpenAI-compatible server. Default: Groq's free plan, active once a key is set.
LLM_API_BASE = _setting("LLM_API_BASE", "https://api.groq.com/openai/v1")
LLM_API_MODEL = _setting("LLM_API_MODEL", "qwen/qwen3.8-27b")
LLM_API_KEY = _setting("LLM_API_KEY") or _setting("GROQ_API_KEY")

# ── Retrieval ─────────────────────────────────────────────────────────────────

EMBED_MODEL = _setting("EMBED_MODEL", "intfloat/multilingual-e5-base")
RERANK_MODEL = _setting("RERANK_MODEL", "BAAI/bge-reranker-v2-m3")  # "" disables reranking

# Passage size and overlap, in tokens of the embedding model. These passages are what the
# reranker and the language model read: keep CHUNK_SIZE around 400, as the reranker
# reads at most 512 tokens for the question and the passage together.
CHUNK_SIZE = int(_setting("CHUNK_SIZE", "400"))
CHUNK_OVERLAP = int(_setting("CHUNK_OVERLAP", "60"))

# "Small-to-big" (off by default: it scored lower on our test set): with CHILD_SIZE > 0, each
# passage is cut into pieces of that size, which are searched and bring back the whole passage.
CHILD_SIZE = int(_setting("CHILD_SIZE", "0"))
CHILD_OVERLAP = int(_setting("CHILD_OVERLAP", "20"))

TOP_K = int(_setting("TOP_K", "20"))  # candidate passages given to the reranker
TOP_N = int(_setting("TOP_N", "5"))  # passages given to the language model

# ── Paths ─────────────────────────────────────────────────────────────────────

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DATA_PATH = os.path.join(_BASE_DIR, "data")

# Search index, built locally (not committed).
INDEX_PATH = _setting("INDEX_PATH", os.path.join(_BASE_DIR, "index_db"))

# Ready-made index committed to the repository, copied to INDEX_PATH when there is none yet:
# computing it takes more than 20 minutes on a server without a GPU.
PREBUILT_INDEX_PATH = os.path.join(_BASE_DIR, "index_prebuilt")

# Committed database holding the original texts. Only read, never written.
LEGACY_CHROMA_PATH = os.path.join(_BASE_DIR, "chroma_db")
LEGACY_CHROMA_COLLECTION = "clemens"
