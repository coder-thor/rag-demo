"""small2big：照 LangChain 的 ParentDocumentRetriever 写的。建索引和检索都走它。

LangChain 里切分器只管切，父子块由 ParentDocumentRetriever 这个检索器来组合，存和取都在它里面：
- 存（对应 _split_docs_for_adding）：parent_splitter 先切大块，每个大块再交给 child_splitter 切小块，
  小块的 metadata 里记上父块 id。只有小块算向量、进向量库，大块原文按 id 另存。
- 取（对应 _get_relevant_documents）：向量检索命中的是小块，按命中顺序取出父块 id，
  同一个父块只取一次，再按 id 取回父块原文。

parent_splitter 是 None 时不切大块，整篇文档就是一个父块，这也是 LangChain 的默认行为。

比 LangChain 多一个 enrich 参数：子块切完、算向量之前，补检索文本（拼文件名和标题）。
LangChain 的 ParentDocumentRetriever 没有这一步，切出来是什么就存什么。
"""

from dataclasses import replace
from typing import Literal

from langchain_core.documents import Document as LCDocument

from rag.config import Settings
from rag.embedder import Embedder
from rag.indexing.chunking import Chunk, Chunker, ChunkSet, create_chunker, to_chunk, to_lc_document
from rag.indexing.chunking.recursive import RecursiveChunker
from rag.indexing.enrich import enrich as enrich_chunks
from rag.indexing.loader import Document
from rag.logger import log_block, log_line
from rag.retrieval.search import search
from rag.vectorstore import Hit, VectorStore

# 父子切 compose
class ParentDocumentRetriever:
    def __init__(
        self,
        child_splitter: Chunker,
        parent_splitter: Chunker | None = None,
        enrich: Literal["none", "metadata"] = "none",
    ) -> None:
        self.child_splitter = child_splitter  # 切小块：fixed / recursive / markdown 三个 chunker 之一
        self.parent_splitter = parent_splitter  # 切大块：None 表示整篇文档就是一个父块
        self.enrich = enrich  # 补检索文本：none 不补；metadata 在每个子块前面拼文件名和标题

    def split_for_adding(self, documents: list[Document]) -> ChunkSet:
        parent_rule = "整篇文档" if self.parent_splitter is None else self.parent_splitter.name
        log_block(f"\n######## 开始切块：{len(documents)} 篇，父块用{parent_rule}，子块用{self.child_splitter.name} ########")
        # 只放子块：第二步切出来的小块。会算向量、进向量库，检索时靠它们去匹配问题。
        # 第一步切出来的父块不会放进这里，不算向量，也不会被检索到
        chunks: list[Chunk] = []
        # 只放父块：父块 id -> 父块原文。不算向量，命中子块以后按子块的 parent_id 到这里取原文
        parents: dict[str, str] = {} # { parentblockid: 切出来的块的内容 }
        for document in documents:
            pieces = []
            # 第一步：切父块。父块只进 parents，不进 chunks
            for parentBlock in self._split_parents(to_lc_document(document)):
                parents[parentBlock.metadata["parent_id"]] = parentBlock.page_content
                # 第二步：每个父块切子块。父块 metadata 里的 parent_id 会带到每个子块上
                pieces.extend(self.child_splitter.split(parentBlock))
            # 进 chunks 的只有第二步切出来的子块
            for i, piece in enumerate(pieces, start=1):
                chunks.append(to_chunk(document.name, i, piece))
        log_block(f"######## 切块结束：{len(chunks)} 个子块，{len(parents)} 个父块 ########")
        # 第三步：补检索文本。只改子块的 embed_text，父块和子块原文 text 都不动
        return enrich_chunks(ChunkSet(chunks=chunks, parents=parents), self.enrich)

    async def retrieve(self, store: VectorStore, embedder: Embedder, query: str, k: int) -> list[Hit]:
        # 第一步：向量检索，命中的是小块
        child_hits = await search(store, embedder, query, k)
        print(f"\n命中的子块：{' | '.join(h.chunk.id for h in child_hits)}")
        log_line("命中子块 --- " + " | ".join(f"{h.chunk.id}→{h.chunk.parent_id}" for h in child_hits))

        # 第二步：按命中顺序换成父块，同一个父块只取一次
        parent_hits: list[Hit] = []
        seen: set[str] = set()
        for hit in child_hits:
            parent_id = hit.chunk.parent_id
            # 多个字块引用同一个父块的时候重复查询
            # 这一个父块的原文里有所有子块的内容
            if parent_id in seen:
                continue
            seen.add(parent_id)
            # 通过 parent 从数据库里找到对应的父块的全量文本内容
            text = await store.parent(parent_id)
            if text is None:
                continue
            # id 和原文换成父块的；标题清空，因为父块不只属于小块所在的那一节；分数沿用命中它的小块
            # 字块的这个metadata是可以和父块共用 文档标题
            parent = replace(hit.chunk, id=parent_id, text=text, embed_text=text, headers=[])
            parent_hits.append(Hit(parent, 0)) # 字块的召回分数在后续的流程中是没有任何意义的， 因为我们后续本身就要全部用父块去操作了
        return parent_hits

    def _split_parents(self, document: LCDocument) -> list[LCDocument]:
        name = document.metadata["source"] #文档名称
        if self.parent_splitter is None:
            parent = LCDocument(page_content=document.page_content, metadata={**document.metadata, "parent_id": name})
            return [parent]

        log_block(f"切父块：{name}")
        # 24000 n个接近 2400token 的父块
        parents = self.parent_splitter.split(document)
        for i, parent in enumerate(parents, start=1):
            parent.metadata["parent_id"] = f"{name}#p{i}"
        return parents


def create_parent_document_retriever(settings: Settings) -> ParentDocumentRetriever:
    parent_splitter = None
    if settings.parent_chunk_size is not None:
        # 递归切
        parent_splitter = RecursiveChunker(settings.parent_chunk_size, settings.parent_chunk_overlap)
    return ParentDocumentRetriever(
        child_splitter=create_chunker(settings),
        parent_splitter=parent_splitter,
        enrich=settings.enrich,
    )
