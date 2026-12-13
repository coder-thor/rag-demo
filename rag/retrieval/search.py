"""检索阶段第一步：问题转向量，和索引里每篇文档算余弦相似度，取 Top-K。"""

from dataclasses import dataclass

import numpy as np

from rag.embedder import Embedder
from rag.indexing.index import Index
from rag.indexing.loader import Document


@dataclass(frozen=True)
class Hit:
    document: Document
    score: float


async def search(index: Index, embedder: Embedder, query: str, k: int) -> list[Hit]:
    q = (await embedder.embed([query]))[0] # 把问题转成向量对吧

    # 这个是线性代数里的范数算法 他主要用来计算问题和文章之间相似度
    # 我们现在没有接向量数据库  完完全全就是数学和算法岗的东西 
    norms = np.linalg.norm(index.vectors, axis=1) * np.linalg.norm(q)
    scores = index.vectors @ q / norms
    top = np.argsort(-scores)[:k]
    # 我们就能够得到基于 biendocer 和问题最相关的 topk  篇文章 然后呢返回出去

    return [Hit(index.documents[i], float(scores[i])) for i in top]
