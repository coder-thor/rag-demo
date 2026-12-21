"""生成阶段：把检索到的块拼进提示词，交给大模型回答。

每个父块前面标上出处：文件名，以及是整篇还是第几个父块。大模型回答时能说清楚依据来自哪里。
"""

from openai import OpenAI

from rag.config import Settings
from rag.indexing.chunking import Chunk
from rag.retrieval.search import Hit

PROMPT = """请根据下面的资料回答用户的问题，资料里没有的就说不知道。

资料：
{context}

问题：{question}"""


class Generator:
    def __init__(self, settings: Settings) -> None:
        self._client = OpenAI(api_key=settings.deepseek_api_key, base_url=settings.deepseek_base_url)
        self._model = settings.chat_model

    def answer(self, question: str, hits: list[Hit]) -> str:
        context = "\n\n".join(f"【{source_label(h.chunk)}】\n{h.chunk.text}" for h in hits)
        # format 把模板里的 {context} 和 {question} 换成实际内容，结果是一个纯字符串，这就是真正发给大模型的提示词
        prompt = PROMPT.format(context=context, question=question)
        print(f"\n===== 发给大模型的提示词 =====\n{prompt}\n===== 提示词结束 =====")
        response = self._client.chat.completions.create(
            model=self._model,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.choices[0].message.content or ""


def source_label(chunk: Chunk) -> str:
    # 交给大模型的都是父块：要么是整篇文档，要么是文档里的某个父块
    if chunk.id == chunk.doc_name:
        return f"{chunk.doc_name} · 整篇"
    return f"{chunk.doc_name} · 父块 {chunk.id}"
