"""解析器的工厂：按文件后缀挑一个 parser。新增一种格式，就是新写一个 parser，再在这里加一个分支。"""

from pathlib import Path

from openai import AsyncOpenAI

from rag.config import Settings
from rag.indexing.parsers.base import Block, Parser
from rag.indexing.parsers.docx import DocxParser
from rag.indexing.parsers.image import ImageParser
from rag.indexing.parsers.markdown import MarkdownParser
from rag.indexing.parsers.pdf import PdfParser

__all__ = ["Block", "Parser", "SUPPORTED_SUFFIXES", "create_parser"]

# loader 用这份名单过滤 knowledge/。和下面的 match 是同一份后缀，加格式时两处一起改。
SUPPORTED_SUFFIXES = {".md", ".pdf", ".docx", ".png", ".jpg", ".jpeg"}


def create_parser(path: Path, settings: Settings, client: AsyncOpenAI) -> Parser:
    match path.suffix.lower():
        case ".md":
            return MarkdownParser()
        case ".pdf":
            return PdfParser(settings, client)
        case ".docx":
            return DocxParser(settings, client)
        case ".png" | ".jpg" | ".jpeg":
            return ImageParser(settings, client)
        case _:
            raise RuntimeError(f"不支持的文件类型：{path.name}")
