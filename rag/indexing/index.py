"""索引阶段：把每篇文档转成向量。存到哪里交给 rag/vectorstore 里的 adapter。"""

from dataclasses import dataclass

import numpy as np

from rag.embedder import Embedder
from rag.indexing.loader import Document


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
