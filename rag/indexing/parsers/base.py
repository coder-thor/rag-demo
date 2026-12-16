"""解析器的接口。pdf、docx、图片、markdown 各写一个，形状都和 Parser 一样。

parse.py 只认这个接口，不关心文件是什么格式。换格式只改 parsers/__init__.py 里的工厂。
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol


@dataclass(frozen=True)
class Block:
    kind: Literal["text", "table", "picture"]
    text: str


class Parser(Protocol):
    @property
    def cached(self) -> bool:
        """要不要把结果写进 knowledge/.parsed/。调了模型的才缓存，markdown 不用。"""
        ...

    async def parse(self, path: Path) -> list[Block]:
        """把一个文件拆成带类型的块。"""
        ...
