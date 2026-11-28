# lead_lookup — 员工 AI 助手的只读线索查询工具

会员空间平台 Stage v「员工 AI 助手入口」下的一个工具：让业务员/主管用自然语言问
「我这周有哪些 A 档线索还没跟进」「示例科技上次拜访谈了什么」，由助手翻译成
`lead_lookup` 的一次调用并据此作答。

本仓库是可独立运行、可独立验证的实现：FastAPI 服务 + 工具注册 + CRM / 招商 AI 接口桩 +
94 个 pytest 用例 + 逐条验收证据日志。**不含任何真实企业、真实联系人或客户名称**，
数据全部是 `app/seed.py` 里的虚构样例。

---

## 1. 工具契约

```
lead_lookup(
  mode: "list" | "detail"            # 必填
  # --- list 模式 ---
  owner?: "me" | "team"              # 默认 me；team 仅主管可用
  grade?: "A" | "B" | "C" | "D"
  stage?: string                     # 取 CRM 字典（code 或中文标签均可）
  no_follow_up_days?: 1..90          # 超过 N 天未跟进
  limit?: 1..20                      # 默认 10
  # --- detail 模式 ---
  lead_id?: uuid
)
```

| 约束 | 行为 |
| --- | --- |
| `limit=50` | 参数校验直接拒绝，HTTP 422 `invalid_argument`，不静默截断到 20 |
| `no_follow_up_days=0 / 91` | 同上，422 |
| 未知 `stage` | 422，并在 message 里回列可选值（CRM 字典） |
| 未知字段（如 `limts`） | 422；避免拼错参数后拿到默认页却以为查到了 |
| 业务员传 `owner=team` | 403 `permission_denied`，带 `allowed_owners:["me"]` 与改法提示；**不返回空列表** |
| 主管传 `owner=team` | 200，返回所辖站点的全部线索 |
| detail 取未确认纪要 | 永不返回；查询层就带 `status='confirmed'` 过滤 |
| 联系人姓名 | 只在 `contact` 里返回掩码值并标 `x-pii: true`，原值不出现在任何响应 |
| 结果长度 | 序列化后硬上限 3000 字符，超出按「最近跟进时间最旧优先」截断并置 `truncated` |

响应信封：

```json
{"tool":"lead_lookup","status":"ok","generated_at":"...","result":{...}}
```

错误信封（`permission_denied` / `invalid_argument` / `not_found` / `unauthenticated` / `upstream_unavailable`）：

```json
{"error":{"code":"invalid_argument","message":"参数校验失败：limit ...","errors":[{"field":"limit","message":"...","type":"less_than_equal"}]}}
```

---

## 2. 依赖与运行环境

**需要**：Python 3.11+（实测 3.11.9）。生产目标 PostgreSQL 16 + Redis，本地开发与测试
不需要数据库服务，用 SQLite 文件即可。

**不需要**：不需要 PostgreSQL、不需要 Redis、不需要任何外部 API 与密钥。CRM 与招商 AI
走接口桩（`LEAD_LOOKUP_USE_STUBS=true` 默认值），密钥只在对接真实上游时才从环境变量读。

```bash
# ① 装依赖（约 15 秒）
python -m venv .venv && . .venv/Scripts/activate     # Windows: .venv\Scripts\activate.bat
pip install -r requirements-dev.txt

# ② 建库 + 灌虚构数据（打印 seeded org ... leads 5）
python -m app.seed

# ③ 跑测试（预期 94 passed）
python -m pytest

# ④ 起服务（预期 Uvicorn running on http://127.0.0.1:8000）
python -m uvicorn app.main:app --port 8000

# ⑤ 冒烟（另开一个终端；真实 HTTP，逐条打印 AC 请求与响应）
bash scripts/smoke_http.sh

# ⑥ 重新生成验收证据日志到 docs/checks/（预期 failures = 0）
python scripts/capture_evidence.py
```

数据库迁移（生产用 PostgreSQL，`DATABASE_URL` 从环境变量读）：

```bash
export DATABASE_URL=postgresql+psycopg://<user>:<password>@<host>:5432/<db>
python -m alembic upgrade head
```

