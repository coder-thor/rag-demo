# rag-demo：最小 RAG

用 10 篇网关文档做知识库，先做索引：把每篇文档转成向量，连同原文存到本地。

## 用法

入口只有 `main.py` 一个。

| 命令 | 做什么 | 什么时候跑 |
|---|---|---|
| `uv run main.py --index` | 读 `knowledge/` 下的文档，转成向量，存到 `storage/` | 第一次用、文档有改动、换了 embedding 模型时 |

## 目录结构

```
rag-demo/
├── knowledge/                  # 知识库：10 篇网关文档
│   ├── 01-灰度发布.md
│   ├── ...
│   ├── 10-限流不生效始终200.md
│   └── 来源.md                 # 出处说明，不进知识库
├── main.py                     # 入口：--index 建索引
├── log.txt                     # 运行时追加的日志，不进 git
├── rag/
│   ├── config.py               # 配置：key、接口地址、模型名、目录
│   ├── logger.py               # 往 log.txt 追加一行一行的日志
│   ├── embedder.py             # 文字转向量
│   └── indexing/               # 索引
│       ├── loader.py           #   读 knowledge/ 下的文档
│       └── index.py            #   转向量，存盘、读盘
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
```

`documents.json` 里记录了建索引时用的 embedding 模型。文档转向量用的模型名在 `rag/config.py` 里，换了模型要重新跑 `uv run main.py --index`。

## 用到的库

| 库 | 干什么用 | 用在哪 |
|---|---|---|
| `openai` | OpenAI 官方的 Python SDK。硅基流动的接口兼容 OpenAI 的格式，换个 `base_url` 就能调 | `embedder.py` 调 embedding |
| `numpy` | 做数学计算的库。10 篇文档的向量叠成一个矩阵，算每条向量的长度，并把矩阵存成 `.npy` 文件 | `embedder.py`、`index.py` |
| `pydantic-settings` | 从环境变量和 `.env` 文件读配置，缺了 key 启动时直接报错。它会顺带装上 `pydantic`（定义字段规则）和 `python-dotenv`（读 `.env` 文件） | `config.py` |
| `argparse` | Python 自带。解析命令行参数，这里用来识别有没有带 `--index` | `main.py` |
| `dataclasses` | Python 自带。用类声明一个数据结构，自动生成构造函数。这里用来定义 `Document`、`Index` | `loader.py`、`index.py` |
| `json` | Python 自带。把 Python 对象转成 JSON 文本，以及反过来读回来 | `index.py` 读写 `documents.json` |
| `pathlib` | Python 自带。用对象来表示文件路径，再进行拼接和读写 | `loader.py`、`index.py`、`config.py` |
| `functools.lru_cache` | Python 自带。把函数的返回值缓存起来，同样的调用只执行一次 | `config.py`，配置只读一次 |
| `asyncio` | Python 自带。`async`/`await`，和前端的 `async function`、`await fetch` 是同一类写法 | `main.py`、`embedder.py` |

表里前 3 个用 `uv sync` 安装，后 6 个跟着 Python 就有。`pyproject.toml` 里还列了 `httpx`。

项目管理用 [uv](https://docs.astral.sh/uv/)：它负责装 Python、装依赖、运行程序。

## 用到的模型

| 用途 | 模型 | 平台 |
|---|---|---|
| embedding（文字转向量） | `BAAI/bge-m3`，1024 维 | [硅基流动](https://siliconflow.cn)，免费 |

## 运行

在 `rag-demo/` 目录下：

```bash
cp .env.example .env    # 然后填上 key
uv sync                 # 装依赖
uv run main.py --index  # 建索引
```

如果 `uv sync` 下载很慢，可以临时用清华镜像：

```bash
uv sync --default-index https://pypi.tuna.tsinghua.edu.cn/simple
```

## 知识库出处

10 篇文档逐字摘自 [Apache APISIX](https://github.com/apache/apisix) 和 [Higress](https://github.com/higress-group/higress) 的官方中文文档，两个项目都是 Apache License 2.0。每篇摘自哪个文件、哪一节，见 `knowledge/来源.md`。
