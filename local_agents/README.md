# local_agents — 本地隔离扩展（不影响上游源码）

这些文件是 `MobileWorld` 的本地 agent 扩展，通过
`mw eval --agent-type local_agents/<file>.py` 加载，
不修改上游 `src/` 任何代码。

## general_e2e_nothink.py

**问题**：`qwen3.8-27b` 由 vLLM 部署时把思维链放在独立的 `reasoning`
字段。在较难的 GUI 状态下，模型会把 token 预算全部消耗在 `reasoning`
里，`content` 返回空串，MobileWorld 解析器随即报错：

```
Expected exactly one 'Action:' in the output
```

**解决**：让 vLLM 关闭 Qwen3 的 thinking，模型直接把答案写进 `content`。

正确传参方式是 `extra_body`（OpenAI Python SDK 会拒绝未知的顶层参数）：

```python
extra_body={"chat_template_kwargs": {"enable_thinking": False}}
```

实测对比（同一 prompt）：

| 配置 | reasoning | completion_tokens |
| --- | --- | --- |
| thinking 开 | ~200 字符 | 108 |
| thinking 关 | `null` | 10 |

**效果**（OpenFlightModeTask，同模型同环境）：

| 指标 | thinking 开 | thinking 关 |
| --- | --- | --- |
| 结果 | FAIL (0.0) | **PASS (1.0)** |
| 空响应次数 | 3 | 0 |
| 步数 | 3（卡死） | 5（完成） |

**用法**：

```bash
uv run mw eval \
  --agent-type local_agents/general_e2e_nothink.py \
  --model-name qwen3.8-27b \
  --llm-base-url http://<host>:9004/v1 \
  --task <TaskName>
```

**加载器坑**：MobileWorld 的文件加载器会把模块命名空间里**所有**
`BaseAgent` 子类都实例化，并取第一个。因此父类必须在工厂函数内局部导入，
否则会加载到父类而静默失效。