环境变量一律从进程环境读取，仓库里没有也不需要任何密钥文件；`.env.example` 只列名字。

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./dev.db` | 生产指向 PostgreSQL 16 |
| `LEAD_LOOKUP_USE_STUBS` | `true` | false 时改用真实 CRM / 招商 AI 客户端 |
| `CRM_BASE_URL` / `SAI_BASE_URL` | 空 | 真实上游地址，仅非桩模式需要 |
| `CRM_API_KEY` / `SAI_API_KEY` | 空 | 由部署平台注入，不落仓库 |
| `LEAD_LOOKUP_CHAR_BUDGET` | `3000` | 结果字符上限 |
| `OUTBOUND_TIMEOUT_SECONDS` | `5` | 上游超时 |
| `IAM_MODE` | `trusted_gateway` | `signed` 时校验身份签名 |
| `IAM_SHARED_SECRET` | 空 | 签名模式的共享密钥，由部署平台下发 |

---

## 3. 上游对接点（接口桩 → 真实服务）

| 依赖工单 | 本仓库桩 | 对接点（换真实实现时改这里） |
| --- | --- | --- |
| S2-CRM 线索 | `app/clients/crm.py` `CrmClient` | `list_leads` / `fetch_lead` / `fetch_follow_ups` / `fetch_latest_confirmed_note`，对应 `GET {CRM_BASE_URL}/leads`、`/leads/{id}`、`/leads/{id}/follow-ups`、`/leads/{id}/minutes?status=confirmed` |
| S5-SAI 初判与纪要 | `app/clients/sai.py` `SaiClient` | `fetch_assessment` → `GET {SAI_BASE_URL}/leads/{id}/assessment` |
| S2-IAM 身份与数据范围 | `app/iam.py` | 两种模式：`IAM_MODE=trusted_gateway`（本地默认，网关信任头）与 `IAM_MODE=signed`（请求头需带 HMAC-SHA256 签名，密钥取自 `IAM_SHARED_SECRET`）。S2-IAM 上线后换成验签后的 JWT 解析，`Identity` 结构不变 |

桩与真实现共用同一组 dataclass 返回类型，所以工具层与测试不需要改动。
`LEAD_LOOKUP_USE_STUBS=false` 且缺少上述任一变量时，`GET /healthz` 会在
`missing_upstream_settings` 里列出缺的变量名，不会带着半配置去请求上游。

---

## 4. 目录

```
app/
  main.py                FastAPI 应用（POST /api/v1/tools/lead_lookup、GET /api/v1/tools 等）
  iam.py                 S2-IAM 身份桩 + 数据范围判定
  models.py              SQLAlchemy 2 模型（统一列 id/org_id/site_id/created_at/created_by/updated_at/deleted_at）
  types.py               时区安全的 UTCDateTime（SQLite 往返不丢 tz）
  pii.py                 姓名掩码 + x-pii 标记
  presenter.py           结果裁剪与 3000 字符预算
  seed.py                5 条虚构线索、跟进、已确认/草稿纪要、AI 初判
  clients/crm.py         S2-CRM 接口桩
  clients/sai.py         S5-SAI 接口桩
  tools/registry.py      工具注册表（JSON schema + handler）
  tools/schema_lead_lookup.py  参数模型与 JSON schema（同一份定义导出给模型并做校验）
  tools/lead_lookup.py   工具实现（list / detail 两个分支）
