"""按标题切。LangChain 切块指南里给 Markdown 的做法，分两步：

第一步，MarkdownHeaderTextSplitter 按 #、##、### 切成一节一节，每节的标题记在 metadata 里。
第二步，节可能比 chunk_size 长，再交给 RecursiveCharacterTextSplitter.split_documents 按长度切。
不超过 chunk_size 的节原样保留；切出来的每块都继承这一节 metadata 里的标题。

重叠只发生在同一节内部，不会跨节，这是 LangChain 文档里写明的行为。
"""

from langchain_core.documents import Document as LCDocument
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

from rag.indexing.chunking.base import CHINESE_SEPARATORS, HEADERS, log_split


class MarkdownChunker:
    name = "按标题切" # ##  ### 

    def __init__(self, chunk_size: int, chunk_overlap: int) -> None:
        # strip_headers 用默认值 True：标题行从正文里拿掉，只记在 metadata 里
        # 标题
        self._header_splitter = MarkdownHeaderTextSplitter(HEADERS)
        # 递归
        self._size_splitter = RecursiveCharacterTextSplitter(
            separators=CHINESE_SEPARATORS,
            chunk_size=chunk_size, # 单个块的最大长度
            chunk_overlap=chunk_overlap,
            add_start_index=True,
        )

    def split(self, document: LCDocument) -> list[LCDocument]:
        # 第一步：按标题切成节。split_text 只认文本，切出来的节只带标题，文件名这些要自己补回去
        sections = self._header_splitter.split_text(document.page_content)
        # 我们的文章已经被拆成一节一节的内容 每一节内容就是一个标题块  h1 h2 h3 ### ## 
        for section in sections:
            # section.metadata = { ...document.metadata, ...section.metadata } 文件标题 文件的大小等等， 这一块的标题信息 h1: xxx
            section.metadata = {**document.metadata, **section.metadata}

        # 第二步：每一节再按长度切，标题跟着 metadata 带到每一块上
        # 我们通过这个标题切出来的块是不是很有可能会超过 embedding 模型的大小 所以我们必须再把超过大小的 section 给递归切开一下
        # 500token
        # 300 token
        # h1 600token 继续切  200token
        pieces = self._size_splitter.split_documents(sections)
        log_split(f"markdown splitter（按标题切）：先切成 {len(sections)} 节，再按长度切", document, pieces)
        return pieces
