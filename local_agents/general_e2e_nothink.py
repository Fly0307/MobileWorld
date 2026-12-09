"""Local extension: GeneralE2E agent with reasoning/thinking disabled.

Why
---
qwen3.8-27b served by vLLM keeps chain-of-thought in a separate `reasoning`
field. On harder GUI states it spends the whole token budget there and returns
an empty `content`, which MobileWorld's parser rejects with
"Expected exactly one 'Action:' in the output".

Turning thinking off makes the server emit the answer directly in `content`.
Verified against the live endpoint:
  - prompt:  "Output exactly: Action: {...}"
  - without: reasoning ~200 chars, completion_tokens 108
  - with   : reasoning null,            completion_tokens 10

How
---
The OpenAI Python SDK rejects unknown top-level kwargs, so the flag must travel
inside `extra_body`, which the SDK forwards verbatim to the HTTP payload.
`chat_template_kwargs` is the parameter vLLM's Qwen3 chat template reads.

Usage
-----
    uv run mw eval --agent-type local_agents/general_e2e_nothink.py ...

This is an isolated extension; upstream MobileWorld source is untouched.
"""


def _make_cls():
    # Parent is imported inside this function on purpose: MobileWorld's agent
    # loader instantiates every BaseAgent subclass visible in module globals and
    # keeps the first one, so the parent must not leak into this module's scope.
    from mobile_world.agents.implementations.general_e2e_agent import (
        GeneralE2EAgentMCP as _Parent,
    )

    class GeneralE2ENoThink(_Parent):
        """GeneralE2E that asks vLLM to skip Qwen3 thinking."""

        def openai_chat_completions_create(self, model, messages, **kwargs):
            extra_body = dict(kwargs.get("extra_body") or {})
            template_kwargs = dict(extra_body.get("chat_template_kwargs") or {})
            template_kwargs["enable_thinking"] = False
            extra_body["chat_template_kwargs"] = template_kwargs
            kwargs["extra_body"] = extra_body
            return super().openai_chat_completions_create(
                model, messages, **kwargs
            )

    return GeneralE2ENoThink


GeneralE2ENoThink = _make_cls()
