"""和原神小助手一样：启动时记一行，之后每件事追加一行到 log.txt。"""

from datetime import datetime
from pathlib import Path

LOG_FILE = Path(__file__).resolve().parent.parent / "log.txt"


def log_line(text: str) -> None:
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(text.replace("\n", " ") + "\n")


log_line(f"########## 程序启动 · {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ##########")
