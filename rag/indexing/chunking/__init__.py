"""切分器的工厂：按配置挑一种切法。

新增一种切法，就是新写一个 chunker，再在 create_chunker 里加一个分支。
切分器只管切；先切父块、再切子块由 rag/retrieval/parent_document.py 的 ParentDocumentRetriever 组合。
"""

from dataclasses import dataclass

from langchain_core.documents import Document as LCDocument

from rag.config import Settings
from rag.indexing.chunking.base import CHINESE_SEPARATORS, Chunk, Chunker, headers_of
from rag.indexing.chunking.fixed import FixedChunker
from rag.indexing.chunking.markdown import MarkdownChunker
from rag.indexing.chunking.recursive import RecursiveChunker
from rag.indexing.loader import Document

__all__ = [
    "CHINESE_SEPARATORS",
    "Chunk",
    "ChunkSet",
    "Chunker",
    "create_chunker",
    "to_chunk",
    "to_lc_document",
]


@dataclass(frozen=True)
class ChunkSet:
    chunks: list[Chunk]  # 只有子块：算向量、进向量库。父块不在这里
    parents: dict[str, str]  # 只有父块：父块 id -> 父块原文。不算向量、不进向量库，命中子块以后按 id 取


def create_chunker(settings: Settings) -> Chunker:
    match settings.chunker:
        case "fixed":
            return FixedChunker(settings.chunk_size, settings.chunk_overlap)
        case "recursive":
            return RecursiveChunker(settings.chunk_size, settings.chunk_overlap)
        case "markdown":
            return MarkdownChunker(settings.chunk_size, settings.chunk_overlap)


def to_lc_document(document: Document) -> LCDocument:
    """转成 LangChain 的 Document，source 记文件名，切出来的每块都会带着它。"""
    return LCDocument(page_content=document.text, metadata={"source": document.name})


def to_chunk(doc_name: str, index: int, piece: LCDocument) -> Chunk:
    return Chunk(
        id=f"{doc_name}#{index}",
        doc_name=doc_name,
        index=index,
        text=piece.page_content,
        embed_text=piece.page_content,  # 刚切出来时，检索文本就是原文；后面 enrich 可能会改它
        headers=headers_of(piece.metadata),
        start=piece.metadata["start_index"],
        parent_id=piece.metadata["parent_id"],
    )
