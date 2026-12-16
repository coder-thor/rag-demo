"""向量存储的接口。本地文件和 pgvector 各写一个 adapter，形状都和 VectorStore 一样。

main.py 和 search.py 只认这个接口，不关心向量存在哪。换存储只改 .env 里的 VECTOR_STORE。
"""

from dataclasses import dataclass
from typing import Protocol

import numpy as np

from rag.indexing.index import Index
from rag.indexing.loader import Document


@dataclass(frozen=True)
class Hit:
    document: Document
    score: float  # 余弦相似度，越大越像


@dataclass(frozen=True)
class IndexInfo:
    model: str  # 建索引时用的 embedding 模型
    count: int  # 存了多少篇文档


# 面向对象
# Protocol：不用继承，只要类上有这几个方法，就算实现了这个接口。和 golang 的 interface 一样 后端相关， 面向对象的一种设计范式 叫做多态
# 后续谁继承了这个 class 谁就要实现这个 class 上定义的 6 个方法
class VectorStore(Protocol):
    @property
    def name(self) -> str:
        """给人看的名字，比如“本地文件 storage/”。"""
        ...

    # 完成存储介质的初始化 比如说如果是 strograe 的话就会构建好目录 如果是 pgsql 初始化表结构这些
    async def setup(self) -> None:
        """初始化：建目录或建表。只在建索引前调用一次，已经建好的会跳过。"""
        ...

    # 将转换以后的向量数据存储到对应介质中
    async def save(self, index: Index) -> None:
        """整体替换：旧索引清掉，换成这一份。调用前要先 setup。"""
        ...

    # 获取对应存储介质里保存的向量数据的基本信息 model  目前有多少偏数据
    async def info(self) -> IndexInfo | None:
        """还没建过索引时返回 None。"""
        ...

    # 找topk vector ===     q = (await embedder.embed([query]))[0] # 把问题转成向量对吧
    async def search(self, vector: np.ndarray, k: int) -> list[Hit]:
        """按余弦相似度从高到低，返回最像的 k 篇。"""
        ...

    async def close(self) -> None: ...