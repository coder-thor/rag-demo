"""和原神小助手一样：启动时记一行，之后每件事追加一行到 log.txt。"""

from datetime import datetime
from pathlib import Path

LOG_FILE = Path(__file__).resolve().parent.parent / "log.txt"


def log_line(text: str) -> None:
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(text.replace("\n", " ") + "\n")


def log_block(text: str) -> None:
    """一次写入多行，保留换行。切块这种要看过程的日志用它，一行一块不好读。"""
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(text.rstrip("\n") + "\n")


def preview(text: str, n: int = 40) -> str:
    """日志里只放开头 n 个字符，换行换成空格。"""
    flat = text.replace("\n", " ")
    return flat[:n] + ("……" if len(flat) > n else "")


log_line(f"########## 程序启动 · {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ##########")
