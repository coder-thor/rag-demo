"""切块的数据结构和接口。固定长度、递归、按标题三种切法各写一个，形状都和 Chunker 一样。

切块发生在解析之后、转向量之前。切分器之间传的是 LangChain 的 Document（page_content + metadata），
切完以后再转成我们自己的 Chunk，交给后面算向量和存储。
"""

from dataclasses import dataclass, replace
from typing import Protocol

from langchain_core.documents import Document as LCDocument

from rag.logger import log_block, preview

# 中文分隔符：LangChain 默认的 ["\n\n", "\n", " ", ""] 是给英文设计的，中文要补上句号、逗号、顿号
CHINESE_SEPARATORS = ["\n\n", "\n", "。", "！", "？", "；", "，", "、", " ", ""]


@dataclass(frozen=True)
class Chunk:
    id: str  # 「文档名#块号」，比如 09-api-breaker熔断#3
    doc_name: str  # 出自哪个文件
    index: int  # 在这篇文档里是第几块，从 1 开始
    text: str  # 原文：交给 rerank 和大模型、展示给人看的都是它
    embed_text: str  # 检索用的文本：拼了文件名、标题以后和 text 不同；不拼时两者一样
    headers: list[str]  # 标题路径，比如 ["描述"]。按标题切时才有
    start: int  # LangChain 的 start_index：在切出这一块的那段文本里从第几个字符开始
    parent_id: str  # 这一块所在的父块 id。父块是整篇文档时，就是文档名


class Chunker(Protocol):
    name: str  # 给人看的名字，比如「递归切」

    # # ## 
    def split(self, document: LCDocument) -> list[LCDocument]:
        """把一段文本切成块。metadata 原样带到每一块上，再加上 start_index。"""
        ...


def with_embed_text(chunk: Chunk, embed_text: str) -> Chunk:
    return replace(chunk, embed_text=embed_text)


def shared_chars(previous: str, current: str) -> int:
    """previous 的结尾和 current 的开头相同的字符数，也就是两块实际重叠了多少。"""
    for n in range(min(len(previous), len(current)), 0, -1):
        # 表格每行都以 | 开头、结尾，只重合一两个标点不算重叠
        if n >= 4 and current.startswith(previous[-n:]):
            return n
    return 0


HEADERS = [("#", "h1"), ("##", "h2"), ("###", "h3")]


def headers_of(metadata: dict) -> list[str]:
    """按 h1、h2、h3 的顺序取出这一块有的标题，比如 ["网关手册", "熔断"]。没按标题切过就是空列表。"""
    headers = []
    for _, key in HEADERS:
        if key in metadata:
            headers.append(metadata[key])
    return headers


def log_split(title: str, document: LCDocument, pieces: list[LCDocument]) -> None:
    """切完一次写一段日志：切的是哪段文本、切成几块、每块多长、属于哪个章节、开头几个字。"""
    lines = [
        f"========= 触发 {title} =========",
        f"{document.metadata.get('parent_id', document.metadata['source'])}，{len(document.page_content)} 字符 → {len(pieces)} 块",
    ]
    for i, piece in enumerate(pieces, start=1):
        section = " > ".join(headers_of(piece.metadata))
        section = f"｜{section}" if section else ""
        lines.append(f"  块 {i}：{len(piece.page_content)} 字符{section}｜{preview(piece.page_content)}")
    log_block("\n".join(lines))
