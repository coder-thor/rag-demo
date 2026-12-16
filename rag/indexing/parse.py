"""解析的入口：挑 parser、拼成一篇 markdown、把调过模型的结果缓存起来。

每种格式的做法在 rag/indexing/parsers/ 里，这里不判断后缀。
一篇文件仍然是一篇文档，切块是后面的事。
"""

import hashlib
import json
from pathlib import Path

from openai import AsyncOpenAI

from rag.config import Settings
from rag.indexing.parsers import Block, create_parser
from rag.logger import log_line


def render(blocks: list[Block]) -> str:
    """拼回一篇 Markdown。下一节切块时按 kind 拆开，不再从这里切。"""
    return "\n\n".join(block.text for block in blocks if block.text.strip())


async def parse_file(path: Path, settings: Settings, client: AsyncOpenAI) -> str:
    parser = create_parser(path, settings, client)
    if not parser.cached:
        return render(await parser.parse(path))

    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    cache = _read_cache(path, settings, digest)
    if cache is not None:
        print(f"解析 {path.name}：用缓存", flush=True)
        log_line(f"解析 --- 缓存命中 {path.name}")
        return cache

    print(f"解析 {path.name}", flush=True)
    log_line(f"解析 --- 开始 {path.name}")
    try:
        blocks = await parser.parse(path)
    except Exception as error:
        raise RuntimeError(f"解析 {path.name} 失败：{error}") from error
    text = render(blocks)
    _write_cache(path, settings, digest, text)
    log_line(f"解析 --- 完成 {path.name}，{len(blocks)} 块")
    return text


def _cache_paths(path: Path) -> tuple[Path, Path]:
    directory = path.parent / ".parsed"
    return directory / f"{path.name}.md", directory / f"{path.name}.json"


def _read_cache(path: Path, settings: Settings, digest: str) -> str | None:
    markdown, meta_path = _cache_paths(path)
    if not markdown.exists() or not meta_path.exists():
        return None
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if (
        meta.get("sha256") == digest
        and meta.get("parse_model") == settings.parse_model
        and meta.get("vision_model") == settings.vision_model
    ):
        return markdown.read_text(encoding="utf-8")
    return None


def _write_cache(path: Path, settings: Settings, digest: str, text: str) -> None:
    markdown, meta_path = _cache_paths(path)
    markdown.parent.mkdir(parents=True, exist_ok=True)
    markdown.write_text(text, encoding="utf-8")
    meta_path.write_text(
        json.dumps(
            {"sha256": digest, "parse_model": settings.parse_model, "vision_model": settings.vision_model},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
