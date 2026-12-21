"""索引阶段：把每一块的检索文本转成向量。存到哪里交给 rag/vectorstore 里的 adapter。"""

from dataclasses import dataclass

import numpy as np

from rag.embedder import Embedder
from rag.indexing.chunking import Chunk


@dataclass(frozen=True)
class Index:
    chunks: list[Chunk]  # 切好的块，顺序和 vectors 一一对应
    vectors: np.ndarray  # 每块的 embed_text 转成的向量
    parents: dict[str, str]  # 父块 id -> 父块原文
    model: str


async def build_index(chunks: list[Chunk], parents: dict[str, str], embedder: Embedder) -> Index:
    # 算向量用的是 embed_text，不是原文 text：拼了文件名和标题的话，向量里就带上了这些信息
    vectors = await embedder.embed([c.embed_text for c in chunks])
    return Index(chunks=chunks, vectors=vectors, parents=parents, model=embedder.model)
