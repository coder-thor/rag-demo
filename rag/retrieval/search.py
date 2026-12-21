"""问题转向量，交给向量存储按余弦相似度取 Top-K 个子块。

由 ParentDocumentRetriever.retrieve 调用，命中的子块在那里换成父块。
"""

from rag.embedder import Embedder
from rag.vectorstore import Hit, VectorStore

__all__ = ["Hit", "search"]


async def search(store: VectorStore, embedder: Embedder, query: str, k: int) -> list[Hit]:
    q = (await embedder.embed([query]))[0]
    return await store.search(q, k)
