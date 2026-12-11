"""入口。

uv run main.py --index    建索引，存到 storage/
"""

import argparse
import asyncio
import sys

from rag.config import get_settings
from rag.embedder import Embedder
from rag.indexing.index import build_index, save_index
from rag.indexing.loader import load_documents
from rag.logger import log_line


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


def main() -> None:
    sys.stdout.reconfigure(line_buffering=True)

    # argparse： 解析命令行参数
    # uv run main.py --index
    parser = argparse.ArgumentParser(description="最小 RAG：建索引")
    parser.add_argument("--index", action="store_true", help="建索引并保存")
    args = parser.parse_args()
    if not args.index:
        sys.exit("建索引：uv run main.py --index")
    asyncio.run(run_index())


if __name__ == "__main__":
    main()
