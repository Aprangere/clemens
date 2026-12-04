"""
Build the search index: clean text, cut it into passages, embed them, store them.

The index lives in app/index_db and is not committed. When it does not exist yet,
it is built from the text already stored in app/chroma_db, so nothing has to be
scraped again.

Usage:
    python app/indexing.py             # build the index if it is missing
    python app/indexing.py --rebuild   # delete it and build it again
"""

import argparse
import json
import re
import shutil
import sys
import tempfile
import unicodedata
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import chromadb
import torch
from huggingface_hub.constants import HF_HUB_CACHE
from llama_index.core import Document, StorageContext, VectorStoreIndex
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.node_parser.text.utils import split_by_sentence_tokenizer_internal
from llama_index.core.schema import MetadataMode, TextNode
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.vector_stores.chroma import ChromaVectorStore
from nltk.tokenize import PunktSentenceTokenizer

from config import (
    CHILD_OVERLAP,
    CHILD_SIZE,
    CHUNK_OVERLAP,
    CHUNK_SIZE,
    EMBED_MODEL,
    INDEX_PATH,
    LEGACY_CHROMA_COLLECTION,
    LEGACY_CHROMA_PATH,
    PREBUILT_INDEX_PATH,
)

# Some models expect a prefix that tells queries and passages apart.
_PREFIXES = {
    "intfloat/multilingual-e5-base": ("query: ", "passage: "),
    "intfloat/multilingual-e5-large": ("query: ", "passage: "),
    "Qwen/Qwen3-Embedding-0.6B": (
        "Instruct: Given a question about the ENS, retrieve passages that answer it\nQuery:",
        None,
    ),
}

_METADATA_KEYS = ("file_name", "title", "page", "source", "type")
PARENT_KEYS = ("parent_id", "parent_text")  # carried by each small piece

# PDFs produced by LaTeX often store "é" as an accent followed by the letter ("´e").
_SPACING_ACCENTS = {"´": "́", "`": "̀", "ˆ": "̂", "¨": "̈", "¸": "̧"}
_ACCENT_RE = re.compile(r"([´`ˆ¨]) ?([aeiouıAEIOU])|(¸) ?([cC])")


def repair_pdf_accents(text: str) -> str:
    if "´" not in text:  # no sign of the problem: leave backticks and the like alone
        return text

    def compose(match: re.Match) -> str:
        accent = match.group(1) or match.group(3)
        letter = (match.group(2) or match.group(4)).replace("ı", "i")
        return unicodedata.normalize("NFC", letter + _SPACING_ACCENTS[accent])

    return _ACCENT_RE.sub(compose, text)


@lru_cache(maxsize=1)
def get_embed_model() -> HuggingFaceEmbedding:
    query_prefix, text_prefix = _PREFIXES.get(EMBED_MODEL, (None, None))
    kwargs = {}
    if torch.cuda.is_available():
        # Half precision halves GPU memory use and leaves room for the other models.
        kwargs["model_kwargs"] = {"torch_dtype": torch.float16}
    return HuggingFaceEmbedding(
        model_name=EMBED_MODEL,
        query_instruction=query_prefix,
        text_instruction=text_prefix,
        embed_batch_size=16,
        cache_folder=HF_HUB_CACHE,  # otherwise LlamaIndex downloads a second copy
        **kwargs,
    )


def _collection_name() -> str:
    # One collection per model and passage sizes: vectors from different setups never mix.
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", EMBED_MODEL.split("/")[-1]).strip("-")
    name = f"clemens-{slug}-{CHUNK_SIZE}-{CHUNK_OVERLAP}"
    return f"{name}-{CHILD_SIZE}-{CHILD_OVERLAP}" if CHILD_SIZE else name


def _client():
    # Work on a copy of the committed index: opening a Chroma database can modify its files.
    if not Path(INDEX_PATH).exists() and Path(PREBUILT_INDEX_PATH).exists():
        shutil.copytree(PREBUILT_INDEX_PATH, INDEX_PATH)
    return chromadb.PersistentClient(path=INDEX_PATH)


def _splitter(size: int, overlap: int) -> SentenceSplitter:
    tokenizer = get_embed_model()._model.tokenizer
    # Same sentence splitter as the default one, which also tries to download NLTK word
    # lists it does not need here: that download fails on Streamlit Cloud.
    sentences = PunktSentenceTokenizer()
    return SentenceSplitter(
        chunking_tokenizer_fn=lambda t: split_by_sentence_tokenizer_internal(t, sentences),
        chunk_size=size,
        chunk_overlap=overlap,
        tokenizer=lambda t: tokenizer.encode(t, add_special_tokens=False, verbose=False),
    )


