"""向量存储的接口。本地文件和 pgvector 各写一个 adapter，形状都和 VectorStore 一样。

main.py 和 search.py 只认这个接口，不关心向量存在哪。换存储只改 .env 里的 VECTOR_STORE。
存的单位是「块」，不是「篇」：一块一行，向量由这一块的 embed_text 算出来。
"""

from dataclasses import dataclass
from typing import Protocol

import numpy as np

from rag.indexing.chunking import Chunk
from rag.indexing.index import Index


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float  # 余弦相似度，越大越像


@dataclass(frozen=True)
class IndexInfo:
    model: str  # 建索引时用的 embedding 模型
    count: int  # 存了多少块


class VectorStore(Protocol):
    @property
    def name(self) -> str:
        """给人看的名字，比如“本地文件 storage/”。"""
        ...

    async def setup(self) -> None:
        """初始化：建目录或建表。只在建索引前调用一次，已经建好的会跳过。"""
        ...

    async def save(self, index: Index) -> None:
        """整体替换：旧索引清掉，换成这一份。调用前要先 setup。"""
        ...

    async def info(self) -> IndexInfo | None:
        """还没建过索引时返回 None。"""
        ...

    async def search(self, vector: np.ndarray, k: int) -> list[Hit]:
        """按余弦相似度从高到低，返回最像的 k 块。"""
        ...

    async def parent(self, parent_id: str) -> str | None:
        """small2big：按 id 取父块原文。没有这个父块时返回 None。"""
        ...

    async def close(self) -> None: ...
