"""M3 · 执行层受控故障注入 agent（隔离扩展，不改上游）。"""

import os
import subprocess
import json
from datetime import datetime
from urllib import request as _urlreq

DEFAULT_CONTAINER = "mobile_world_env_0"
DEFAULT_DEVICE = "emulator-5554"


def _log(msg: str):
    path = os.getenv("M3_INJECT_LOG", "")
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(f"{datetime.now().isoformat(timespec='seconds')} {msg}\n")
    except Exception:
        pass


def _docker(cmd_list, timeout=60):
    full = ["docker", "exec", DEFAULT_CONTAINER, "adb", "-s", DEFAULT_DEVICE] + cmd_list
    try:
        r = subprocess.run(full, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or "").strip()[:300], (r.stderr or "").strip()[:300]
    except Exception as e:
        return -1, "", repr(e)


def _inject(kind: str):
    """执行一次注入，返回 (ok, detail)。"""
    if kind == "network":
        rc, out, err = _docker(["shell", "cmd", "connectivity", "airplane-mode", "enable"])
        return rc == 0, f"airplane-mode enable rc={rc} {err[:120]}"
    if kind == "app_kill":
        pkg = os.getenv("M3_KILL_PKG", "com.android.settings")
        rc, out, err = _docker(["shell", "am", "force-stop", pkg])
        return rc == 0, f"force-stop {pkg} rc={rc} {err[:120]}"
    if kind == "sms":
        sender = os.getenv("M3_SMS_SENDER", "10086")
        msg = os.getenv("M3_SMS_TEXT", "M3 fault injection: external message")
        body = json.dumps({"device": DEFAULT_DEVICE, "sender": sender, "message": msg}).encode()
        req = _urlreq.Request("http://localhost:6800/sms", data=body,
                              headers={"Content-Type": "application/json"}, method="POST")
        try:
            with _urlreq.urlopen(req, timeout=30) as resp:
                return resp.status == 200, f"sms http {resp.status}"
        except Exception as e:
            return False, f"sms error {e!r}"
    return False, f"unknown kind {kind}"


def _restore(kind: str):
    """恢复故障（断网必须恢复）。"""
    if kind == "network":
        _docker(["shell", "cmd", "connectivity", "airplane-mode", "disable"])
    # app_kill / sms 无需恢复


def _make_cls():
    from mobile_world.agents.implementations.general_e2e_agent import GeneralE2EAgentMCP as _Parent

    class GeneralE2ENoThinkInject(_Parent):
        """按 M3_INJECT_STEP 在两次 action 之间注入一次故障。"""

        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            self._injected = False
            self._restored = False
            self._inject_step = int(os.getenv("M3_INJECT_STEP", "0") or 0)
            self._inject_kind = os.getenv("M3_INJECT_KIND", "")
            self._static_steps = 0

        def predict(self, observation):
            if self._inject_step > 0 and not self._injected and self._inject_kind:
                n = len(getattr(self, "history_images", [])) + 1
                if n == self._inject_step:
                    ok, detail = _inject(self._inject_kind)
                    self._injected = True
                    _log(f"INJECT kind={self._inject_kind} step={n} ok={ok} detail={detail}")
            return super().predict(observation)

        def done(self, *a, **kw):
            if self._injected and not self._restored:
                _restore(self._inject_kind)
                self._restored = True
                _log(f"RESTORE kind={self._inject_kind}")
            return super().done(*a, **kw)

    return GeneralE2ENoThinkInject


GeneralE2ENoThinkInject = _make_cls()
