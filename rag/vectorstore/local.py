"""本地文件 adapter：向量存成 storage/vectors.npy，原文和模型名存成 storage/documents.json。

检索时把整个矩阵读进内存，用 numpy 一次算出问题和所有文档的余弦相似度。
"""

import json
from dataclasses import asdict
from pathlib import Path

import numpy as np

from rag.indexing.index import Index
from rag.indexing.loader import Document
from rag.vectorstore.base import Hit, IndexInfo

VECTORS_FILE = "vectors.npy"
DOCUMENTS_FILE = "documents.json"

# local 存储介质的完美实现 
# 我们上节课散落在各个位置的和本地 storage 打交道的方法都被聚合到了这一个类中
class LocalVectorStore:
    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._index: Index | None = None  # 第一次用到时才从磁盘读

    @property
    def name(self) -> str:
        return f"本地文件 {self._directory}/"

    async def setup(self) -> None:
        # 创建本地的storage目录
        self._directory.mkdir(parents=True, exist_ok=True)

    async def save(self, index: Index) -> None: # saveindex
        np.save(self._directory / VECTORS_FILE, index.vectors)
        meta = {"model": index.model, "documents": [asdict(d) for d in index.documents]}
        (self._directory / DOCUMENTS_FILE).write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        self._index = index

    # 读取对应存储介质里的基本数据
    async def info(self) -> IndexInfo | None:
        index = self._load()
        if index is None:
            return None
        return IndexInfo(model=index.model, count=len(index.documents))

    # 从对应的存储介质里找到和问题相关的 topk 之前的 search 是直接传 query 
    # 这个vector必定是问题转化的向量
    async def search(self, vector: np.ndarray, k: int) -> list[Hit]:
        index = self._load()
        if index is None:
            return []
        # 余弦相似度 = 点积 / (两个向量长度的乘积)
        norms = np.linalg.norm(index.vectors, axis=1) * np.linalg.norm(vector)
        scores = index.vectors @ vector / norms
        top = np.argsort(-scores)[:k]
        return [Hit(index.documents[i], float(scores[i])) for i in top]

    async def close(self) -> None:
        pass

    def _load(self) -> Index | None:
        if self._index is None:
            documents_file = self._directory / DOCUMENTS_FILE
            if not documents_file.exists():
                return None
            meta = json.loads(documents_file.read_text(encoding="utf-8"))
            self._index = Index(
                documents=[Document(**d) for d in meta["documents"]],
                vectors=np.load(self._directory / VECTORS_FILE),
                model=meta["model"],
            )
        return self._index
