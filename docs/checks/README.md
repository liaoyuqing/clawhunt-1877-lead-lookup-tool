# 证据日志

| 文件 | 生成方式 | 内容 |
| --- | --- | --- |
| `pytest.log` | `python -m pytest -v` | 68 个用例逐条结果与总耗时 |
| `alembic.log` | `DATABASE_URL=sqlite:///./mig.db python -m alembic upgrade head` | 迁移版本 0001 建表 |
| `smoke_http.log` | `bash scripts/smoke_http.sh` | 真实 HTTP（uvicorn）下的 AC1–AC4 请求与响应 |
| `ac1_owner_scope.log` | `python scripts/capture_evidence.py` | owner 范围：业务员被拒 / 主管通过 / 负向对照 |
| `ac2_confirmed_minutes.log` | 同上 | 已确认纪要返回、草稿不返回、仅草稿线索的说明 |
| `ac3_limit_validation.log` | 同上 | limit=50 → 422 的原始错误体 |
| `ac4_eight_qa.log` | 同上 | 8 个问答的参数、HTTP 状态、渲染字符数、答案摘要 |
| `evidence_run.log` | 同上 | 四个证据文件的生成结果与 `failures = 0` |
| `pytest_clean_clone.log` | 新克隆目录里 `python -m pytest -q` | 证明不依赖原目录残留文件 |
| `smoke_http_clean_clone.log` | 新克隆目录里 `bash scripts/smoke_http.sh` | 同上，6 段真实 HTTP 请求 |
