"""配置。密钥从环境变量或 .env 来，模型名和地址集中放在这里。"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Pydantic settings 是用来读取 config文件 .env 

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    siliconflow_api_key: str = Field(min_length=1)
    deepseek_api_key: str = Field(min_length=1)

    siliconflow_base_url: str = "https://api.siliconflow.cn/v1"
    deepseek_base_url: str = "https://api.deepseek.com"

    embedding_model: str = "BAAI/bge-m3"
    rerank_model: str = "BAAI/bge-reranker-v2-m3"
    chat_model: str = "deepseek-flash"
    # pdf 每页和文字截图用 parse_model；架构图的描述用 vision_model。都走硅基流动。
    parse_model: str = "PaddlePaddle/PaddleOCR-VL-1.5"
    vision_model: str = "Qwen/Qwen3-VL-8B-Instruct"

    # 是我们所有的知识库的文件
    knowledge_dir: Path = Path("knowledge")
    # 索引目录 也就是embedding 模型算出来的所有文章的向量结果都要存到 storage 里
    # 直接存到本地 用一个文件 向量数据库
    index_dir: Path = Path("storage")

    # 向量存到哪：local 是上面的 storage/，pgvector 是 DATABASE_URL 指向的数据库
    vector_store: Literal["local", "pgvector"] = "pgvector"
    # postgresql+asyncpg://rag_app:<password>@127.0.0.1:5432/rag_demo
    database_url: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