migrations/              Alembic（0001 建四张表）
tests/                   94 个用例：权限 14、纪要 10、校验 28、字段契约 10、身份边界 13、8 问 9、契约 7、反向对照 3
docs/checks/             逐条 AC 证据日志
scripts/                 capture_evidence.py、smoke_http.sh
```

---

## 5. 逐条验收怎么复现

全部命令在仓库根目录执行，输出与 `docs/checks/` 下同名日志一致。

### AC1 业务员传 owner=team 报权限错误，主管传 owner=team 返回团队数据

```bash
python -m pytest tests/test_permissions.py tests/test_identity_boundary.py -q   # 27 passed
bash scripts/smoke_http.sh                             # 看 "AC1" 两段
cat docs/checks/ac1_owner_scope.log
```

预期：业务员 `http_status=403`、`error_code=permission_denied`、`error_field=owner`、
`allowed_owners=['me']`；主管 `http_status=200`、`owner_echo=team`、
`total_matched=5 returned=5`；反向对照：同一业务员 `owner=me` 只返回自己名下 3 条。

### AC1 补充：grade / stage 过滤与每行字段

`python -m pytest tests/test_field_contract.py -q`（10 passed）与 `docs/checks/fields_list_detail.log`：
list 每行固定 7 个字段（lead_id / company / grade / stage / last_contact_at / no_follow_up_days / next_action），
`grade=A|B|C|D` 与 `stage=<CRM 字典>` 逐值验证「返回的每一行都符合该过滤条件」（不是只回显参数），且 grade 与 stage 可叠加。

### AC2 detail 模式下未确认的纪要草稿不出现在结果中

```bash
python -m pytest tests/test_confirmed_minutes.py -q      # 10 passed
cat docs/checks/ac2_confirmed_minutes.log
```

预期：示例科技有「1 条已确认 + 1 条更新但未确认的草稿」，detail 只回已确认那条，
`draft_marker_present=False`、`draft_only_text_present=False`；环轨数据只有草稿，
返回 `confirmed_note=None` 且带「该线索暂无已复核确认的纪要」说明。
另有 `test_database_really_holds_a_draft_for_that_lead` 先断言库里确实存在草稿行，
保证前一条断言不是因为「本来就没有草稿」而假通过。

### AC3 limit 传 50 被参数校验拒绝

```bash
python -m pytest tests/test_validation.py -q            # 28 passed
cat docs/checks/ac3_limit_validation.log
```

预期：`limit=50` → `http_status=422`、`error_code=invalid_argument`、
`error_detail=[{"field":"limit","message":"Input should be less than or equal to 20","type":"less_than_equal"}]`；
`limit=1/20` → 200，`limit=21` → 422。

### AC2 补充：detail 返回的字段

detail 返回 3 条跟进摘要（每条含 happened_at / channel / summary / next_step）与最新已确认纪要的
needs 与 next_step（`docs/checks/fields_list_detail.log` 的 `detail_confirmed_note.needs`、`detail_confirmed_note.next_step` 两行）。

### AC4 8 个虚构问答测试全部通过

```bash
python -m pytest tests/test_qa_scenarios.py -q          # 9 passed（8 个问答 + 1 个数量守卫）
cat docs/checks/ac4_eight_qa.log
```

八个问题见 `tests/test_qa_scenarios.py` 的 docstring 与 `docs/checks/ac4_eight_qa.log`，
每题都写明期望的模型参数、实际响应与渲染字符数。

---

## 6. 测试与实测数字

| 项 | 值 | 证据 |
| --- | --- | --- |
| 测试文件 | 8 | `ls tests/test_*.py` |
| 用例数 | 94 passed | `docs/checks/pytest.log` |
| 用例分布 | 权限 14 / 纪要 10 / 校验 28 / 字段契约 10 / 身份边界 13 / 8 问 9 / 工具契约 7 / 反向对照 3 | `python -m pytest --collect-only -q` |
| 迁移 | 1 个版本，建 4 张表 | `docs/checks/alembic.log` |
| 统一列 | 四张业务表均含 id/org_id/site_id/created_at/created_by/updated_at/deleted_at | `docs/checks/schema_columns.log` |
| 真实 HTTP 冒烟 | 6 段请求全部符合预期 | `docs/checks/smoke_http.log` |
| 证据脚本 | 4 条 AC 全 PASS，`failures = 0` | `docs/checks/ac*.log` |
| 干净克隆复跑 | `git clone` 到空目录后测试与冒烟均 exit=0 | `docs/checks/pytest_clean_clone.log`、`docs/checks/smoke_http_clean_clone.log` |

---

## 7. 已知边界

- 身份来自网关信任头（S2-IAM 桩）。默认 `IAM_MODE=trusted_gateway` 供本地开发；`IAM_MODE=signed` 时每个请求必须带
  `x-iam-timestamp` 与 `x-iam-signature`（对规范化身份串做 HMAC-SHA256，密钥来自 `IAM_SHARED_SECRET`），
  过期、错签、角色被替换一律 401。C4 证据见 `docs/checks/identity_boundary.log`。
  生产上线建议直接置为 `signed`，或等 S2-IAM 的 JWT 验签替换 `identity_from_headers`。
- `owner=team` 的「团队」目前定义为「调用者所辖站点里的全部线索负责人」。等 S2-IAM 的组织
  汇报关系接口就绪后改为按汇报链取人，改动点只有 `CrmClient.team_user_ids_for`。
- 台账/字典（阶段取值）以 S2-CRM 为准，本仓库的 `app/stages.py` 是镜像；字典变动时同步即可。
