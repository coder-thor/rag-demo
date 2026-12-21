"""补检索文本：决定每一块拿什么文字去算向量。切完块以后、算向量之前做。

none：原文是什么就拿什么去检索。
metadata：把文件名和标题路径拼在原文前面，再拿去检索。原文 text 不动，交给大模型的还是原文。

拼进去的是文件名，不是章节标题：熔断文档的章节叫「描述」，里面没有 api-breaker，名字只在文件名里。
"""

from dataclasses import replace
from typing import Literal

from rag.indexing.chunking import Chunk, ChunkSet
from rag.indexing.chunking.base import with_embed_text
from rag.logger import log_block


def enrich(chunk_set: ChunkSet, mode: Literal["none", "metadata"]) -> ChunkSet:
    if mode == "none":
        log_block("补检索文本：不补，原文直接算向量")
        return chunk_set

    chunks = [with_embed_text(chunk, f"{metadata_line(chunk)}\n{chunk.text}") for chunk in chunk_set.chunks]
    log_block(f"补检索文本：每块前面拼一行，比如「{metadata_line(chunks[0])}」")
    return replace(chunk_set, chunks=chunks)


def metadata_line(chunk: Chunk) -> str:
    line = f"文档：{chunk.doc_name}" # 文档名称 
    if chunk.headers:
        line += f"　章节：{' > '.join(chunk.headers)}"
    return line
