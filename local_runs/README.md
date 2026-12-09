# 本地初步测试记录

> 环境：`mobile_world_env_0` 单容器 + `emulator-5554`（Pixel 8 API 34，1080×2400）
> 被测 Agent：`local_agents/general_e2e_nothink.py`（`general_e2e` + thinking 关闭）
> 被测模型：`qwen3.8-27b` @ `http://123.60.91.241:9004/v1`（OpenAI 兼容）
> 模拟用户模型：`.env` 中 `USER_AGENT_MODEL=dsv4`（仅 `--enable-user-interaction` 时生效）

## 1. thinking 开关对照（OpenFlightModeTask）

| 配置 | 结果 | 空响应 | 步数 | 完成 tokens |
| --- | --- | --- | --- | --- |
| thinking 开（`general_e2e`） | FAIL 0.0 | 3 次 | 3（卡死） | 394 |
| **thinking 关（`general_e2e_nothink`）** | **PASS 1.0** | **0 次** | **5** | 324 |

结论：thinking 关闭后解析失败问题消失，任务可正常完成。

## 2. 代表性任务

| 任务 | 类别 | 结果 | 步数 | 总 tokens | 失败原因 |
| --- | --- | --- | --- | --- | --- |
| OpenFlightModeTask | 系统设置 | **PASS 1.0** | 5 | 27,467 | — |
| SetAlarmTask | 原生功能（闹钟+铃声+振动） | **PASS 1.0** | 14 | 92,227 | — |
| SumFileLinesTask | 文件系统（解压+逐文件统计） | FAIL 0.0 | 20（上限） | 139,678 | 答案为空：`Invalid answer format: (expected integer)` |
| PlanDrivingRouteSmsTask | 跨 App（地图→短信） | FAIL 0.0 | 20（上限） | 144,740 | 短信未发出：`SMS not found sent to 13600136000` |

**通过率 2/4（含 thinking 对照前的失败）**；按关闭 thinking 后的 4 个任务计为 **2/4 = 50%**。

## 3. 失败模式分析

### SumFileLinesTask — 陷入循环
- 第 12 步起，模型对同一屏幕重复给出**完全相同的 Thought 与点击动作**（9 次以上），
  直到 `--max-round 20` 耗尽。
- 特征：模型认为"我看得到 zip 内有 9 个文件"，但点击后界面未变化，
  它没有察觉动作无效，也未切换策略。
- 属于**缺乏动作结果校验/去重**的典型失败，而非 thinking 或解析问题（空响应 0 次）。

### PlanDrivingRouteSmsTask — 目标未达成就停止
- 模型花了 20 步在地图内反复尝试获取坐标（Share → Clipboard → Measure distance 循环），
  始终没进入短信环节，最终判分为"未发出短信"。
- 特征：**子目标识别与步骤预算分配不当**，把全部步数耗在第一个子目标上。

## 4. 可复现命令

```bash
cd MobileWorld
uv run mw eval \
  --agent-type local_agents/general_e2e_nothink.py \
  --model-name qwen3.8-27b \
  --llm-base-url http://123.60.91.241:9004/v1 \
  --task <TaskName> --max-round 20 --step-wait-time 2 --timeout 900 \
  --device emulator-5554 --log-file-root traj_logs/rep_<TaskName>
```

## 5. 证据边界

- 以上为**本地初步冒烟测试**，样本量小（4 个任务）、单次运行、单一模型，
  **不能**作为 MobileWorld 榜单成绩或论文中的对比实验结论。
- `traj_logs/` 已被 git 忽略；`local_runs/smoke_summary.json` 仅记录
  任务名、步数、token 数与轨迹文件哈希，不含原始截图。
- 若要写入论文/证据台账，需按上级 `../AGENTS.md`「工作边界与证据规则」
  补齐输入、脚本、环境、运行输出与可追溯记录。
