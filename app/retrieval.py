"""
Find the passages that answer a question, in two steps:
1. the embedding model selects TOP_K candidates from the index;
2. a reranker reads each (question, passage) pair and keeps the best TOP_N.
"""

from functools import lru_cache
from typing import Any, List, Optional

import torch
from llama_index.core import VectorStoreIndex
from llama_index.core.bridge.pydantic import PrivateAttr
from llama_index.core.postprocessor.types import BaseNodePostprocessor
from llama_index.core.schema import MetadataMode, NodeWithScore, QueryBundle
from llama_index.vector_stores.chroma import ChromaVectorStore
from sentence_transformers import CrossEncoder

from config import RERANK_MODEL, TOP_K, TOP_N
from indexing import ensure_index, get_embed_model


class LocalReranker(BaseNodePostprocessor):
    top_n: int
    _model: Any = PrivateAttr()

    def __init__(self, model_name: str, top_n: int):
        super().__init__(top_n=top_n)
        kwargs = {}
        if torch.cuda.is_available():
            kwargs["model_kwargs"] = {"torch_dtype": torch.float16}
        self._model = CrossEncoder(model_name, max_length=512, **kwargs)

    def _postprocess_nodes(
        self,
        nodes: List[NodeWithScore],
        query_bundle: Optional[QueryBundle] = None,
    ) -> List[NodeWithScore]:
        if not nodes or query_bundle is None:
            return nodes[: self.top_n]
        pairs = [
            (query_bundle.query_str, n.node.get_content(metadata_mode=MetadataMode.EMBED))
            for n in nodes
        ]
        scores = self._model.predict(pairs, batch_size=8, show_progress_bar=False)
        ranked = sorted(zip(nodes, scores), key=lambda pair: pair[1], reverse=True)
        return [NodeWithScore(node=n.node, score=float(s)) for n, s in ranked[: self.top_n]]


@lru_cache(maxsize=1)
def get_index() -> VectorStoreIndex:
    store = ChromaVectorStore(chroma_collection=ensure_index())
    return VectorStoreIndex.from_vector_store(store, embed_model=get_embed_model())


@lru_cache(maxsize=1)
def _load_reranker() -> LocalReranker:
    return LocalReranker(RERANK_MODEL, TOP_N)


def get_search_settings(top_n: int = TOP_N) -> dict:
    """Arguments shared by the retriever and the query engine."""
    if not RERANK_MODEL:  # reranking disabled
        return {"similarity_top_k": top_n, "node_postprocessors": []}
    reranker = _load_reranker().model_copy(update={"top_n": top_n})
    return {"similarity_top_k": max(TOP_K, top_n), "node_postprocessors": [reranker]}


def retrieve(question: str, top_n: int = TOP_N) -> List[NodeWithScore]:
    settings = get_search_settings(top_n)
    nodes = get_index().as_retriever(similarity_top_k=settings["similarity_top_k"]).retrieve(question)
    for postprocessor in settings["node_postprocessors"]:
        nodes = postprocessor.postprocess_nodes(nodes, query_str=question)
    return nodes
