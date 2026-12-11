# 渚线零担·报价费用披露护栏

渚线零担的 6 人报价组试运行单列费用明细，对小件非危险货展示发货与送达两种报价摘要。财务关心客户确认是否沿用了报价原样。不同报价入口共享账户，旧版回执可能错误地计入新轮试验。

交接结果为按账户入口返回核销安全的报价披露样式及金额一致性回落原因。

## 本地运行

使用 Python 3.11.2。应用只依赖标准库，SQLite 以 WAL 模式保存状态。
在新数据文件上运行演示。命令接受 JSON 文件，也可使用 `-` 从标准输入读取。

```sh
export CATALOG_DB=data/example.sqlite3
python3 -m app seed
python3 -m app demo
python3 -m app --actor demo-viewer --role viewer search examples/query.json
python3 -m app --actor demo-viewer --role viewer search examples/dirty-query.json
python3 -m app operate examples/operation.json --key sample-operation
python3 -m app --actor demo-viewer --role viewer search examples/after-query.json
python3 -m app deltas --limit 4
python3 -m unittest
```

正常样例首条结果为 `FQ-620`。异常样例命令报告结构化输入错误。
可在已配置 pytest 的测试环境中运行 `pytest -q`。

## 业务流程

- 08:15 装入南湾零担两条人工报价。
- 08:30 为约定账户生成披露摘要和报价凭证。
- 09:00 采集未包含临时上楼费的确认回执。
- 09:05 核对独立入口与账户范围不会串组。
- 09:20 差异回执超过财务阈值时停止新样式。
- 09:25 继续走该票总价兜底并保留差额。

## 柜台开票

一天分 8 个时段，每个时段由一处窗口当班。只有一处当班窗口时，询价单列出运费、服务费和保险费；
领条凭号即该次 `observe=true` 搜索返回的 `impression_id`。已停办的旧排班单不接单，
除非当班的正是它，此时该时段照常只报总价。

同一时段有两处窗口都当班且运价相同时，报价时即定下接单窗口：能逐项签清三项费用的窗口优先，
凭条上的 `window` 与 `signable` 让货主看出这张凭条能签什么；两处都只肯签总价时也固定一个窗口。

凭条归属询价当时的窗口，接替窗口发布新排班不会挪动它；一次询价只出一张凭条，
换受理号重试返回原凭条。命令为 `claim <reference> <acceptance>` 与 `voucher <reference>`。

## HTTP 服务

通过环境变量传入三枚不同、长度至少 24 位的 ASCII 令牌。
`viewer` 可查询和反馈，`editor` 可导入和预演，`publisher` 可发布、回滚和审计。
`CATALOG_DB` 指定本地 SQLite 文件。`CATALOG_PORT` 可覆盖 Compose 的宿主机端口。

```sh
export CATALOG_VIEWER_TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
export CATALOG_EDITOR_TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
export CATALOG_PUBLISHER_TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
docker compose up --build -d
```

默认 Compose 端口为 19845，健康检查为 `/healthz`。本地可运行 `python3 -m app serve --seed`。
可用接口见 [HTTP 字段](docs/http.md)，上线与回滚规则见 [变更发布](docs/releases.md)。

## 目录结构

```text
app/                  Python 应用入口、命令和 HTTP 服务
  access.py           三角色授权与请求身份
  cli*.py             JSON 子命令、输入解析和错误退出
  http_api.py         ThreadingHTTPServer 与请求并发上限
  protocol.py         版本化 HTTP 路由及 JSON 请求边界
  db.py / schema.py   SQLite WAL 初始化、事务和表约束
  inventory.py        有序输入、软撤回与草稿快照
  postings.py         版本化倒排词项及增量更新
  releases.py         发布代次、校验与回滚
  release_checks.py   样例预演及校验签名
  search.py           请求读取固定代次并分发给领域引擎
  mutations.py        在同一事务内执行领域操作和重新发布
  feedback.py         曝光与反馈登记
  vouchers.py         询价凭号与一次一票的报价凭条
  journal.py          幂等回执和审计事件
  domain/            本业务查询、写入规则与演示数据
    contracts.py    项目约定、演示数据和可用操作
    engine.py       在线检索、推荐或答案选择
    workflow.py     业务变更校验及生成记录变更
    finance.py       查询和写入共用的业务规则
tests/               unittest 业务规则、并发、发布与端到端测试
examples/            正常查询、异常查询和上线操作 JSON
docs/                HTTP 合约和发布运行说明
Dockerfile           固定到 Python 3.11.2 的基础镜像
compose.yaml         API 服务和 SQLite 命名卷
requirements.txt     空依赖清单
pyproject.toml       工程元数据和可选 pytest 发现配置
```
