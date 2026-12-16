"""读知识库。

md 原样读。pdf、docx、图片先解析成 markdown。一篇文件仍然是一篇文档，这里不切块。
"""

from dataclasses import dataclass
from pathlib import Path

from openai import AsyncOpenAI

from rag.config import Settings
from rag.indexing.parsers import SUPPORTED_SUFFIXES
from rag.indexing.parse import parse_file

SKIP = {"来源.md"}


@dataclass(frozen=True)
class Document:
    name: str
    text: str


async def load_documents(settings: Settings) -> list[Document]:
    paths = _knowledge_files(settings.knowledge_dir)
    client = AsyncOpenAI(
        api_key=settings.siliconflow_api_key,
        base_url=settings.siliconflow_base_url,
        timeout=180,
    )
    documents: list[Document] = []
    try:
        for path in paths: # xxx.pdf, xxx.docx
            text = await parse_file(path, settings, client)
            if not text.strip():
                continue
            documents.append(Document(name=path.stem, text=text))
    finally:
        await client.close()
    return documents


def _knowledge_files(directory: Path) -> list[Path]:
    return sorted(
        path
        for path in directory.iterdir()
        if path.is_file()
        and not path.name.startswith(".")
        and path.name not in SKIP
        and path.suffix.lower() in SUPPORTED_SUFFIXES
    )


# 返回的每篇文档都会交给 embedding 模型。格式差异在 parsers/ 的工厂里。