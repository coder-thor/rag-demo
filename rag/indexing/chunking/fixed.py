"""固定长度切：每 chunk_size 个字符切一刀，不看内容。用 LangChain 的 CharacterTextSplitter，分隔符设成空串。

Databricks 的官方文档里说，这种切法很少能用在生产环境（rarely works for production-grade applications），
这里放着是为了和另外两种切法对比。
"""

from langchain_core.documents import Document as LCDocument
from langchain_text_splitters import CharacterTextSplitter

from rag.indexing.chunking.base import log_split


class FixedChunker:
    name = "固定长度切"

    def __init__(self, chunk_size: int, chunk_overlap: int) -> None:
        # separator="" 表示不找分隔符，直接按字符数切；is_separator_regex 必须显式给，否则新版本会报警告
        self._splitter = CharacterTextSplitter(
            separator="", # 。
            is_separator_regex=False,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            add_start_index=True,  # 记下每块的起始位置，放进 metadata["start_index"]
        )

    def split(self, document: LCDocument) -> list[LCDocument]:
        pieces = self._splitter.split_documents([document])
        log_split("fixed splitter（固定长度切）", document, pieces)
        return pieces
