"""向量存储的工厂：按配置挑一个 adapter。新增一种存储，就是新写一个 adapter，再在这里加一个分支。"""

from rag.config import Settings
from rag.vectorstore.base import Hit, IndexInfo, VectorStore
from rag.vectorstore.local import LocalVectorStore
from rag.vectorstore.postgres import PgVectorStore

__all__ = ["Hit", "IndexInfo", "VectorStore", "create_vector_store"]

# 那么外部是不是就可以肆无忌惮无调用vectorstore上的6个方法，并且他并不在意你这个底层到底是什么东西
def create_vector_store(settings: Settings) -> VectorStore:
    match settings.vector_store: #  判断 settings的 vector_store字段 如果是local 
        case "local":
            return LocalVectorStore(settings.index_dir)
        case "pgvector":
            if not settings.database_url:
                raise ValueError("VECTOR_STORE=pgvector 时必须在 .env 里配置 DATABASE_URL")
            return PgVectorStore(settings.database_url) # 这个pgvectorstore是不是一定也实现了对应的6个方法
