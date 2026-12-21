# rag-demo：最小 RAG

用 10 篇网关文档，外加一份 PDF、一份 Word、一张截图做知识库，走一遍 RAG 的三个阶段：索引 → 检索 → 生成。

## 切块新增的第三方库

| 库 | 作用 |
|---|---|
| `langchain-text-splitters` | LangChain 的切分器：`CharacterTextSplitter`（固定长度切）、`RecursiveCharacterTextSplitter`（递归切）、`MarkdownHeaderTextSplitter`（按标题切） |
| `langchain-core` | 随 `langchain-text-splitters` 一起装上。用到它的 `Document`（`page_content` + `metadata`），切分器之间传的都是它 |

## 两个用法

入口只有 `main.py` 一个。带 `--index` 就建索引，不带就进入问答。

| 命令 | 阶段 | 做什么 | 什么时候跑 |
|---|---|---|---|
| `uv run main.py --index` | 索引 | 读 `knowledge/`。md 原样使用，pdf、docx、图片先解析成 markdown 并缓存，再转成向量，存进向量存储 | 第一次用、文档有改动、换了 embedding 模型、换了解析模型、换了向量存储时 |
| `uv run main.py` | 检索 + 生成 | 从向量存储里检索，在终端里提问，检索、重排、回答 | 每次想提问时 |

两个阶段分开的好处是：文档只需要转一次向量，之后每次提问只转问题本身。

## 向量存到哪：两个 adapter

向量存储有两种，在 `.env` 里用 `VECTOR_STORE` 切换，代码不用改：

| `VECTOR_STORE` | adapter | 存在哪 | 相似度谁来算 |
|---|---|---|---|
| `local`（默认） | `rag/vectorstore/local.py` | `storage/vectors.npy` + `storage/documents.json` | Python 里用 numpy 一次算完所有文档 |
| `pgvector` | `rag/vectorstore/postgres.py` | PostgreSQL 的 `rag_documents` 表，向量列是 `vector(1024)` | 数据库里用 `<=>`（余弦距离）排序，只返回前 k 行 |

两个 adapter 的形状一样，都实现了 `rag/vectorstore/base.py` 里的 `VectorStore`：`save`、`info`、`search`、`close`。`rag/vectorstore/__init__.py` 里的 `create_vector_store` 是工厂，按配置挑一个。`main.py` 和 `search.py` 只认 `VectorStore`，不关心向量存在哪。以后要接 Milvus、Qdrant，就是再写一个 adapter，在工厂里加一个分支。

切到 pgvector：

1. 用 `prompt-pgvector.md` 部署 PostgreSQL + pgvector，部署目录是 `postgres/`，运维命令见部署后生成的 `postgres/README.md`
2. 在部署目录里给 rag-demo 建库和账号：`postgres/scripts/add-project.sh rag_demo rag_app`
3. 在 `.env` 里加两行，密码在 `postgres/.env` 里，变量名以脚本的提示为准：
   ```
   VECTOR_STORE=pgvector
   DATABASE_URL=postgresql+asyncpg://rag_app:<password>@127.0.0.1:5432/rag_demo
   ```
4. `uv run main.py --index`：第一次会自动建表和 HNSW 索引，再把 10 篇文档写进去

切回本地：把 `VECTOR_STORE` 改回 `local`（或删掉这一行）。两边的索引各存各的，切换前在那一边建过索引就不用重建。

