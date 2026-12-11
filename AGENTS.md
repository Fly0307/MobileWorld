# AGENTS.md — MobileWorld 子模块工作说明

本文件适用于 `毕业设计/MobileWorld/` 子模块。上级项目规则仍见
`../AGENTS.md`；若两者冲突，涉及本子模块运行细节时以本文件为准，
涉及论文证据边界时以上级文件为准。

> 该仓库是 `Tongyi-MAI/MobileWorld` 的 fork。本地扩展一律放在
> `local_agents/` 等新增目录，**不修改上游 `src/` 源码**，便于后续同步上游。

## 0. 分支与同步流程（最先阅读）

| 角色 | remote | 用途 |
| --- | --- | --- |
| `origin` | `git@github.com:Fly0307/MobileWorld.git` | 个人 fork，工作分支为 **`zx`** |
| `upstream` | `https://github.com/Tongyi-MAI/MobileWorld.git` | 官方上游，只读 |

**所有修改与提交都在 `zx` 上进行，`main` 只跟踪官方上游、不直接提交。**

```bash
git fetch upstream
git checkout zx
git merge upstream/main --no-edit   # 先吸收官方更新
# ... 修改与测试 ...
git add -A && git commit -m "..."
git push origin zx                  # 推送到个人 fork 的 zx
```

- 开工前、提交前都先同步 `upstream/main`，避免长期分叉。
- 合并冲突在 `zx` 上解决并重新测试；不要修改 `upstream/main`。
- 早期在 `main` 上的本地提交（local_agents / AGENTS.md / local_runs）
  已 cherry-pick 到 `zx`，`main` 不再接受新提交。
- 父仓 `.gitmodules` 中 `branch = zx`，父仓子模块指针必须指向已推送的 `zx` 提交。

---

## 1. 环境要求与快速自检

| 依赖 | 要求 | 检查命令 |
| --- | --- | --- |
| Docker | 支持 `--privileged` | `docker info` |
| KVM | 硬件加速 | `ls -l /dev/kvm`（用户需在 `kvm` 组） |
| Python | 3.12（`uv` 自动安装） | `uv run python -V` |
| 镜像 | `ghcr.io/tongyi-mai/mobile_world:latest`（约 21 GB） | `docker images \| grep mobile_world` |

```bash
uv sync                  # 依赖只装进本目录 .venv，不污染系统 Python
uv run mw env check      # 6 项检查：Docker/权限/KVM/NAT/.env/镜像
```

`mw env check` 不需要 `sudo`；当前用户已在 `docker` 与 `kvm` 组即可。
该命令的镜像检查会交互式询问是否拉取新镜像，非交互环境请加超时或直接跳过。

## 2. `.env` 配置（禁止写入明文凭据）

`.env` 已被 `.gitignore` 忽略，并且**必须**用环境变量插值，绝不提交明文 key：

```bash
API_KEY=${LOCAL_KEY}
USER_AGENT_API_KEY=${LOCAL_KEY}
USER_AGENT_BASE_URL=http://<text-model-host>:9001/v1
USER_AGENT_MODEL=dsv4
```

- 凭据只在当前 shell/项目作用域注入：`export LOCAL_KEY=...`，不要写进
  `~/.zshrc` 或任何全局配置。
- `python-dotenv` 支持 `${VAR}` 插值，解析后即可被 `env check` 与运行时读到。

### `USER_AGENT_*` 与 `--model-name` 是两套独立的模型配置

| 配置 | 角色 | 谁读取 |
| --- | --- | --- |
| `USER_AGENT_MODEL/BASE_URL/API_KEY` | **模拟用户 Agent**，仅在带 `--enable-user-interaction` 的 `*AskUserTask` 中回答 `ask_user` | `src/mobile_world/tasks/base.py`（任务初始化时） |
| `--model-name` / `--llm-base-url` | **被测 Agent**，真正操作 Android 屏幕 | CLI 参数 |

因此 `.env` 里写 `dsv4` 而当次评测用 `qwen3.8-27b` 是正常的，不是配置错误。
纯 GUI 任务（无 `--enable-user-interaction`）根本不会调用 `USER_AGENT_*`。

## 3. 启动模拟器

