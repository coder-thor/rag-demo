"""评测：拿 eval/questions.json 里的一组问题，比较不同配置能不能把正确的文档找回来。

每个问题标了答案出自哪篇文档。对每个配置统计两个数：
- 命中率：正确文档出现在向量检索前 k 块里的问题占多少
- MRR：正确文档第一次出现的名次取倒数，再对所有问题求平均。排第 1 记 1，排第 2 记 0.5，没出现记 0
只看向量检索这一步，不经过重排和大模型，这样比较的就是切块和补检索文本本身的差别。
"""

import json
from dataclasses import dataclass
from pathlib import Path

from rag.config import Settings
from rag.embedder import Embedder
from rag.retrieval.parent_document import create_parent_document_retriever
from rag.indexing.index import build_index
from rag.indexing.loader import Document
from rag.vectorstore.local import LocalVectorStore

QUESTIONS_FILE = Path("eval/questions.json")


@dataclass(frozen=True)
class Case:
    question: str
    doc: str  # 答案出自哪篇文档


def load_cases() -> list[Case]:
    raw = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))
    return [Case(**item) for item in raw]


async def evaluate(documents: list[Document], settings: Settings, configs: list[dict], k: int) -> None:
    cases = load_cases()
    embedder = Embedder(settings)
    # 同一个问题在所有配置里只转一次向量
    try:
        query_vectors = await embedder.embed([c.question for c in cases])
        rows = []
        for config in configs:
            current = settings.model_copy(update=config)
            chunk_set = create_parent_document_retriever(current).split_for_adding(documents)
            index = await build_index(chunk_set.chunks, chunk_set.parents, embedder)
            store = LocalVectorStore(Path("/tmp/rag-demo-eval"))  # 只放内存，评测不落盘
            store._index = index
            hits_at_k = 0
            reciprocal_ranks = []  # 正确文档第一次出现的名次取倒数；没出现记 0
            misses = []
            for case, vector in zip(cases, query_vectors, strict=True):
                found = [h.chunk.doc_name for h in await store.search(vector, k)]
                if case.doc in found:
                    hits_at_k += 1
                    reciprocal_ranks.append(1 / (found.index(case.doc) + 1))
                else:
                    reciprocal_ranks.append(0.0)
                    misses.append(case.question)
            mrr = sum(reciprocal_ranks) / len(cases)
            rows.append((config, len(chunk_set.chunks), hits_at_k / len(cases), mrr, misses))
    finally:
        await embedder.close()

    print(f"\n{len(cases)} 个问题，看正确文档有没有出现在向量检索前 {k} 块里\n")
    print(f"{'配置':<44}{'块数':>6}{'命中率':>8}{'MRR':>8}")
    for config, count, rate, mrr, _ in rows:
        print(f"{_label(config):<44}{count:>6}{rate:>8.0%}{mrr:>8.3f}")
    for config, _, _, _, misses in rows:
        if misses:
            print(f"\n{_label(config)} 没命中的问题：")
            for q in misses:
                print(f"  - {q}")


def _label(config: dict) -> str:
    defaults = Settings.model_fields
    merged = {**{k: defaults[k].default for k in ("chunker", "chunk_size", "enrich")}, **config}
    return f"{merged['chunker']} size={merged['chunk_size']} enrich={merged['enrich']}"