pgvector adapter 的写法跟 [pgvector-python](https://github.com/pgvector/pgvector-python) 官方 README 的 SQLAlchemy 部分、[Azure-Samples/rag-postgres-openai-python](https://github.com/Azure-Samples/rag-postgres-openai-python) 一致：SQLAlchemy 异步引擎 + asyncpg 驱动，ORM 模型上声明 `VECTOR` 列和 HNSW 索引，检索用 `cosine_distance` 排序。

## 目录结构

```
rag-demo/
├── knowledge/                  # 知识库：10 篇网关文档，加三份需要解析的样本
│   ├── 01-灰度发布.md
│   ├── ...
│   ├── 10-限流不生效始终200.md
│   ├── manual.pdf              #   两栏、表格、架构图。虚构的产品手册
│   ├── handbook.docx           #   同一套内容的 Word，含合并单元格
│   ├── screenshot.png          #   终端截图
│   ├── .parsed/                #   解析缓存，不进 git
│   └── 来源.md                 # 出处说明，不进知识库
├── main.py                     # 入口：--index 建索引，否则进入问答
├── log.txt                     # 运行时追加的日志，不进 git
├── rag/
│   ├── config.py               # 配置：key、接口地址、模型名、目录
│   ├── logger.py               # 往 log.txt 追加一行一行的日志
│   ├── embedder.py             # 文字转向量，索引和检索两个阶段共用
│   ├── indexing/               # 第一阶段：索引
│   │   ├── loader.py           #   读 knowledge/，交给 parse.py
│   │   ├── parse.py            #   调工厂、拼 markdown、写缓存
│   │   ├── parsers/            #   每种格式一个 parser，工厂按后缀挑
│   │   │   ├── __init__.py     #     create_parser
│   │   │   ├── base.py         #     Parser 接口，以及 Block
│   │   │   ├── markdown.py
│   │   │   ├── pdf.py
│   │   │   ├── docx.py
│   │   │   ├── image.py
│   │   │   └── vision.py       #     三个 parser 共用的视觉模型调用
│   │   └── index.py            #   文档转向量
│   ├── vectorstore/            # 向量存在哪：接口 + 两个 adapter + 工厂
│   │   ├── __init__.py         #   create_vector_store：按 VECTOR_STORE 挑 adapter
│   │   ├── base.py             #   VectorStore 接口，以及 Hit、IndexInfo
│   │   ├── local.py            #   本地文件 adapter（numpy）
│   │   └── postgres.py         #   pgvector adapter（SQLAlchemy + asyncpg）
│   ├── retrieval/              # 第二阶段：检索
│   │   ├── search.py           #   问题转向量，交给向量存储取 Top-K
│   │   └── reranker.py         #   用 cross-encoder 对候选重新打分
│   └── generation/             # 第三阶段：生成
│       └── generator.py        #   把检索到的原文拼进提示词，交给大模型回答
├── storage/                    # 本地 adapter 的索引结果，不进 git
│   ├── vectors.npy             #   10 × 1024 的向量矩阵
│   └── documents.json          #   原文，以及建索引用的模型名。这是索引数据，不是日志
├── postgres/                   # 按 prompt-pgvector.md 生成的 PostgreSQL + pgvector 部署，见 postgres/README.md
├── prompt-pgvector.md          # 部署共享 pgvector 实例的通用 prompt，可复制到别的项目用
├── pyproject.toml              # 项目依赖
├── .env.example                # 需要的 key 和向量存储配置，复制成 .env 再填
└── .python-version             # Python 版本：3.12
```

## 数据怎么流动

```
uv run main.py --index
  knowledge/* ──loader──► md 原样；pdf / docx / 图片 ──parse──► markdown（缓存到 knowledge/.parsed/）
                      └──► 全部文档 ──embedder──► 向量矩阵 ──store.save──► storage/ 或 pgvector

uv run main.py（每个问题走一遍）
  store.info ──► 检查有没有索引、模型对不对
  问题 ──embedder──► 问题向量 ──store.search──► 余弦最高的 5 篇 ──reranker──► 重排后的 3 篇
  3 篇原文 + 问题 ──generator──► DeepSeek 的回答
```

两个 adapter 都记录了建索引时用的 embedding 模型：本地记在 `documents.json` 里，pgvector 记在每一行的 `model` 列里。`uv run main.py` 启动时如果发现和当前配置的模型不一样，会直接报错，要求重新建索引。因为文档和问题必须用同一个模型转向量，不同模型的向量没法放在一起比。

## 用到的库

| 库 | 干什么用 | 用在哪 |
|---|---|---|
| `openai` | OpenAI 官方的 Python SDK。硅基流动和 DeepSeek 的接口都兼容 OpenAI 的格式，换个 `base_url` 就能调 | `embedder.py` 调 embedding，`generator.py` 调大模型，`parse.py` 调视觉模型 |
| `httpx` | 发 HTTP 请求的库。重排接口不在 OpenAI 的规范里，SDK 里没有对应的方法，所以直接发 POST | `reranker.py` |
| `numpy` | 做数学计算的库。向量就是一个数组，10 篇文档的向量就是一个矩阵；用矩阵乘法一次算出问题和所有文档的余弦相似度，也用它把矩阵存成 `.npy` 文件 | `index.py`、`vectorstore/local.py` |
| `pydantic-settings` | 从环境变量和 `.env` 文件读配置，缺了 key 启动时直接报错。它会顺带装上 `pydantic`（定义字段规则）和 `python-dotenv`（读 `.env` 文件） | `config.py` |
| `sqlalchemy[asyncio]` | Python 最常用的数据库库。用类定义表（ORM），用 `select()` 拼查询，`[asyncio]` 是它的异步版本 | `vectorstore/postgres.py` |
| `asyncpg` | PostgreSQL 的异步驱动，SQLAlchemy 通过它真正连数据库。连接串里的 `postgresql+asyncpg://` 指的就是它 | `vectorstore/postgres.py` |
| `pgvector` | 让 SQLAlchemy 认识 `vector` 列类型，并提供 `cosine_distance` 这些距离函数 | `vectorstore/postgres.py` |
| `pypdfium2` | 读 PDF。把每一页渲染成图片，并抽出页面里嵌的图 | `parse.py` |
| `python-docx` | 读 docx 底层的 XML：标题、段落、表格、嵌图 | `parse.py` |
| `pillow` | 看图片有多大，太小的图标丢掉；统一转成 PNG 再发给视觉模型 | `parse.py` |
| `argparse` | Python 自带。解析命令行参数，这里用来识别有没有带 `--index` | `main.py` |
| `dataclasses` | Python 自带。用类声明一个数据结构，自动生成构造函数。这里用来定义 `Document`、`Hit`、`Index` | `loader.py`、`search.py`、`index.py` |
| `json` | Python 自带。把 Python 对象转成 JSON 文本，以及反过来读回来 | `index.py` 读写 `documents.json` |
| `pathlib` | Python 自带。用对象来表示文件路径，再进行拼接和读写 | `loader.py`、`index.py`、`config.py` |
| `functools.lru_cache` | Python 自带。把函数的返回值缓存起来，同样的调用只执行一次 | `config.py`，配置只读一次 |
| `asyncio` | Python 自带。`async`/`await`，和前端的 `async function`、`await fetch` 是同一类写法 | `main.py`、`embedder.py`、`search.py` |

前 10 个要写进 `pyproject.toml`，用 `uv sync` 安装。后 6 个跟着 Python 就有，不用安装。

项目管理用 [uv](https://docs.astral.sh/uv/)：它负责装 Python、装依赖、运行程序。

## 用到的模型

| 用途 | 模型 | 平台 |
|---|---|---|
| embedding（文字转向量） | `BAAI/bge-m3`，1024 维 | [硅基流动](https://siliconflow.cn)，免费 |
| 重排 | `BAAI/bge-reranker-v2-m3` | 硅基流动，免费 |
| 生成回答 | `deepseek-flash` | [DeepSeek](https://platform.deepseek.com) |
| 文档解析（PDF 每一页、文字截图） | `PaddlePaddle/PaddleOCR-VL-1.5` | 硅基流动，免费 |
| 图片描述（架构图） | `Qwen/Qwen3-VL-8B-Instruct` | 硅基流动，按 token 计费 |

embedding 和重排用同一个硅基流动的 key。模型名都在 `rag/config.py` 里，想换模型只改那一处，换了 embedding 模型记得重新跑 `uv run main.py --index`。

## 运行

在 `rag-demo/` 目录下：

```bash
cp .env.example .env    # 然后填上两个 key
uv sync                 # 装依赖
uv run main.py --index  # 建索引
uv run main.py          # 开始提问，Ctrl+C 退出
```

如果 `uv sync` 下载很慢，可以临时用清华镜像：

```bash
uv sync --default-index https://pypi.tuna.tsinghua.edu.cn/simple
```

可以试试这几个问题：

- 给调用方发的 API Key 怎么配置
- 灰度发布怎么只放 10% 的流量
- 配了限流，可是一直不返回 429
- etcd 很慢怎么办
- 网关怎么转发 WebSocket（知识库里没有，看它会不会说不知道）

## 知识库出处

10 篇文档逐字摘自 [Apache APISIX](https://github.com/apache/apisix) 和 [Higress](https://github.com/higress-group/higress) 的官方中文文档，两个项目都是 Apache License 2.0。每篇摘自哪个文件、哪一节，见 `knowledge/来源.md`。
