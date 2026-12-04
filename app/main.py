import base64
from pathlib import Path

import streamlit as st
from llama_index.core.schema import MetadataMode

import llm
from rag import get_query_engine

ASSETS      = Path(__file__).parent / "assets"
LOGO_LIGHT  = str(ASSETS / "clemens5upgrade.png")
LOGO_ENS    = ASSETS / "logo-ens-transparent.png"
def _b64(path): return base64.b64encode(Path(path).read_bytes()).decode()
AVATAR_BOT  = f"data:image/png;base64,{_b64(ASSETS / 'avatar_assistant.png')}"
AVATAR_USER = f"data:image/png;base64,{_b64(ASSETS / 'avatar_user.png')}"

st.set_page_config(page_title="ClemENS", page_icon="🏛️", layout="centered")

# ── Sidebar ───────────────────────────────────────────────────────────────────

with st.sidebar:
    if LOGO_ENS.exists():
        st.image(str(LOGO_ENS), use_container_width=True)
    st.markdown("---")
    st.markdown("**Chatbot de l'École Normale Supérieure – PSL**")
    st.markdown(
        "Je réponds à vos questions sur les procédures, "
        "documents et informations administratives de l'ENS."
    )
    st.markdown("---")
    backend = None  # None: the configured behaviour
    if llm.can_switch():
        use_api = st.toggle(
            "Réponse en ligne (plus rapide)",
            help="Désactivé : le modèle tourne sur cet ordinateur et vos questions n'en sortent pas.",
        )
        backend = "api" if use_api else "local"
    external = backend == "api" or (backend is None and llm.uses_api())
    model = llm.describe_api() if external else llm.describe_local()
    st.caption(f"Propulsé par {model} · RAG · LlamaIndex")
    if external:
        st.caption("Vos questions sont envoyées à ce service externe : évitez les données personnelles.")

# ── Header ────────────────────────────────────────────────────────────────────

col_logo, col_text = st.columns([1, 5])
with col_logo:
    st.image(LOGO_LIGHT, width=100)
with col_text:
    st.title("ClemENS")
    st.caption("Le chatbot de l'École Normale Supérieure")

# ── RAG engine ────────────────────────────────────────────────────────────────

# Les modèles sont chargés une seule fois et partagés entre toutes les sessions.
@st.cache_resource(show_spinner="Chargement du moteur de recherche (long au premier lancement)...")
def load_query_engine():
    return get_query_engine()


query_engine = load_query_engine()

# ── Chat ──────────────────────────────────────────────────────────────────────

GREETING = (
    "Bonjour ! Moi c'est ClemENS 👋 "
    "Je suis là pour vous aider à naviguer dans la documentation de l'ENS. "
    "Quelle information cherchez-vous ?"
)

if "messages" not in st.session_state:
    st.session_state.messages = [{"role": "assistant", "content": GREETING}]

def show_passages(passages):
    """Les extraits transmis au modèle, pour vérifier une réponse."""
    if not passages:
        return
    with st.expander(f"Passages consultés ({len(passages)})"):
        for i, (label, text) in enumerate(passages, 1):
            st.caption(f"[{i}] {label}")
            st.text(text)  # texte brut : le contenu des pages n'est pas interprété


for msg in st.session_state.messages:
    avatar = AVATAR_BOT if msg["role"] == "assistant" else AVATAR_USER
    with st.chat_message(msg["role"], avatar=avatar):
        st.markdown(msg["content"])
        show_passages(msg.get("passages"))

if prompt := st.chat_input("Posez votre question..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user", avatar=AVATAR_USER):
        st.markdown(prompt)

    with st.chat_message("assistant", avatar=AVATAR_BOT):
        waiting = "Recherche en cours..."
        if not external:  # médiane mesurée avec Qwen sur RTX 3070 Laptop (8 Go)
            waiting += " Le modèle local répond en 15 secondes environ (médiane) : restez sur cette page."
        with st.spinner(waiting):
            response = query_engine.query(prompt, backend=backend)

        answer = str(response)

        sources_md = []
        seen = set()
        for node in response.source_nodes:
            src   = node.metadata.get("source", "")
            title = node.metadata.get("title", "")
            page  = node.metadata.get("page")
            if not src or src in seen:
                continue
            seen.add(src)
            if src.startswith("http"):
                label = title if title else src
                sources_md.append(f"[{label}]({src})")
            else:
                sources_md.append(f"`{src}`" + (f" p.{page}" if page else ""))
        if sources_md:
            answer += "\n\n---\n*Sources : " + " · ".join(sources_md) + "*"

        st.markdown(answer)
        passages = [
            (
                n.node.metadata.get("title") or n.node.metadata.get("source", ""),
                n.node.get_content(metadata_mode=MetadataMode.NONE),
            )
            for n in response.source_nodes
        ]
        show_passages(passages)

    st.session_state.messages.append({"role": "assistant", "content": answer, "passages": passages})
