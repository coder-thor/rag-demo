"""pgvector adapter：每一块是 rag_chunks 表里的一行，向量放在 vector(1024) 列里。

写法和上一版一样：SQLAlchemy 异步引擎 + asyncpg 驱动，ORM 模型上声明 VECTOR 列和 HNSW 索引，
检索用 cosine_distance（SQL 里的 <=>）排序取前 k 行。
区别只是单位从「篇」换成了「块」，另外多一张 rag_parents 表存父块原文，它没有向量列。
vector 扩展由运维在部署时建好，应用账号没有权限建扩展。
"""

from datetime import datetime

import numpy as np
from pgvector.sqlalchemy import VECTOR
from sqlalchemy import DateTime, Index, delete, func, inspect, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from rag.indexing.chunking import Chunk
from rag.indexing.index import Index as RagIndex
from rag.vectorstore.base import Hit, IndexInfo

EMBEDDING_DIM = 1024  # BAAI/bge-m3 的输出长度。换模型时这里和表都要跟着改


class Base(DeclarativeBase):
    pass


class ChunkRow(Base):
    __tablename__ = "rag_chunks"

    id: Mapped[str] = mapped_column(primary_key=True)  # 「文档名#块号」
    doc_name: Mapped[str] = mapped_column(index=True)
    chunk_index: Mapped[int]
    text: Mapped[str]  # 原文
    embed_text: Mapped[str]  # 算向量用的文本，留着方便排查
    headers: Mapped[list[str]] = mapped_column(JSONB)
    start: Mapped[int]
    parent_id: Mapped[str]
    model: Mapped[str]
    embedding: Mapped[list[float]] = mapped_column(VECTOR(EMBEDDING_DIM))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ParentRow(Base):
    __tablename__ = "rag_parents"

    id: Mapped[str] = mapped_column(primary_key=True)
    text: Mapped[str]


# HNSW 近似索引。运算符类要和查询用的距离一致：查询用 cosine_distance，这里就是 vector_cosine_ops
hnsw_index = Index(
    "rag_chunks_embedding_hnsw",
    ChunkRow.embedding,
    postgresql_using="hnsw",
    postgresql_with={"m": 16, "ef_construction": 64},
    postgresql_ops={"embedding": "vector_cosine_ops"},
)


class PgVectorStore:
    def __init__(self, database_url: str) -> None:
        self._engine = create_async_engine(database_url, pool_pre_ping=True)
        self._sessions = async_sessionmaker(self._engine, expire_on_commit=False)

    @property
    def name(self) -> str:
        url = self._engine.url
        return f"pgvector {url.host}:{url.port}/{url.database}"

    async def setup(self) -> None:
        async with self._engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)  # 建表和 HNSW 索引，已存在就跳过

    async def save(self, index: RagIndex) -> None:
        dim = index.vectors.shape[1]
        if dim != EMBEDDING_DIM:
            raise ValueError(f"向量长度是 {dim}，表里的列是 vector({EMBEDDING_DIM})，先改 EMBEDDING_DIM 和表结构")
        # 删旧行和插新行在同一个事务里：提交之前，正在检索的人看到的还是旧索引
        async with self._sessions.begin() as db:
            await db.execute(delete(ChunkRow))
            await db.execute(delete(ParentRow))
            db.add_all(
                ChunkRow(
                    id=c.id,
                    doc_name=c.doc_name,
                    chunk_index=c.index,
                    text=c.text,
                    embed_text=c.embed_text,
                    headers=list(c.headers),
                    start=c.start,
                    parent_id=c.parent_id,
                    model=index.model,
                    embedding=v,
                )
                for c, v in zip(index.chunks, index.vectors, strict=True)
            )
            db.add_all(ParentRow(id=pid, text=text) for pid, text in index.parents.items())

    async def info(self) -> IndexInfo | None:
        async with self._engine.connect() as conn:
            exists = await conn.run_sync(lambda c: inspect(c).has_table(ChunkRow.__tablename__))
        if not exists:
            return None
        async with self._sessions() as db:
            rows = (
                await db.execute(select(ChunkRow.model, func.count()).group_by(ChunkRow.model))
            ).all()
        if not rows:
            return None
        return IndexInfo(model="、".join(r.model for r in rows), count=sum(r.count for r in rows))

    async def search(self, vector: np.ndarray, k: int) -> list[Hit]:
        distance = ChunkRow.embedding.cosine_distance(vector).label("distance")
        async with self._sessions() as db:
            rows = (
                await db.execute(select(ChunkRow, distance).order_by(distance).limit(k))
            ).all()
        # 余弦距离 = 1 - 余弦相似度。换回相似度，和本地 adapter 的分数可以直接比
        return [Hit(_to_chunk(r.ChunkRow), 1 - r.distance) for r in rows]

    async def parent(self, parent_id: str) -> str | None:
        async with self._sessions() as db:
            row = await db.get(ParentRow, parent_id)
        return None if row is None else row.text

    async def close(self) -> None:
        await self._engine.dispose()


def _to_chunk(row: ChunkRow) -> Chunk:
    return Chunk(
        id=row.id,
        doc_name=row.doc_name,
        index=row.chunk_index,
        text=row.text,
        embed_text=row.embed_text,
        headers=list(row.headers),
        start=row.start,
        parent_id=row.parent_id,
    )
