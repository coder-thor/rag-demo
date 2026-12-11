"""读知识库。一个 .md 文件就是一篇文档，这一课不切块。"""

from dataclasses import dataclass
from pathlib import Path

SKIP = {"来源.md"}


@dataclass(frozen=True)
class Document:
    name: str
    text: str


def load_documents(directory: Path) -> list[Document]:
    paths = sorted(p for p in directory.glob("*.md") if p.name not in SKIP)
    return [Document(name=p.stem, text=p.read_text(encoding="utf-8")) for p in paths]


# load_documents一定会返回一个长度为 11 的数组， 这个数组我们会怎么办？ 肯定要投喂给 embedding 模型的