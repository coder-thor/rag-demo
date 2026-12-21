"""检索阶段第二步：重排。把问题和每个候选块拼在一起交给 cross-encoder 重新打分。"""

import httpx

from rag.config import Settings
from rag.retrieval.search import Hit


class Reranker:
    def __init__(self, settings: Settings) -> None:
        self._url = f"{settings.siliconflow_base_url}/rerank" # 我们要做重排序的话要请求硅基流动的哪个 url
        self._headers = {"Authorization": f"Bearer {settings.siliconflow_api_key}"} # 硅基流动的 api key
        self._model = settings.rerank_model # rerank model

    # hits 就是通过 embedding 的 bi encoder 找出来的 topk 篇文章 query: 用户的问题
    def rerank(self, query: str, hits: list[Hit], top_n: int) -> list[Hit]:
        response = httpx.post(
            self._url,
            headers=self._headers,
            json={
                "model": self._model,
                "query": query,
                # 重排看的是原文。拼进去的文件名和标题只用于检索，不参与重排
                "documents": [h.chunk.text for h in hits],
                "top_n": top_n,
            },
            timeout=30,
        )
        response.raise_for_status()
        return [
            Hit(hits[r["index"]].chunk, r["relevance_score"])
            for r in response.json()["results"]
        ]
