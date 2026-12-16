"""独立图片。先 OCR，几乎没有字再交给视觉模型描述。"""

from pathlib import Path

from openai import AsyncOpenAI

from rag.config import Settings
from rag.indexing.parsers.base import Block
from rag.indexing.parsers.vision import (
    DIAGRAM_PROMPT,
    OCR_PROMPT,
    SHORT_TEXT,
    compact_len,
    describe,
    png_or_skip,
)
from rag.logger import log_line


class ImageParser:
    cached = True

    def __init__(self, settings: Settings, client: AsyncOpenAI) -> None:
        self._settings = settings
        self._client = client

    async def parse(self, path: Path) -> list[Block]:
        log_line(f"image --- {path.name}")
        png = png_or_skip(path.read_bytes())
        if png is None:
            log_line("image --- 宽或高小于 80 像素，跳过")
            return []
        log_line(f"image --- 调用 {self._settings.parse_model}，png {len(png)} 字节")
        # ocr
        text = await describe(self._client, self._settings.parse_model, OCR_PROMPT, png)
        log_line(f"image --- 认出 {compact_len(text)} 个字")
        if compact_len(text) < SHORT_TEXT:
            log_line(f"image --- 不足 {SHORT_TEXT} 字，调用 {self._settings.vision_model}")
            text = await describe(self._client, self._settings.vision_model, DIAGRAM_PROMPT, png)
        return [Block("picture", text)]
