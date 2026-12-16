"""pgvector adapter：每篇文档是 rag_documents 表里的一行，向量放在 vector(1024) 列里。

写法跟 pgvector-python 官方 README 的 SQLAlchemy 部分和 Azure-Samples/rag-postgres-openai-python 一致：
SQLAlchemy 异步引擎 + asyncpg 驱动，ORM 模型上声明 VECTOR 列和 HNSW 索引，
检索用 cosine_distance（SQL 里的 <=>）排序取前 k 行。
vector 扩展由运维在部署时建好，应用账号没有权限建扩展。
"""

from datetime import datetime

import numpy as np
from pgvector.sqlalchemy import VECTOR
from sqlalchemy import DateTime, Index, delete, func, inspect, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from rag.indexing.index import Index as RagIndex
from rag.indexing.loader import Document
from rag.vectorstore.base import Hit, IndexInfo

EMBEDDING_DIM = 1024  # BAAI/bge-m3 的输出长度。换模型时这里和表都要跟着改


class Base(DeclarativeBase):
    pass


class DocumentRow(Base):
    __tablename__ = "rag_documents"

    name: Mapped[str] = mapped_column(primary_key=True)
    text: Mapped[str]
    model: Mapped[str]
    embedding: Mapped[list[float]] = mapped_column(VECTOR(EMBEDDING_DIM))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# HNSW 近似索引。运算符类要和查询用的距离一致：查询用 cosine_distance，这里就是 vector_cosine_ops
# m、ef_construction 取 pgvector 的默认值；10 篇文档用不上索引，数据多了才有区别
hnsw_index = Index(
    "rag_documents_embedding_hnsw",
    DocumentRow.embedding,
    postgresql_using="hnsw",
    postgresql_with={"m": 16, "ef_construction": 64},
    postgresql_ops={"embedding": "vector_cosine_ops"},
)


class PgVectorStore:
    def __init__(self, database_url: str) -> None:
        # 不需要 pgvector.asyncpg.register_vector：pgvector>=0.4 的 VECTOR 类型自己转成文本收发，
        # 再注册二进制编解码反而会让插入报错。只有 ARRAY(VECTOR) 这种数组列才需要注册
        self._engine = create_async_engine(database_url, pool_pre_ping=True)
        self._sessions = async_sessionmaker(self._engine, expire_on_commit=False)

    @property
    def name(self) -> str:
        url = self._engine.url
        return f"pgvector {url.host}:{url.port}/{url.database}"
    # 建立和数据库的连接 初始化表结构和对应的迁移脚本
    async def setup(self) -> None:
        # 和数据库建立连接 并保证表结构以及索引信息都成功建立
        async with self._engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)  # 建表和 HNSW 索引，已存在就跳过

    # 往存储介质里写东西 insert add 
    async def save(self, index: RagIndex) -> None:
        dim = index.vectors.shape[1]
        if dim != EMBEDDING_DIM:
            raise ValueError(f"向量长度是 {dim}，表里的列是 vector({EMBEDDING_DIM})，先改 EMBEDDING_DIM 和表结构")
        # 删旧行和插新行在同一个事务里：提交之前，正在检索的人看到的还是旧索引
        async with self._sessions.begin() as db:
            # 先把旧的数据库内容删掉
            await db.execute(delete(DocumentRow))
            db.add_all(
                DocumentRow(name=d.name, text=d.text, model=index.model, embedding=v)
                for d, v in zip(index.documents, index.vectors, strict=True)
            )

    # 从存储介质里读取所有的索引信息
    async def info(self) -> IndexInfo | None:
        async with self._engine.connect() as conn:
            exists = await conn.run_sync(lambda c: inspect(c).has_table(DocumentRow.__tablename__))
        if not exists:
            return None
        async with self._sessions() as db:
            rows = (
                # 个数 
                await db.execute(select(DocumentRow.model, func.count()).group_by(DocumentRow.model))
            ).all()
        if not rows:
            return None
        # 正常只有一个模型；混进了别的模型，拼在一起让 main.py 的模型检查报错
        return IndexInfo(model="、".join(r.model for r in rows), count=sum(r.count for r in rows))

    # 是不是通过余弦相似度去找对应的 topk文章
    async def search(self, vector: np.ndarray, k: int) -> list[Hit]:
        # topk
        distance = DocumentRow.embedding.cosine_distance(vector).label("distance")  # embedding <=> :vector
        async with self._sessions() as db:
            rows = (
                await db.execute(
                    select(DocumentRow.name, DocumentRow.text, distance).order_by(distance).limit(k) # 拿前k条
                )
            ).all()
        # 余弦距离 = 1 - 余弦相似度。换回相似度，和本地 adapter 的分数可以直接比
        return [Hit(Document(name=r.name, text=r.text), 1 - r.distance) for r in rows]

    async def close(self) -> None:
        await self._engine.dispose()
