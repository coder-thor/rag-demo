"""调硅基流动的视觉模型。pdf、docx、图片三个 parser 共用。"""

import base64
import io
import re

from openai import AsyncOpenAI
from PIL import Image

PAGE_PROMPT = "把这一页转成 Markdown。保留标题层级和表格。页眉、页脚、页码不要。不要解释。"
OCR_PROMPT = "请逐字识别图片中的文字，按阅读顺序输出。不要解释。"
DIAGRAM_PROMPT = (
    "这张图片来自企业的产品文档。请用中文描述，供检索使用："
    "先用一句话说明这是什么图，再按从左到右、从上到下列出图中的组件、文字，以及箭头表示的关系。"
    "不要编造图里没有的信息。"
)

MIN_IMAGE_PX = 80
# 独立图片先走 OCR。认出来的字少过这个数，就当成示意图，改用视觉模型描述。
SHORT_TEXT = 30
_LOC_RE = re.compile(r"<\|LOC_\d+\|>")


async def describe(client: AsyncOpenAI, model: str, prompt: str, png: bytes) -> str:
    encoded = base64.standard_b64encode(png).decode()
    try:
        response = await client.chat.completions.create(
            model=model,
            temperature=0,
            max_tokens=4096,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{encoded}"}},
                    ],
                }
            ],
        )
    except Exception as error:
        raise RuntimeError(f"调用 {model} 失败：{error}") from error
    text = _LOC_RE.sub("", response.choices[0].message.content or "").strip()
    if not text:
        raise RuntimeError(f"{model} 没有返回文字")
    return text


def png_bytes(image: Image.Image) -> bytes:
    buf = io.BytesIO()
    image.convert("RGB").save(buf, format="PNG")
    return buf.getvalue()


def png_or_skip(data: bytes) -> bytes | None:
    """小于 80 像素的图标直接丢掉，返回 None。"""
    try:
        image = Image.open(io.BytesIO(data))
    except Exception:
        return None
    if image.width < MIN_IMAGE_PX or image.height < MIN_IMAGE_PX:
        return None
    return png_bytes(image)


def compact_len(text: str) -> int:
    return len(re.sub(r"\s+", "", text))
