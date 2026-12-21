"""入口。

uv run main.py --show-chunks        只切块，打印每块的边界、重叠和检索文本，不调模型
uv run main.py --index              切块、转向量，存到 .env 里 VECTOR_STORE 指定的地方
uv run main.py                      加载索引，在终端里提问
uv run main.py --eval               用 eval/questions.json 比较几种切块配置的命中率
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
from rag.evaluation import evaluate
from rag.indexing.chunking.base import shared_chars
from rag.indexing.index import build_index
from rag.indexing.loader import load_documents
from rag.logger import log_line
from rag.retrieval.parent_document import create_parent_document_retriever
from rag.retrieval.reranker import Reranker
from rag.retrieval.search import Hit
from rag.vectorstore import create_vector_store

RECALL_K = 5
FINAL_K = 3


async def run_index() -> None:
    settings = get_settings() # 加载配置
    # 加载向量数据库的所有文档对吧
    documents = await load_documents(settings)
    # 解析之后、转向量之前：切父块、切子块、补检索文本。chunk_set.chunks 里每个子块都带好了 embed_text
    chunk_set = create_parent_document_retriever(settings).split_for_adding(documents)
    print(
        f"读到 {len(documents)} 篇文档，用「{settings.chunker}」切成 {len(chunk_set.chunks)} 块，"
        f"正在请求 {settings.embedding_model} 转成向量。",
        flush=True,
    )
    log_line(f"索引 --- 开始请求 {settings.embedding_model}，共 {len(chunk_set.chunks)} 块")
    embedder = Embedder(settings)
    try:
        index = await build_index(chunk_set.chunks, chunk_set.parents, embedder)
    finally:
        await embedder.close() # 子进程 astra 他比较喜欢写这种看起来高大上的代码
    # 工厂按 .env 的 VECTOR_STORE 挑 adapter：local 落盘到 storage/，pgvector 写进数据库
    store = create_vector_store(settings)
    try:
        await store.setup() # 初始化只在这里做一次：本地建 storage/ 目录，pgvector 建表和索引
        # index: 有 parent 父块 也有 chunks 字块
        await store.save(index) # 把 index实例里存的向量数据和 documents 元数据存起来
    finally:
        await store.close()
    log_line(f"索引 --- {len(index.chunks)} 块已写入 {store.name} 模型 {index.model}")

    print(f"索引完成：{len(index.chunks)} 块，模型 {index.model}，存到 {store.name}")


async def run_show_chunks(doc_name: str | None) -> None:
    """不调模型。看切块结果：每块从哪开始、和上一块重叠多少、拿去检索的文本长什么样。"""
    settings = get_settings()
    documents = await load_documents(settings)
    chunk_set = create_parent_document_retriever(settings).split_for_adding(documents)
    print(
        f"切法 {settings.chunker}，chunk_size={settings.chunk_size}，chunk_overlap={settings.chunk_overlap}，"
        f"parent_chunk_size={settings.parent_chunk_size or '整篇'}，enrich={settings.enrich}：{len(documents)} 篇切成 {len(chunk_set.chunks)} 块，父块 {len(chunk_set.parents)} 个\n"
    )
    by_doc: dict[str, int] = {}
    for chunk in chunk_set.chunks:
        by_doc[chunk.doc_name] = by_doc.get(chunk.doc_name, 0) + 1
    for name, count in by_doc.items():
        print(f"  {name}：{count} 块")

    target = doc_name or "09-api-breaker熔断"
    print(f"\n===== {target} 的每一块 =====")
    previous = None
    for chunk in chunk_set.chunks:
        if chunk.doc_name != target:
            continue
        overlap = ""
        if previous is not None and previous.parent_id == chunk.parent_id:
            # 上一块的结尾有多少字符，原样出现在这一块的开头
            overlap = f"，和上一块重叠 {shared_chars(previous.text, chunk.text)} 字符"
        headers = f"，章节 {' > '.join(chunk.headers)}" if chunk.headers else ""
        parent = f"，父块 {chunk.parent_id}"
        print(f"\n[{chunk.id}] start_index={chunk.start}，{len(chunk.text)} 字符{overlap}{headers}{parent}")
        if chunk.embed_text != chunk.text:
            print(f"  检索文本第一行：{chunk.embed_text.splitlines()[0]}")
        print("  " + chunk.text.replace("\n", "\n  "))
        previous = chunk


async def run_eval() -> None:
    settings = get_settings()
    documents = await load_documents(settings)
    configs = [
        {"chunker": "fixed", "enrich": "none"},
        {"chunker": "recursive", "enrich": "none"},
        {"chunker": "markdown", "enrich": "none"},
        {"chunker": "markdown", "enrich": "metadata"},
        {"chunker": "recursive", "enrich": "metadata"},
    ]
    await evaluate(documents, settings, configs, RECALL_K)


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
    # small2big：检索交给 ParentDocumentRetriever，命中小块、返回父块
    retriever = create_parent_document_retriever(settings)
    session = PromptSession(history=InMemoryHistory()) # 和命令行交互相关的
    print(f"已加载索引：{store.name}，{info.count} 个子块。Ctrl+C 退出。")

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
                    # 搜 top k 个子块，按顺序换成父块，同一个父块只留一次。重排的是父块
                    # 多个父块吧
                    candidates = await retriever.retrieve(store, embedder, question, RECALL_K)
                    _print_hits("换成父块以后（分数是命中它的子块的余弦相似度）", candidates)
                    log_line("向量检索 --- " + " | ".join(f"{h.chunk.id} {h.score:.4f}" for h in candidates))
                    # 拿到 biencoder 的块以后要干嘛  再 rerank
                    final = reranker.rerank(question, candidates, FINAL_K)
                    _print_hits(f"重排后 top {FINAL_K}（相关性分数）", final)
                    log_line("重排 --- " + " | ".join(f"{h.chunk.id} {h.score:.4f}" for h in final))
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
        preview = hit.chunk.text.replace("\n", " ")[:40]
        print(f"  {rank}. {hit.score:.4f}  {hit.chunk.id}  {preview}")


def demo_docx() -> None:
    """不调模型。看 handbook.docx 的 XML、段落和表格。"""
    from docx import Document
    from docx.text.paragraph import Paragraph
    from openai import AsyncOpenAI

    from rag.indexing.parsers.docx import DocxParser

    document = Document("knowledge/handbook.docx")
    # body 是节点对象，打印它只有一个地址。字在 .xml 里。
    print("===== document.element.body.xml =====")
    print(document.element.body.xml)
    log_line(f"docx demo --- body.xml {len(document.element.body.xml)} 字符，已打印到终端")

    # settings = get_settings()
    # client = AsyncOpenAI(api_key=settings.siliconflow_api_key, base_url=settings.siliconflow_base_url, timeout=30)
    # parser = DocxParser(settings, client)
    # for item in parser._iter_body(document):
    #     if isinstance(item, Paragraph):
    #         heading = parser._heading(item)
    #         images = parser._paragraph_images(item)
    #         shown = heading or item.text.strip()
    #         print(f"\n段落 样式={parser._style_name(item)}")
    #         print(f"  -> {shown}")
    #         print(f"  图片 {len(images)} 张，字节 {[len(blob) for blob in images]}")
    #         log_line(f"docx demo --- 段落 {shown[:40]} 图片={len(images)}")
    #         # 下面这行才把图片交给 Qwen3-VL。demo 不跑。
    #         # description = await describe(client, settings.vision_model, DIAGRAM_PROMPT, images[0])
    #     else:
    #         block = parser._table_block(item)
    #         print("\n表格")
    #         print(block.text if block is not None else "(空表)")


def demo_pdf() -> None:
    """不调模型。看 manual.pdf 有几页、每页抽出几张图。"""
    import pypdfium2 as pdfium
    from openai import AsyncOpenAI

    from rag.indexing.parsers.pdf import PdfParser

    settings = get_settings()
    client = AsyncOpenAI(api_key=settings.siliconflow_api_key, base_url=settings.siliconflow_base_url, timeout=30)
    parser = PdfParser(settings, client)
    pdf = pdfium.PdfDocument("knowledge/manual.pdf")
    print(f"页数 {len(pdf)}")
    log_line(f"pdf demo --- 页数 {len(pdf)}")
    try:
        for index, page in enumerate(pdf, start=1):
            try:
                images = parser._page_images(page)
                print(f"第 {index} 页，嵌图 {len(images)} 张，字节 {[len(image) for image in images]}")
                log_line(f"pdf demo --- 第 {index} 页 嵌图 {len(images)} 张")
            finally:
                page.close()
    finally:
        pdf.close()
    print("整页交给 PaddleOCR-VL、嵌图交给 Qwen3-VL，都在 PdfParser._parse_page 里，demo 不调")


def demo_image() -> None:
    """不调模型。看 screenshot.png 会不会因为太小被丢掉。"""
    from pathlib import Path

    from rag.indexing.parsers.vision import png_or_skip

    path = Path("knowledge/screenshot.png")
    png = png_or_skip(path.read_bytes())
    if png is None:
        print(f"{path.name} 宽或高小于 80 像素，不会送去识别")
        log_line(f"image demo --- {path.name} 跳过")
        return
    print(f"{path.name} 可识别，png {len(png)} 字节")
    print("下一行才调 PaddleOCR-VL。字数少于 30 再调 Qwen3-VL。demo 不调。")
    log_line(f"image demo --- {path.name} png {len(png)} 字节")


def main() -> None:
    sys.stdout.reconfigure(line_buffering=True)

    # argparse： 解析命令行参数
    # uv run main.py --index
    parser = argparse.ArgumentParser(description="最小 RAG：建索引，或者在终端里提问")
    parser.add_argument("--index", action="store_true", help="建索引并保存，不进入问答")
    parser.add_argument("--show-chunks", nargs="?", const="", metavar="文档名", help="只切块并打印，不调模型")
    parser.add_argument("--eval", action="store_true", help="比较几种切块配置的命中率")
    args = parser.parse_args()
    # 如果命令行参数带了--index 就执行 run_index 否则 run_chat
    # 在 rag 中， agent 工程师主要负责的是啥？ 2 个阶段 一个索引 一个检索

    # 教学 demo，不调模型。要看某一段时：注释掉下面的 asyncio.run，再取消对应那一行的注释。
    # demo_docx()
    # demo_pdf()
    # demo_image()
    if args.show_chunks is not None:
        asyncio.run(run_show_chunks(args.show_chunks or None))
    elif args.eval:
        asyncio.run(run_eval())
    else:
        asyncio.run(run_index() if args.index else run_chat())


# 我们的rerank方式是取固定前三

# 我们现在做这个rerank 是固定前三 那么它还是有可能取到无关的数据
# 所以大家实现一种新的做法：1. 采取绝对分数线的做法 2. 采取比例制计算也就是低于第一名百分之多少的文章会被切掉 3. 更精细的混合做法

if __name__ == "__main__":
    main()
