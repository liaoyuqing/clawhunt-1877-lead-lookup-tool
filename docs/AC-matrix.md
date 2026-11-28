# 验收标准 × 产物 × 证据

| AC | 原文 | 实现 | 测试 | 证据文件 |
| --- | --- | --- | --- | --- |
| 1 | 业务员传 owner=team 时返回权限错误，主管传 owner=team 返回团队数据（测试） | `app/tools/lead_lookup.py` `LeadLookupService._scope` 在业务员 + team 时抛 `PermissionDenied`（HTTP 403，`allowed_owners:["me"]`，不返回空列表）；主管走 `identity.managed_site_ids` 汇总所辖站点全部负责人 | `tests/test_permissions.py` 14 例，含「静默降级会被抓」的 `tests/test_reverse_control.py::test_silent_downgrade_would_be_caught` | `docs/checks/ac1_owner_scope.log` |
| 2 | detail 模式下未确认的纪要草稿不出现在结果中（测试断言） | `CrmClient.fetch_latest_confirmed_note` 在 SQL 层带 `MeetingNote.status == "confirmed"`，草稿不进入展示层 | `tests/test_confirmed_minutes.py` 10 例，含「库里确实有草稿」的前置断言与 `LeakyCrmClient` 反向对照 | `docs/checks/ac2_confirmed_minutes.log` |
| 3 | limit 传 50 时被参数校验拒绝（测试） | `app/tools/schema_lead_lookup.py` 的 `Limit = Annotated[int, Field(ge=1, le=20)]`，同一份定义导出为 JSON schema 并用于请求校验 | `tests/test_validation.py` 28 例（含 0/-1/21/50/200 拒绝与 1/5/10/20 通过） | `docs/checks/ac3_limit_validation.log` |
| 4 | 8 个虚构问答测试全部通过 | `lead_lookup` 的 list/detail 两分支 + `app/presenter.py` 的 3000 字符预算 | `tests/test_qa_scenarios.py` 8 个 `test_q*` + 1 个数量守卫 | `docs/checks/ac4_eight_qa.log` |
