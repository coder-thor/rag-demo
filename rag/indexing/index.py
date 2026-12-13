"""索引阶段：把每篇文档转成向量，连同原文和模型名一起存到磁盘上。"""

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from rag.embedder import Embedder
from rag.indexing.loader import Document

VECTORS_FILE = "vectors.npy"
DOCUMENTS_FILE = "documents.json"


@dataclass(frozen=True)
class Index:
    documents: list[Document] # 肯定就是我们的原始文档
    vectors: np.ndarray # 原始文档转成的向量
    model: str

    def lengths(self) -> list[tuple[Document, float]]:
        # 计算向量长度
        norms = np.linalg.norm(self.vectors, axis=1)
        return [(d, float(n)) for d, n in zip(self.documents, norms, strict=True)]


async def build_index(documents: list[Document], embedder: Embedder) -> Index:
    vectors = await embedder.embed([d.text for d in documents])
    return Index(documents=documents, vectors=vectors, model=embedder.model)


def save_index(index: Index, directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    np.save(directory / VECTORS_FILE, index.vectors) # vectors: 所有文档转成的向量数据 矩阵化后的向量数据
    meta = {"model": index.model, "documents": [asdict(d) for d in index.documents]}
    (directory / DOCUMENTS_FILE).write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def load_index(directory: Path) -> Index:
    # documents.json vectors.npy
    meta = json.loads((directory / DOCUMENTS_FILE).read_text(encoding="utf-8"))
    return Index(
        documents=[Document(**d) for d in meta["documents"]],
        vectors=np.load(directory / VECTORS_FILE),
        model=meta["model"],
    )