def _cut_into_pieces(passages):
    """Cut each passage into small pieces that remember the passage they come from."""
    splitter = _splitter(CHILD_SIZE, CHILD_OVERLAP)
    pieces = []
    for passage in passages:
        title = passage.get_metadata_str(mode=MetadataMode.EMBED)
        for text in splitter.split_text_metadata_aware(passage.text, title):
            pieces.append(
                TextNode(
                    text=text,
                    metadata={**passage.metadata, "parent_id": passage.node_id, "parent_text": passage.text},
                    excluded_embed_metadata_keys=[*passage.excluded_embed_metadata_keys, *PARENT_KEYS],
                    excluded_llm_metadata_keys=[*passage.excluded_llm_metadata_keys, *PARENT_KEYS],
                )
            )
    return pieces


def _split(documents: list[Document]):
    for doc in documents:
        if doc.metadata.get("source", "").lower().endswith(".pdf"):
            doc.set_content(repair_pdf_accents(doc.text))
        # Only the title is embedded along with the passage.
        doc.excluded_embed_metadata_keys = [k for k in _METADATA_KEYS if k != "title"]
        doc.excluded_llm_metadata_keys = ["file_name", "type"]
    passages = _splitter(CHUNK_SIZE, CHUNK_OVERLAP).get_nodes_from_documents(documents)
    return _cut_into_pieces(passages) if CHILD_SIZE else passages


def _write(collection, documents: list[Document]) -> int:
    nodes = _split(documents)

    # Replace what was already indexed for these sources, so re-running never duplicates.
    for source in sorted({d.metadata["source"] for d in documents}):
        collection.delete(where={"source": source})

    storage = StorageContext.from_defaults(
        vector_store=ChromaVectorStore(chroma_collection=collection)
    )
    VectorStoreIndex(
        nodes,
        storage_context=storage,
        embed_model=get_embed_model(),
        show_progress=True,
    )
    return len(nodes)


def load_legacy_documents() -> list[Document]:
    """Rebuild the original texts from the passages stored in app/chroma_db."""
    if not Path(LEGACY_CHROMA_PATH).exists():
        return []

    # Work on a copy: opening a Chroma database can modify its files, which are tracked by git.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        copy = Path(tmp) / "db"
        shutil.copytree(LEGACY_CHROMA_PATH, copy)
        collection = chromadb.PersistentClient(path=str(copy)).get_collection(
            LEGACY_CHROMA_COLLECTION
        )
        stored = collection.get(include=["documents", "metadatas"])

    parts = defaultdict(list)
    for text, meta in zip(stored["documents"], stored["metadatas"]):
        start = json.loads(meta["_node_content"]).get("start_char_idx") or 0
        parts[meta["ref_doc_id"]].append((start, text, meta))

    documents = []
    for chunks in parts.values():
        chunks.sort(key=lambda c: c[0])
        text, end = "", 0
        for start, chunk, _ in chunks:
            if start >= end:
                text += ("\n" if text else "") + chunk
            else:
                text += chunk[end - start :]  # skip the overlap with the previous passage
            end = max(end, start + len(chunk))
        meta = chunks[0][2]
        documents.append(
            Document(text=text, metadata={k: meta[k] for k in _METADATA_KEYS if k in meta})
        )

    documents.sort(key=lambda d: (d.metadata["source"], d.metadata.get("page", 0)))
    return documents


def ensure_index(rebuild: bool = False):
    """Return the search collection, building it first if needed."""
    client, name = _client(), _collection_name()
    collection = client.get_or_create_collection(name)
    if not rebuild and (collection.metadata or {}).get("complete"):
        return collection

    # Missing, interrupted half-way, or explicitly rebuilt: start from an empty collection.
    client.delete_collection(name)
    collection = client.create_collection(name)
    documents = load_legacy_documents()
    if documents:
        print(f"Construction de l'index avec {EMBED_MODEL} ({len(documents)} documents)...")
        count = _write(collection, documents)
        print(f"Index prêt : {count} morceaux indexés.")
    collection.modify(metadata={"complete": True})
    return collection


def add_documents(documents: list[Document]) -> int:
    """Add or refresh documents in the index. Returns the number of passages written."""
    return _write(ensure_index(), documents)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--rebuild", action="store_true", help="Reconstruire l'index de zéro")
    args = parser.parse_args()
    print(f"{ensure_index(rebuild=args.rebuild).count()} morceaux dans l'index.")
