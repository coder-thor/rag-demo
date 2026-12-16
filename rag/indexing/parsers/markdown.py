"""markdown 没有结构要还原，读进来就是一块文字。"""

from pathlib import Path

from rag.indexing.parsers.base import Block
from rag.logger import log_line


class MarkdownParser:
    cached = False

    async def parse(self, path: Path) -> list[Block]:
        text = path.read_text(encoding="utf-8")
        log_line(f"md --- {path.name} {len(text)} 字")
        return [Block("text", text)]
