"""
Find the passages that answer a question, in three steps:
1. the embedding model finds the small pieces closest to the question;
2. each piece is replaced by the whole passage it comes from ("small-to-big", only if CHILD_SIZE > 0),
   until there are TOP_K different passages;
3. a reranker reads each (question, passage) pair and keeps the best TOP_N.
"""

from functools import lru_cache
from typing import Any, List, Optional

import torch
from llama_index.core import VectorStoreIndex
from llama_index.core.bridge.pydantic import PrivateAttr
from llama_index.core.postprocessor.types import BaseNodePostprocessor
from llama_index.core.schema import MetadataMode, NodeWithScore, QueryBundle, TextNode
from llama_index.vector_stores.chroma import ChromaVectorStore
from sentence_transformers import CrossEncoder

from config import CHILD_SIZE, RERANK_MODEL, TOP_K, TOP_N
from indexing import PARENT_KEYS, ensure_index, get_embed_model

# Several pieces often belong to the same passage: fetch more pieces than passages wanted.
_PIECES_PER_PASSAGE = 4


class ParentExpander(BaseNodePostprocessor):
    """Replace small pieces by their passages, keeping the order of the best piece."""

    limit: int

    def _postprocess_nodes(
        self,
        nodes: List[NodeWithScore],
        query_bundle: Optional[QueryBundle] = None,
    ) -> List[NodeWithScore]:
        passages = {}
        for hit in nodes:  # best first
            piece = hit.node
            parent_id = piece.metadata["parent_id"]
            if parent_id not in passages:
                passage = TextNode(
                    id_=parent_id,
                    text=piece.metadata["parent_text"],
                    metadata={k: v for k, v in piece.metadata.items() if k not in PARENT_KEYS},
                    excluded_embed_metadata_keys=piece.excluded_embed_metadata_keys,
                    excluded_llm_metadata_keys=piece.excluded_llm_metadata_keys,
                )
                passages[parent_id] = NodeWithScore(node=passage, score=hit.score)
        return list(passages.values())[: self.limit]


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


def retrieve(question: str, top_n: int = TOP_N) -> List[NodeWithScore]:
    # Without a reranker there is nothing to narrow down: ask for top_n passages directly.
    candidates = max(TOP_K, top_n) if RERANK_MODEL else top_n

    steps = []
    if CHILD_SIZE:
        steps.append(ParentExpander(limit=candidates))
    if RERANK_MODEL:
        steps.append(_load_reranker().model_copy(update={"top_n": top_n}))

    searched = candidates * _PIECES_PER_PASSAGE if CHILD_SIZE else candidates
    nodes = get_index().as_retriever(similarity_top_k=searched).retrieve(question)
    for step in steps:
        nodes = step.postprocess_nodes(nodes, query_str=question)
    return nodes
