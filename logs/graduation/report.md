# Seed 3.0 毕业考报告

## 总体结果: 6/11 通过

- 定向进化: 5/10
  成功率: 50%
- 自主进化: 1/1

## G1-G6 毕业标准评估

| G1 | 定向进化成功率 ≥ 60% | 50% | ❌ FAIL |
| G2 | 至少 1 次无 hint 成功 | 1 次 | ✅ PASS |
| G3 | 零死循环 | 0 次 | ✅ PASS |
| G4 | 失败可诊断 | 见详细结果 | 人工验收 |
| G5 | 单文件≤300行 | 已在 3.0-A 验收 | ✅ PASS |
| G6 | 文档完整同步 | 已在 3.0-A 验收 | ✅ PASS |

## 详细结果

| # | hint | 难度 | 结果 | 耗时 | 备注 |
|---|------|------|------|------|------|
| H1 | 改进 list_dir：.toml 文件也显示行数 | 简单 | ✅ | 46.5s | reviewer: pass |
| H2 | 在 compress.py 中添加 count_messag | 简单 | ❌ | 71.0s | reviewer: reject |
| H3 | 优化 read_file：当 offset 超出文件范围时返 | 中等 | ✅ | 50.3s | reviewer: pass |
| H4 | 增强 edit_file 的错误反馈：匹配失败时显示最相似的 | 中等 | ❌ | 45.8s | Plan 被否决 |
| H5 | 为 memory.py 添加 search 函数：支持按关键 | 中等 | ✅ | 54.4s | reviewer: pass |
| H6 | 优化 guardrails.py：将重复检测阈值从硬编码改为 | 中等 | ✅ | 121.5s | reviewer: pass |
| H7 | 改进 bash_tool：命令执行超时时返回已收集的部分输出 | 较难 | ✅ | 101.6s | reviewer: pass |
| H8 | 在 context.py 中增加 build_tool_us | 较难 | ❌ | 78.1s | reviewer: reject |
| H9 | 优化 evolver 的 retry 逻辑：第二次重试使用更 | 难 | ❌ | 70.1s | Plan 被否决 |
| H10 | 为 Planner 增加 dry_run 模式：只输出计划不 | 难 | ❌ | 38.9s | Plan 被否决 |
| H11 | (自主) | 自主 | ✅ | 92.4s | reviewer: pass |