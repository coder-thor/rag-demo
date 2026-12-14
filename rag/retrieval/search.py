"""检索阶段第一步：问题转向量，交给向量存储按余弦相似度取 Top-K。"""

from rag.embedder import Embedder
from rag.vectorstore import Hit, VectorStore

__all__ = ["Hit", "search"]


async def search(store: VectorStore, embedder: Embedder, query: str, k: int) -> list[Hit]:
    q = (await embedder.embed([query]))[0] # 把问题转成向量对吧

    # 相似度怎么算由 adapter 决定：本地文件用 numpy 的矩阵乘法，pgvector 在数据库里用 <=> 运算符
    # 我们就能够得到基于 biendocer 和问题最相关的 topk  篇文章 然后呢返回出去
    return await store.search(q, k)
