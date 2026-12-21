"""把文字变成向量。索引阶段转文档、检索阶段转问题都用它，必须是同一个模型。"""

import numpy as np
from openai import AsyncOpenAI

from rag.config import Settings
from rag.logger import log_line

PREVIEW = 4
# 硅基流动的 embeddings 接口规定：一次请求最多传 32 段文字。切块以后有 86 块，要分成几批请求
BATCH = 32


class Embedder:
    def __init__(self, settings: Settings) -> None:
        # 这个也是老朋友了吧 这个 client 呢后续会帮我们连接到硅基流动的服务器
        self._client = AsyncOpenAI(
            api_key=settings.siliconflow_api_key, base_url=settings.siliconflow_base_url
        )
        self._model = settings.embedding_model

    @property
    def model(self) -> str:
        return self._model

    async def close(self) -> None:
        await self._client.close()

    async def embed(self, texts: list[str]) -> np.ndarray:
        """返回形状为 (len(texts), 维度) 的矩阵，第 i 行对应第 i 段文字。"""
        matrices = []
        for i in range(0, len(texts), BATCH):
            batch = texts[i : i + BATCH]
            response = await self._client.embeddings.create(
                model=self._model, input=batch, encoding_format="float"
            )  # 就是在把我们的真正的文档内容和硅基流动进行交互 拿到对应的结果 向量
            # lambda： 匿名函数 sort(data, (item) => item.index)
            rows = sorted(response.data, key=lambda item: item.index)  # 向量 矩阵化
            matrix = np.array([row.embedding for row in rows], dtype=np.float32)
            _log_embedding(self._model, response.data, rows, matrix)
            matrices.append(matrix)
        return np.vstack(matrices)


def _head(values: list[float]) -> str:
    head = ", ".join(f"{value:.4f}" for value in list(values)[:PREVIEW])
    return f"[{head}, ...]"


def _log_embedding(model: str, returned: list, rows: list, matrix: np.ndarray) -> None:
    """每条向量有 1024 个数，日志里只留前 4 个。"""
    log_line(f"embedding --- 模型 {model} 输入 {len(returned)} 段")
    log_line(f"response.data --- index 顺序 {[item.index for item in returned]}")
    for item in returned:
        log_line(
            f"response.data --- index={item.index} 长度={len(item.embedding)} 前{PREVIEW}个数={_head(item.embedding)}"
        )
    log_line(f"sorted --- index 顺序 {[item.index for item in rows]}")
    log_line(
        f"np.array --- type={type(matrix).__name__} dtype={matrix.dtype} shape={matrix.shape} "
        f"第0行前{PREVIEW}个数={_head(matrix[0])}"
    )
