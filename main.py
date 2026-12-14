"""入口。

uv run main.py --index    建索引，存到 .env 里 VECTOR_STORE 指定的地方（默认 storage/）
uv run main.py            加载索引，在终端里提问
"""

import argparse
import asyncio
import sys

# 
from prompt_toolkit import PromptSession
from prompt_toolkit.history import InMemoryHistory
from prompt_toolkit.patch_stdout import patch_stdout

from rag.config import get_settings
from rag.embedder import Embedder
from rag.generation.generator import Generator
from rag.indexing.index import build_index
from rag.indexing.loader import load_documents
from rag.logger import log_line
from rag.retrieval.reranker import Reranker
from rag.retrieval.search import Hit, search
from rag.vectorstore import create_vector_store

RECALL_K = 5
FINAL_K = 3


async def run_index() -> None:
    settings = get_settings() # 加载配置
    # 加载向量数据库的所有文档对吧
    documents = load_documents(settings.knowledge_dir)
    print(f"读到 {len(documents)} 篇文档，正在请求 {settings.embedding_model} 转成向量。", flush=True)
    log_line(f"索引 --- 开始请求 {settings.embedding_model}，共 {len(documents)} 篇")
    embedder = Embedder(settings)
    try:
        index = await build_index(documents, embedder) # 闭着眼睛想： for循环 documents， 然后每个区调用 embedder 的 embed 方法
    finally:
        await embedder.close() # 子进程 astra 他比较喜欢写这种看起来高大上的代码
    # 工厂按 .env 的 VECTOR_STORE 挑 adapter：local 落盘到 storage/，pgvector 写进数据库
    store = create_vector_store(settings)
    try:
        await store.setup() # 初始化只在这里做一次：本地建 storage/ 目录，pgvector 建表和索引
        await store.save(index) # 把 index实例里存的向量数据和 documents 元数据存起来
    finally:
        await store.close()
    log_line(f"索引 --- {len(documents)} 篇已写入 {store.name} 模型 {index.model}")

    print(f"索引完成：{len(documents)} 篇文档，模型 {index.model}，存到 {store.name}")
    print("每条向量的长度：")
    for document, length in index.lengths():
        print(f"  {length:.4f}  {document.name}")


async def run_chat() -> None:
    settings = get_settings()
    # 加载我们再索引阶段生成的向量数据，存在哪由 adapter 决定
    store = create_vector_store(settings)
    info = await store.info()
    if info is None:
        await store.close()
        sys.exit(f"{store.name} 里还没有索引，先运行：uv run main.py --index")
    if info.model != settings.embedding_model:
        await store.close()
        sys.exit(
            f"索引是用 {info.model} 建的，现在配置的是 {settings.embedding_model}。"
            "文档和问题必须用同一个模型转向量，先重新运行：uv run main.py --index"
        )

    embedder = Embedder(settings)
    reranker = Reranker(settings) # 等会我们一定会调用reranker上的rerank方法去做重排序
    generator = Generator(settings) # 我们会把 rerank 结束以后的所有筛选完成的文章发给 llm 让他去做决策
    session = PromptSession(history=InMemoryHistory()) # 和命令行交互相关的
    print(f"已加载索引：{store.name}，{info.count} 篇文档。Ctrl+C 退出。")

    try:
        with patch_stdout():
            while True:
                try:
                    question = (await session.prompt_async("问题> ")).strip()
                except EOFError:
                    print()
                    break
                except KeyboardInterrupt:
                    print()
                    break
                if not question:
                    continue

                try:
                    log_line(f"问题 --- {question}")
                    candidates = await search(store, embedder, question, RECALL_K) # 拿到了topk 的前 n 篇文章
                    # 拿到 biencoder 的文章以后要干嘛  再 rerank
                    _print_hits(f"向量检索 top {RECALL_K}（余弦相似度）", candidates)
                    log_line("向量检索 --- " + " | ".join(f"{h.document.name} {h.score:.4f}" for h in candidates))
                    final = reranker.rerank(question, candidates, FINAL_K)
                    _print_hits(f"重排后 top {FINAL_K}（相关性分数）", final)
                    log_line("重排 --- " + " | ".join(f"{h.document.name} {h.score:.4f}" for h in final))
                    answer = generator.answer(question, final)
                    log_line(f"回答 --- {answer}")
                    print(f"\n回答：\n{answer}\n")
                except KeyboardInterrupt:
                    print()
                    break
    finally:
        await embedder.close()
        await store.close()


def _print_hits(title: str, hits: list[Hit]) -> None:
    print(f"\n{title}")
    for rank, hit in enumerate(hits, start=1):
        print(f"  {rank}. {hit.score:.4f}  {hit.document.name}")


def main() -> None:
    sys.stdout.reconfigure(line_buffering=True)

    # argparse： 解析命令行参数
    # uv run main.py --index
    parser = argparse.ArgumentParser(description="最小 RAG：建索引，或者在终端里提问")
    parser.add_argument("--index", action="store_true", help="建索引并保存，不进入问答")
    args = parser.parse_args()
    # 如果命令行参数带了--index 就执行 run_index 否则 run_chat
    # 在 rag 中， agent 工程师主要负责的是啥？ 2 个阶段 一个索引 一个检索
    asyncio.run(run_index() if args.index else run_chat())


# 我们的rerank方式是取固定前三

# 我们现在做这个rerank 是固定前三 那么它还是有可能取到无关的数据
# 所以大家实现一种新的做法：1. 采取绝对分数线的做法 2. 采取比例制计算也就是低于第一名百分之多少的文章会被切掉 3. 更精细的混合做法

if __name__ == "__main__":
    main()
