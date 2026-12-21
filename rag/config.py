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

    # 切块：用哪种切法、每块最多多少字符、相邻两块重叠多少字符
    chunker: Literal["fixed", "recursive", "markdown"] = "markdown"
    # 默认 200 / 40：知识库里的文档都不长，块再大就切不出几块，看不出切块的效果。
    # 重叠取块长的 20%：LangChain 切块指南里给的起点是 10% 到 20%
    chunk_size: int = 200
    chunk_overlap: int = 40
    # 检索文本：none 用原文；metadata 把文件名和标题拼在原文前面再去检索
    enrich: Literal["none", "metadata"] = "metadata"
    # small2big：上面的切法切的是子块，子块进向量库，命中以后换成父块交给大模型。
    # 父块多长。不配就是整篇文档，和 LangChain ParentDocumentRetriever 不传 parent_splitter 一样。
    # 配了就按这个长度用递归切切父块：MongoDB 官方示例是父块 2000 / 重叠 20，子块 200 / 重叠 20。
    # 注意：按标题切时，父块会从一节中间切开，后面那个父块切出来的子块就拿不到这一节的标题
    parent_chunk_size: int | None = None
    parent_chunk_overlap: int = 20

    # 向量存到哪：local 是上面的 storage/，pgvector 是 DATABASE_URL 指向的数据库
    vector_store: Literal["local", "pgvector"] = "pgvector"
    # postgresql+asyncpg://rag_app:<password>@127.0.0.1:5432/rag_demo
    database_url: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
