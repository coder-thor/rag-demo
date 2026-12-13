"""生成阶段：把检索到的原文拼进提示词，交给大模型回答。"""

from openai import OpenAI

from rag.config import Settings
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
        context = "\n\n".join(f"【{h.document.name}】\n{h.document.text}" for h in hits)
        response = self._client.chat.completions.create(
            model=self._model,
            messages=[{"role": "user", "content": PROMPT.format(context=context, question=question)}],
        )
        return response.choices[0].message.content or ""
