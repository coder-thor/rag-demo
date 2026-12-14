# 共享 PostgreSQL + pgvector 实例

本机多个项目共用的一个 PostgreSQL 17 + pgvector 实例。每个项目使用独立的数据库和账号。
以下所有命令都在本目录（`postgres/`）下执行。

## 实例信息

| 项 | 值 |
| --- | --- |
| 镜像 | `pgvector/pgvector:1.0.0-pg17`（PostgreSQL 17，pgvector 1.0.0） |
| 容器 / Compose 项目 | `pgvector` |
| 数据卷 | `pgvector_data`（命名卷，`docker compose down` 不会删除它） |
| 地址 | `127.0.0.1`（只绑定本机回环地址） |
| 端口 | `.env` 中的 `PG_PORT`（当前 `5432`） |
| 超级用户 | `postgres`，密码是 `.env` 中的 `POSTGRES_PASSWORD`，**仅用于运维** |
| 时区 / 编码 | UTC / UTF8 |

文件说明：

- `docker-compose.yml`：服务定义（healthcheck 使用 `pg_isready`，`restart: unless-stopped`）
- `.env`：真实配置和所有密码，权限 600，不提交到 Git
- `.env.example`：配置模板
- `init/`：数据卷为空时首次初始化执行的脚本（收回 PUBLIC 对 `postgres` 库的连接权限）
- `scripts/add-project.sh`：添加项目
- `backups/`：备份文件存放目录，不提交到 Git

### 首次部署

```bash
cp .env.example .env && chmod 600 .env
# 把 POSTGRES_PASSWORD 改成随机值，例如：
#   openssl rand -base64 48 | tr -dc 'A-Za-z0-9' | head -c 40
docker compose up -d
docker compose ps   # 等待 STATUS 显示 (healthy)
```

## 账号与权限模型

- `postgres`：超级用户，只用于运维，不交给任何项目。
- 每个项目对应一个数据库和一个账号，账号名等于库名或以 `<库名>_` 开头（例如库 `smoke`、账号 `smoke_app`），该账号是这个库的属主。
- 项目账号：`NOSUPERUSER NOCREATEDB NOCREATEROLE`；只有自己的库收回了 PUBLIC 的 `CONNECT`/`TEMPORARY` 权限，因此无法连接 `postgres` 库和其他项目的库。
- `vector` 扩展由超级用户在项目库中创建，项目账号可以直接使用 `vector` 类型和各类距离运算符。
- 注意：镜像默认允许**容器内**的本地连接免密（trust）。能执行 `docker exec` 的人就等同于超级用户。从宿主机经端口连接时必须提供密码（scram-sha-256）。

## 添加新项目

```bash
scripts/add-project.sh <db_name> <user_name>
# 例：scripts/add-project.sh myrag myrag_app
```

脚本会做以下事情：

1. 在 `.env` 中查找 `<USER_NAME 大写>_PASSWORD`（例如 `MYRAG_APP_PASSWORD`）；不存在就生成 40 位字母数字随机密码并追加到 `.env`，已存在则复用。
2. 创建账号（已存在则只重新应用权限属性和 `.env` 中的密码），创建属主为该账号的数据库（已存在则跳过）。
3. 收回 PUBLIC 对该库和 `postgres` 库的连接权限，并在该库中执行 `CREATE EXTENSION IF NOT EXISTS vector`。

脚本可以重复执行，不会改动已有数据。脚本不打印密码，只提示变量名。如果库已存在且属主不是该账号，脚本会报错退出，不会做任何修改。

### 项目侧需要配置什么

把密码从本目录的 `.env` 复制到**项目自己的 `.env`**，写成连接串，例如：

```dotenv
# <项目>/.env
DATABASE_URL=postgresql+asyncpg://myrag_app:<MYRAG_APP_PASSWORD 的值>@127.0.0.1:5432/myrag
```

密码只含字母和数字，放进 URL 时不需要转义。项目代码只读取自己的 `DATABASE_URL`，不要引用本目录的 `.env`，也不要使用 `postgres` 账号。

### 连接串模板

- 通用：`postgresql://<user>:<password>@127.0.0.1:<port>/<db>`
- SQLAlchemy + asyncpg：`postgresql+asyncpg://<user>:<password>@127.0.0.1:<port>/<db>`

## 日常运维命令

```bash
docker compose up -d                 # 启动（首次也用这个）
docker compose stop                  # 停止（保留容器）
docker compose start                 # 启动已停止的容器
docker compose restart               # 重启
docker compose down                  # 删除容器和网络，保留数据卷；切勿加 -v
docker compose ps                    # 查看状态 / 健康检查
docker compose logs -f --tail 100    # 查看日志

docker compose exec pgvector psql -U postgres                 # 以超级用户进入 psql
docker compose exec pgvector psql -U smoke_app -d smoke       # 以项目账号进入项目库
```

`docker compose down -v` 会删除数据卷 `pgvector_data`，所有项目的数据都会丢失。

## 备份与恢复（按项目）

备份使用 `pg_dump` 自定义格式（`-Fc`），通过 stdout 写到宿主机的 `backups/` 目录：

```bash
DB=smoke
mkdir -p backups
docker compose exec -T pgvector pg_dump -U postgres -d "$DB" -Fc > "backups/${DB}_$(date -u +%Y%m%dT%H%M%SZ).dump"
ls -lh backups/
```

恢复到一个新的临时库，先检查数据（推荐做法）：

```bash
DB=smoke; OWNER=smoke_app; DUMP=backups/<备份文件>.dump
docker compose exec -T pgvector createdb -U postgres -O "$OWNER" "${DB}_restore"
docker compose exec -T pgvector pg_restore -U postgres -d "${DB}_restore" --exit-on-error < "$DUMP"
docker compose exec -T pgvector psql -U postgres -d "${DB}_restore" -c 'SELECT count(*) FROM vector_demo;'
# 检查完后删除临时库
docker compose exec -T pgvector dropdb -U postgres "${DB}_restore"
```

直接覆盖恢复到原项目库（会先删除库内与备份同名的对象，**操作前先做一次新备份**）：

```bash
docker compose exec -T pgvector pg_restore -U postgres -d "$DB" --clean --if-exists --exit-on-error < "$DUMP"
```

恢复以 `postgres` 身份执行，备份中的对象属主（项目账号）会保持不变；对应的项目账号必须已经存在（先运行 `scripts/add-project.sh`）。

## 使用 Navicat / DBeaver 连接

| 参数 | 值 |
| --- | --- |
| 类型 | PostgreSQL |
| 主机 | `127.0.0.1` |
| 端口 | `5432`（以 `.env` 中的 `PG_PORT` 为准） |
| 初始数据库 | 项目库，例如 `smoke`（**不要填 `postgres`**，项目账号无权连接它） |
| 用户名 | 项目账号，例如 `smoke_app` |
| 密码 | 本目录 `.env` 中对应的 `<USER>_PASSWORD` |
| SSL | 关闭（只监听本机） |

DBeaver 默认可能勾选 "Show all databases"。项目账号没有其他库的连接权限，建议取消勾选。
