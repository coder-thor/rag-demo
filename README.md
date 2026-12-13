# rag-demo：最小 RAG

用 10 篇网关文档做知识库，走一遍 RAG 的三个阶段：索引 → 检索 → 生成。

## 两个用法

入口只有 `main.py` 一个。带 `--index` 就建索引，不带就进入问答。

| 命令 | 阶段 | 做什么 | 什么时候跑 |
|---|---|---|---|
| `uv run main.py --index` | 索引 | 读 `knowledge/` 下的文档，转成向量，存到 `storage/` | 第一次用、文档有改动、换了 embedding 模型时 |
| `uv run main.py` | 检索 + 生成 | 加载 `storage/` 里的索引，在终端里提问，检索、重排、回答 | 每次想提问时 |

两个阶段分开的好处是：文档只需要转一次向量，之后每次提问只转问题本身。真实项目也是这么分的，只不过向量会存进向量数据库，而不是本地文件。向量数据库后面单独讲。

## 目录结构

```
rag-demo/
├── knowledge/                  # 知识库：10 篇网关文档
│   ├── 01-灰度发布.md
│   ├── ...
│   ├── 10-限流不生效始终200.md
│   └── 来源.md                 # 出处说明，不进知识库
├── main.py                     # 入口：--index 建索引，否则进入问答
├── log.txt                     # 运行时追加的日志，不进 git
├── rag/
│   ├── config.py               # 配置：key、接口地址、模型名、目录
│   ├── logger.py               # 往 log.txt 追加一行一行的日志
│   ├── embedder.py             # 文字转向量，索引和检索两个阶段共用
│   ├── indexing/               # 第一阶段：索引
│   │   ├── loader.py           #   读 knowledge/ 下的文档
│   │   └── index.py            #   转向量，存盘、读盘
│   ├── retrieval/              # 第二阶段：检索
│   │   ├── search.py           #   问题转向量，算余弦相似度，取 Top-K
│   │   └── reranker.py         #   用 cross-encoder 对候选重新打分
│   └── generation/             # 第三阶段：生成
│       └── generator.py        #   把检索到的原文拼进提示词，交给大模型回答
├── storage/                    # 索引结果，不进 git
│   ├── vectors.npy             #   10 × 1024 的向量矩阵
│   └── documents.json          #   原文，以及建索引用的模型名。这是索引数据，不是日志
├── pyproject.toml              # 项目依赖
├── .env.example                # 需要的 key，复制成 .env 再填
└── .python-version             # Python 版本：3.12
```

## 数据怎么流动

```
uv run main.py --index
  knowledge/*.md ──loader──► 10 篇文档 ──embedder──► 向量矩阵 ──► storage/

uv run main.py（每个问题走一遍）
  storage/ ──► 加载索引
  问题 ──embedder──► 问题向量 ──search──► 余弦最高的 5 篇 ──reranker──► 重排后的 3 篇
  3 篇原文 + 问题 ──generator──► DeepSeek 的回答
```

`documents.json` 里记录了建索引时用的 embedding 模型。`uv run main.py` 启动时如果发现和当前配置的模型不一样，会直接报错，要求重新建索引。因为文档和问题必须用同一个模型转向量，不同模型的向量没法放在一起比。

## 用到的库

| 库 | 干什么用 | 用在哪 |
|---|---|---|
| `openai` | OpenAI 官方的 Python SDK。硅基流动和 DeepSeek 的接口都兼容 OpenAI 的格式，换个 `base_url` 就能调 | `embedder.py` 调 embedding，`generator.py` 调大模型 |
| `httpx` | 发 HTTP 请求的库。重排接口不在 OpenAI 的规范里，SDK 里没有对应的方法，所以直接发 POST | `reranker.py` |
| `numpy` | 做数学计算的库。向量就是一个数组，10 篇文档的向量就是一个矩阵；用矩阵乘法一次算出问题和所有文档的余弦相似度，也用它把矩阵存成 `.npy` 文件 | `index.py`、`search.py` |
| `pydantic-settings` | 从环境变量和 `.env` 文件读配置，缺了 key 启动时直接报错。它会顺带装上 `pydantic`（定义字段规则）和 `python-dotenv`（读 `.env` 文件） | `config.py` |
| `argparse` | Python 自带。解析命令行参数，这里用来识别有没有带 `--index` | `main.py` |
| `dataclasses` | Python 自带。用类声明一个数据结构，自动生成构造函数。这里用来定义 `Document`、`Hit`、`Index` | `loader.py`、`search.py`、`index.py` |
| `json` | Python 自带。把 Python 对象转成 JSON 文本，以及反过来读回来 | `index.py` 读写 `documents.json` |
| `pathlib` | Python 自带。用对象来表示文件路径，再进行拼接和读写 | `loader.py`、`index.py`、`config.py` |
| `functools.lru_cache` | Python 自带。把函数的返回值缓存起来，同样的调用只执行一次 | `config.py`，配置只读一次 |
| `asyncio` | Python 自带。`async`/`await`，和前端的 `async function`、`await fetch` 是同一类写法 | `main.py`、`embedder.py`、`search.py` |

前 4 个要写进 `pyproject.toml`，用 `uv sync` 安装。后 6 个跟着 Python 就有，不用安装。

项目管理用 [uv](https://docs.astral.sh/uv/)：它负责装 Python、装依赖、运行程序。

## 用到的模型

| 用途 | 模型 | 平台 |
|---|---|---|
| embedding（文字转向量） | `BAAI/bge-m3`，1024 维 | [硅基流动](https://siliconflow.cn)，免费 |
| 重排 | `BAAI/bge-reranker-v2-m3` | 硅基流动，免费 |
| 生成回答 | `deepseek-flash` | [DeepSeek](https://platform.deepseek.com) |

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