```bash
# 1 个容器（默认端口 backend 6800 / viewer 7860 / vnc 5800 / adb 5556）
uv run mw env run --count 1

# dev 模式：挂载本地 src/，便于改代码后 env restart 生效（仅支持单容器）
uv run mw env run --dev
```

启动要点：

- 容器内 Android 模拟器约需 30–120 秒完成冷启动；`docker ps` 显示
  `health: starting` 属正常，等待变为 `(healthy)` 后再跑任务。
- `/health` 的 `devices` 列表是**懒注册**的：初始为 `[]` 属正常，
  第一次 `/init?device=emulator-5554` 或首个任务初始化后才会出现设备。
- 判断就绪的可靠方式：

```bash
curl -s http://localhost:6800/init?device=emulator-5554   # 返回 viewport_size
curl -s "http://localhost:6800/state?device=emulator-5554" # current_app
curl -s http://localhost:6800/health                       # devices 非空且 true
```

## 4. 运行评测

```bash
uv run mw eval \
  --agent-type <registered_name | path/to/agent.py> \
  --model-name <model> \
  --llm-base-url <openai_compatible_base_url> \
  --task <TaskName | ALL> \
  --max-round 20 --step-wait-time 2 --timeout 900 \
  --device emulator-5554 \
  --log-file-root traj_logs/<run_name>
```

- `--llm-base-url` 必须是 **OpenAI 兼容** 端点（`/v1/chat/completions`）。
  Anthropic 格式端点（如 `/v1/messages`）不能直接用于本 CLI。
- 可用 `--auto-retry N` 控制失败重试次数。
- `--enable-mcp` / `--enable-user-interaction` 会显著提高依赖要求，初次调试建议关闭。

### 后台运行的坑

评测是长任务，必须脱离当前 shell 会话，否则会话结束后进程会被回收
（表现为日志在某个 LLM 请求处戛然而止）：

```bash
setsid nohup uv run mw eval ... > /tmp/mw_eval.log 2>&1 < /dev/null &
disown
```

## 5. 本地 agent 扩展（不改上游源码）

`mw eval --agent-type <file.py>` 支持从文件加载自定义 agent。
**加载器会实例化模块命名空间中所有 `BaseAgent` 子类并取第一个**，
因此：

- 模块里只能暴露**一个** BaseAgent 子类；
- 父类必须用函数内局部导入（见 `local_agents/general_e2e_nothink.py`），
  否则会静默加载到父类。

### qwen3.8-27b 必须关闭 thinking

该模型的思维链放在独立 `reasoning` 字段，较难状态下 `content` 会返回空，
导致 `Expected exactly one 'Action:'` 解析失败。解决方式（实测有效）：

```python
extra_body={"chat_template_kwargs": {"enable_thinking": False}}
```

注意：`chat_template_kwargs` **不能**作为顶层参数（OpenAI SDK 会拒绝），
必须放进 `extra_body`；`enable_thinking` 直接放顶层无效。

现成扩展：`local_agents/general_e2e_nothink.py`（详见同目录 README）。

## 6. 结果与日志

- 轨迹：`traj_logs/<run>/<TaskName>/traj.json`（每步 prediction/action/token）
- 逐线程日志：`traj_logs/<run>/<TaskName>/thread_*.log`
- 判分：日志中 `task_score: X, reason: ...`，最终 `completed on ... success=..., score=...`
- **`traj_logs/` 已被 git 忽略**，不要当作可提交证据；需要固化的结果应
  先整理成摘要表再入库。

## 7. 资源与清洁

- 每个模拟器容器约占 2–4 GB 内存；镜像 21 GB。启动多个前先看
  `free -g` 与 `df -h`。
- 任务初始化会加载 AVD 快照 `init_state`（固定日期 2025-10-16），
  这会覆盖当前模拟器状态，属预期行为。
- 停止：`uv run mw env rm`（或 `uv run mw env rm --all`）；
  容器以 `--rm` 启动，删除后不可恢复。

## 8. 证据边界

本子模块的评测结果若要写入论文或证据台账，必须按上级 `../AGENTS.md`
的「工作边界与证据规则」登记：输入数据、脚本、环境、运行输出、
可追溯记录缺一不可；模型口径差异（如 e2e 融合模型 vs 独立 Grounder）
必须在结论中显式限定。
