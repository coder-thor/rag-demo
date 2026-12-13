"""入口。

uv run main.py --index    建索引，存到 storage/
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
from rag.indexing.index import build_index, load_index, save_index
from rag.indexing.loader import load_documents
from rag.logger import log_line
from rag.retrieval.reranker import Reranker
from rag.retrieval.search import Hit, search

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
    save_index(index, settings.index_dir) # 把 index实例里存的向量数据和 documents 元数据落盘
    log_line(f"索引 --- {len(documents)} 篇已写入 {settings.index_dir} 模型 {index.model}")

    print(f"索引完成：{len(documents)} 篇文档，模型 {index.model}，存到 {settings.index_dir}/")
    print("每条向量的长度：")
    for document, length in index.lengths():
        print(f"  {length:.4f}  {document.name}")


async def run_chat() -> None:
    settings = get_settings()
    try:
        # 加载我们再索引阶段生成向量数据 storage
        # index: 就是我们所有的 documents.json以及对应的 vectotrs.npy
        index = load_index(settings.index_dir)
    except FileNotFoundError:
        sys.exit("还没有索引，先运行：uv run main.py --index")
    if index.model != settings.embedding_model:
        sys.exit(
            f"索引是用 {index.model} 建的，现在配置的是 {settings.embedding_model}。"
            "文档和问题必须用同一个模型转向量，先重新运行：uv run main.py --index"
        )

    embedder = Embedder(settings)
    reranker = Reranker(settings) # 等会我们一定会调用reranker上的rerank方法去做重排序
    generator = Generator(settings) # 我们会把 rerank 结束以后的所有筛选完成的文章发给 llm 让他去做决策
    session = PromptSession(history=InMemoryHistory()) # 和命令行交互相关的
    print(f"已加载索引：{len(index.documents)} 篇文档。Ctrl+C 退出。")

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
                    candidates = await search(index, embedder, question, RECALL_K) # 拿到了topk 的前 n 篇文章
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


if __name__ == "__main__":
    main()
