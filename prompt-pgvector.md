# 任务：部署一个共享的 PostgreSQL + pgvector 实例

## 参数（按需修改）

- 部署目录：/Users/aphelios/Desktop/agent-dev-course/advanced/lesson-23/rag-demo/postgres
- 镜像：pgvector/pgvector:1.0.0-pg17（锁定版本，禁止使用 latest）
- 容器名：pgvector；命名卷：pgvector_data
- 端口：127.0.0.1:5432；被占用时改用其他空闲端口，并在交付时说明
- 冒烟测试项目：数据库 smoke，账号 smoke_app

## 目标

在部署目录中用 Docker Compose 部署一个可长期运行的 PostgreSQL + pgvector 实例，
供本机多个项目共用。每个项目使用独立的数据库和账号。
本任务只负责实例本身。除部署目录外，不修改任何项目的文件。

## 部署要求

- 部署目录结构：
  - docker-compose.yml
  - .env：真实配置（含所有密码），权限 600，不提交到 Git
  - .env.example：配置模板，不含真实密码
  - .gitignore：至少忽略 .env 和 backups/
  - init/：实例首次初始化脚本
  - scripts/add-project.sh：添加项目的脚本（见下文）
  - README.md：运维文档
- 数据持久化到命名卷，容器重建后数据不丢失
- 配置 healthcheck（pg_isready）和 restart: unless-stopped
- 时区 UTC，编码 UTF8

## 账号与权限模型

- 超级用户 postgres：仅用于运维，不给任何项目使用
- 每个项目一个数据库 + 一个同名前缀的账号，账号是该数据库的属主
- 项目账号不是超级用户，不能建库、建角色，不能连接其他项目的库和 postgres 库
- 所有密码随机生成，至少 32 位，只含 URL 安全字符，只写入部署目录的 .env

## 添加项目脚本 scripts/add-project.sh

- 用法：scripts/add-project.sh <db_name> <user_name>
- 生成密码并写入 .env（已存在则复用，不覆盖）
- 创建账号和数据库，设置上述权限，在该库中启用 vector 扩展
- 可重复执行：重复运行不报错，不改变已有数据
- 不在输出中打印密码，只提示密码在 .env 中的变量名

## 冒烟测试

- 用 add-project.sh 创建冒烟测试项目
- 在其中创建表 vector_demo：
  - id bigserial 主键
  - content text not null
  - embedding vector(3) not null
  - metadata jsonb not null default '{}'
  - created_at timestamptz not null default now()
- 写入 5 条测试数据，metadata 中至少包含两种 category，可重复执行不重复插入

## 限制

- 不删除、不覆盖本机已有的数据库、容器、卷；只能删除本任务自己创建的资源
- 需要 sudo、安装系统软件或可能影响已有数据的操作，先停下来向我确认
  （uv run --with 这类临时 Python 环境不算安装系统软件）
- 不在输出中打印任何密码
- 超出本文要求的改动（额外的安全加固、新增文件等），先列出来问我，不要直接做
- 要求之间无法同时满足时，选影响最小的做法，并在报告中说明

## 验收标准

逐项实际执行并贴出结果，任何一项失败都要定位原因并修复，不得假设成功：

1. docker compose ps 显示容器 healthy，端口只绑定 127.0.0.1
2. SELECT version(); 返回 PostgreSQL 17
3. 冒烟库中 SELECT extversion FROM pg_extension WHERE extname = 'vector'; 返回 1.0.0
4. 从宿主机经 127.0.0.1:<port> 用 smoke_app 和密码连接成功，确认不是超级用户；
   错误密码必须连接失败（镜像默认在容器内对本地连接免密，在容器内连接不算通过）
5. smoke_app 无法连接 postgres 库，无法建库、建角色
6. vector_demo 共 5 条数据
7. 按余弦距离（<=>）查询与 [1,0,0] 最相似的 3 条记录
8. 加上 metadata->>'category' 过滤条件后，再执行一次 Top 3 查询
9. 写入一条探针数据，分别执行 stop/start 和 down/up（不带 -v），探针仍在；验证后删除探针
10. add-project.sh 对同一项目连续执行两次，不报错，数据不变
11. README 中的备份和恢复命令实际执行一次（恢复到临时库，验证后删除）

## 交付物

1. 部署目录下的全部文件
2. README.md，包含：
   - 实例信息：地址、端口、超级用户密码位置
   - 添加新项目的步骤，以及项目侧需要配置什么（连接串放在项目自己的 .env 中）
   - 连接串模板：
     - 通用：postgresql://<user>:<password>@127.0.0.1:<port>/<db>
     - SQLAlchemy + asyncpg：postgresql+asyncpg://<user>:<password>@127.0.0.1:<port>/<db>
   - 启动、停止、重启、查看日志、进入 psql 的命令
   - 按项目用 pg_dump 备份、pg_restore 恢复的命令
   - 使用 Navicat 或 DBeaver 连接的参数（初始数据库填项目库，不要用 postgres）
3. 简短的执行报告：做了什么、验收结果、偏离要求的地方及原因
