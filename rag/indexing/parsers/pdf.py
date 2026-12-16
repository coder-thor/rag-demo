"""文字型 pdf：每一页渲染成图片交给文档解析模型，页面里嵌的图再交给视觉模型描述。"""

import io
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
from openai import AsyncOpenAI
from PIL import Image

from rag.config import Settings
from rag.indexing.parsers.base import Block
from rag.indexing.parsers.vision import DIAGRAM_PROMPT, MIN_IMAGE_PX, PAGE_PROMPT, describe, png_bytes
from rag.logger import log_line


class PdfParser:
    cached = True

    def __init__(self, settings: Settings, client: AsyncOpenAI) -> None:
        self._settings = settings
        self._client = client

    async def parse(self, path: Path) -> list[Block]:
        blocks: list[Block] = []
        pdf = pdfium.PdfDocument(path) # 2页 enumerate entries object.entries, entries
        try:
            for index, page in enumerate(pdf, start=1):
                try:
                    print(f"  第 {index} 页", flush=True)
                    blocks.extend(await self._parse_page(page, index))
                finally:
                    page.close()
        finally:
            pdf.close()
        return blocks

    async def _parse_page(self, page, index: int) -> list[Block]:
        bitmap = page.render(scale=2) # 将整个pdf文件的这一页转成图片
        try:
            # 我们当前这一整页 pdf 的 png 图片
            png = png_bytes(bitmap.to_pil())
        finally:
            bitmap.close()
        # 当前整页pdf 里的所有图片
        images = self._page_images(page)
        log_line(f"pdf --- 第 {index} 页 渲染 {len(png)} 字节，嵌图 {len(images)} 张")
        log_line(f"pdf --- 第 {index} 页 调用 {self._settings.parse_model}")
        # 用ocr 来分析整页 pdf  通过这个可以提取出 pdf 上的所有文字
        page_md = await describe(self._client, self._settings.parse_model, PAGE_PROMPT, png)
        blocks = [Block("text", f"## 第 {index} 页\n\n{page_md}")]
        for image in images:
            log_line(f"pdf --- 第 {index} 页 调用 {self._settings.vision_model} 描述嵌图 {len(image)} 字节")
            description = await describe(self._client, self._settings.vision_model, DIAGRAM_PROMPT, image)
            blocks.append(Block("picture", f"图：{description}"))
        return blocks

    def _page_images(self, page) -> list[bytes]:
        # 提取当前页面 pdf 的所有图片文件
        images: list[bytes] = []
        for obj in page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_IMAGE]):
            try:
                width, height = obj.get_px_size()
                if width < MIN_IMAGE_PX or height < MIN_IMAGE_PX:
                    continue
                buf = io.BytesIO()
                obj.extract(buf, fb_format="png")
                buf.seek(0)
                with Image.open(buf) as image:
                    images.append(png_bytes(image))
                    # pngorskip
            finally:
                obj.close()
        return images
