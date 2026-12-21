"""递归切：按分隔符从粗到细一层层试，段落、换行、句号、逗号……尽量不把一段话劈开。

LangChain 切块指南里推荐的默认切法。分隔符换成中文那一套：LangChain 文档里写明，
中文这类没有词边界的语言用默认分隔符会把词劈开，要补上句号、逗号、顿号。
"""

from langchain_core.documents import Document as LCDocument
from langchain_text_splitters import RecursiveCharacterTextSplitter

from rag.indexing.chunking.base import CHINESE_SEPARATORS, log_split


class RecursiveChunker:
    name = "递归切"

    def __init__(self, chunk_size: int, chunk_overlap: int) -> None:
        self._splitter = RecursiveCharacterTextSplitter(
            # 2400 token  400 128
            separators=CHINESE_SEPARATORS,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            add_start_index=True,
        )

    def split(self, document: LCDocument) -> list[LCDocument]:
        pieces = self._splitter.split_documents([document])
        log_split("recursive splitter（递归切）", document, pieces)
        return pieces
