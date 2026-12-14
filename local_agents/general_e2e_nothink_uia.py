"""Local extension: general_e2e_nothink + 每步 UI 树落盘（M5）。

用途
----
`traj_logs` 默认每步只存截图与动作，不存 UI 树。8.10 的定位类错误判定
需要「点到的元素」而不只是「点到的坐标」，因此这里在每步 predict 之前
额外拉取 uiautomator 层级并落盘：默认写到 `/tmp/mw_xml/<episode>__<goal>/<step>.xml`
（`MW_XML_ROOT` 可覆盖根目录）。该目录在 /tmp，跑完须归档回仓库。

为什么不改 upstream
-------------------
MobileWorld 的 agent 加载器会实例化模块里所有 BaseAgent 子类并取第一个，
所以父类必须在函数内局部导入，模块作用域只能暴露一个子类。

依赖
----
后端 `GET /xml` 端点（`src/mobile_world/core/server.py`），
参数 `device=emulator-5554&mode=uia&return_content=true`。
该端点会把 xml 落在容器侧 artifacts 目录并返回内容；这里再写一份到
任务目录，便于与 traj.json 对齐。

失败处理
--------
UI dump 是**附加观测**，失败不得中断任务。单步最多重试 2 次，
仍失败则写 `<step>.ERROR.txt` 并继续，不改变 Agent 的动作。
"""

import json
import os
from datetime import datetime


def _make_cls():
    from mobile_world.agents.implementations.general_e2e_agent import (
        GeneralE2EAgentMCP as _Parent,
    )

    class GeneralE2ENoThinkUIA(_Parent):
        """GeneralE2E + thinking 关闭 + 每步 UI 树落盘。"""

        # 由 runner 在初始化前注入；缺省时按默认端口
        _backend_base = os.getenv("MW_BACKEND_BASE", "http://localhost:6800")
        _device = os.getenv("MW_DEVICE", "emulator-5554")
        _xml_root = os.getenv("MW_XML_ROOT", "")  # 空则回落到 /tmp/mw_xml
        _episode_id = None  # 每次 initialize_hook 重新生成，避免 pass-k 多 run 互相覆盖

        def initialize_hook(self, instruction: str) -> None:
            # 进程内 pass-k 会反复调 initialize；用时间戳区分 episode，
            # 否则同一任务的多 run 会写入同一目录并被去重跳过。
            self._episode_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            super().initialize_hook(instruction)

        def openai_chat_completions_create(self, model, messages, **kwargs):
            extra_body = dict(kwargs.get("extra_body") or {})
            template_kwargs = dict(extra_body.get("chat_template_kwargs") or {})
            template_kwargs["enable_thinking"] = False
            extra_body["chat_template_kwargs"] = template_kwargs
            kwargs["extra_body"] = extra_body
            return super().openai_chat_completions_create(
                model, messages, **kwargs
            )

        # ---- UI 树采集 ----
        def _dump_ui_tree(self, step: int) -> None:
            try:
                import requests
            except Exception:
                return
            root = self._xml_root or "/tmp/mw_xml"
            # 目录 = <root>/<episode_id>__<goal 前缀>，episode_id 保证 pass-k 多 run 不覆盖
            label = f"{self._episode_id or 'ep0'}__{_safe(self.instruction or 'unknown')}"
            goal_dir = os.path.join(root, label)
            os.makedirs(goal_dir, exist_ok=True)
            out = os.path.join(goal_dir, f"{step:03d}.xml")
            last_err = None
            for _ in range(3):
                try:
                    resp = requests.get(
                        f"{self._backend_base}/xml",
                        params={
                            "device": self._device,
                            "mode": "uia",
                            "return_content": "true",
                            "prefix": f"step_{step:03d}_{_ts()}",
                        },
                        timeout=15,
                    )
                    if resp.status_code == 200:
                        content = (resp.json() or {}).get("content") or ""
                        if content.strip():
                            with open(out, "w", encoding="utf-8") as fh:
                                fh.write(content)
                            return
                        last_err = "empty content"
                    else:
                        last_err = f"HTTP {resp.status_code}"
                except Exception as exc:  # noqa: BLE001
                    last_err = repr(exc)
            with open(out + ".ERROR.txt", "w", encoding="utf-8") as fh:
                fh.write(str(last_err))

        def predict(self, observation):
            n = len(getattr(self, "history_images", [])) + 1
            self._dump_ui_tree(n)
            return super().predict(observation)

    return GeneralE2ENoThinkUIA


def _safe(text: str) -> str:
    keep = [c if (c.isalnum() or c in "-_") else "_" for c in text]
    return ("".join(keep))[:60] or "task"


def _ts() -> str:
    return datetime.now().strftime("%H%M%S")


GeneralE2ENoThinkUIA = _make_cls()
