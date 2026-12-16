# -*- coding: utf-8 -*-
"""Optional OpenAI-compatible chat client for the naming assistant.

Works with any provider exposing ``/chat/completions``:

* cloud APIs (DeepSeek, OpenAI, SiliconFlow, ...): user pastes base_url + model + key
* local models (Ollama, LM Studio, llama.cpp server): base_url such as
  ``http://localhost:11434/v1``; no key needed

Only file / folder **names** are sent (never pixels or file contents).  The
whole module is standard library only; no third-party dependency is added, so
the packaged app size does not change.  Requests are only made when the user
enables the AI fallback explicitly.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional


class AIError(RuntimeError):
    """Raised when the AI backend cannot be reached or returns unusable text."""


DEFAULTS: Dict[str, Any] = {
    "base_url": "https://api.deepseek.com/v1",
    "model": "deepseek-chat",
    "api_key": "",
    "timeout": 60,
}

_LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1", "0.0.0.0")


# --------------------------------------------------------------------------- config
def config_path() -> str:
    """Store the AI settings per user; ``LABTOOLBOX_AI_CONFIG`` overrides it."""
    env = os.environ.get("LABTOOLBOX_AI_CONFIG", "").strip()
    if env:
        return env
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "LabToolbox", "ai.json")
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~"), "Library", "Application Support",
                            "LabToolbox", "ai.json")
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "LabToolbox", "ai.json")


def load_ai_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Defaults <- config file <- environment variables."""
    cfg = dict(DEFAULTS)
    p = path or config_path()
    if os.path.isfile(p):
        try:
            with open(p, encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                for k in DEFAULTS:
                    if k in data and data[k] is not None:
                        cfg[k] = data[k]
        except (OSError, ValueError):
            pass
    env_map = {
        "base_url": "LABTOOLBOX_AI_BASE_URL",
        "model": "LABTOOLBOX_AI_MODEL",
        "api_key": "LABTOOLBOX_AI_API_KEY",
    }
    for k, env in env_map.items():
        v = os.environ.get(env, "").strip()
        if v:
            cfg[k] = v
    try:
        cfg["timeout"] = int(cfg.get("timeout") or DEFAULTS["timeout"])
    except (TypeError, ValueError):
        cfg["timeout"] = DEFAULTS["timeout"]
    return cfg


def save_ai_config(cfg: Dict[str, Any], path: Optional[str] = None) -> str:
    """Write the AI settings; the API key is stored only on this computer."""
    p = path or config_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    out = {k: cfg.get(k, DEFAULTS[k]) for k in DEFAULTS}
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
    return p


def is_configured(cfg: Dict[str, Any]) -> bool:
    base = str(cfg.get("base_url") or "").strip()
    model = str(cfg.get("model") or "").strip()
    if not base or not model:
        return False
    if is_local_url(base):
        return True
    return bool(str(cfg.get("api_key") or "").strip())


def is_local_url(url: str) -> bool:
    m = re.match(r"^https?://([^/]+)", url.strip(), re.I)
    if not m:
        return False
    host = m.group(1).split(":")[0].lower()
    return host in _LOCAL_HOSTS


def endpoint(base_url: str) -> str:
    """Build the chat-completions URL from the base URL the user typed."""
    base = str(base_url).strip().rstrip("/")
    if not base:
        raise AIError("未填写 API base URL")
    if not re.match(r"^https?://", base, re.I):
        raise AIError("base URL 必须以 http:// 或 https:// 开头")
    if base.endswith("/chat/completions"):
        return base
    if base.endswith("/v1"):
        return base + "/chat/completions"
    if re.search(r"/v\d+$", base):
        return base + "/chat/completions"
    return base + "/v1/chat/completions"


# --------------------------------------------------------------------------- HTTP
def _post_json(url: str, payload: Dict[str, Any], api_key: str, timeout: int) -> Dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:  # 4xx / 5xx with body
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
        except Exception:  # noqa: BLE001
            pass
        raise AIError(f"HTTP {exc.code}: {detail or exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise AIError(f"无法连接 API: {exc.reason}") from exc
    except TimeoutError as exc:
        raise AIError("API 请求超时") from exc
    try:
        return json.loads(body)
    except ValueError as exc:
        raise AIError(f"API 返回不是 JSON: {body[:200]}") from exc


def _extract_message(obj: Dict[str, Any]) -> str:
    try:
        msg = obj["choices"][0]["message"]
        content = msg.get("content")
        if isinstance(content, list):  # some providers return content parts
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        if content is None:
            content = msg.get("reasoning_content") or ""
        return str(content)
    except (KeyError, IndexError, TypeError) as exc:
        raise AIError(f"API 响应格式异常: {str(obj)[:200]}") from exc


def chat(cfg: Dict[str, Any], messages: List[Dict[str, str]],
         max_tokens: int = 1500, temperature: float = 0.0) -> str:
    """One chat-completions call; returns the assistant text."""
    url = endpoint(str(cfg.get("base_url") or ""))
    payload = {
        "model": str(cfg.get("model") or ""),
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    obj = _post_json(url, payload, str(cfg.get("api_key") or ""),
                     int(cfg.get("timeout") or 60))
    return _extract_message(obj)


_JSON_FENCE = re.compile(r"^```[a-zA-Z]*\s*|\s*```$")


def parse_json_text(text: str) -> Any:
    """Extract a JSON value from model text (code fences tolerated)."""
    t = text.strip()
    t = _JSON_FENCE.sub("", t).strip()
    try:
        return json.loads(t)
    except ValueError:
        pass
    # fall back to the outermost array / object in the text
    for op, cl in (("[", "]"), ("{", "}")):
        i, j = t.find(op), t.rfind(cl)
        if i != -1 and j != -1 and j > i:
            try:
                return json.loads(t[i:j + 1])
            except ValueError:
                continue
    raise AIError(f"模型输出不是 JSON: {t[:160]}")


def test_connection(cfg: Dict[str, Any]) -> str:
    """Send a tiny request; returns the model reply (for the GUI test button)."""
    text = chat(cfg, [
        {"role": "system", "content": "Reply with JSON only."},
        {"role": "user", "content": 'Return {"ok": true, "msg": "pong"} as JSON.'},
    ], max_tokens=60)
    obj = parse_json_text(text)
    if isinstance(obj, dict) and obj.get("ok"):
        return f"OK · model={cfg.get('model')} · {obj.get('msg', '')}"
    return f"已连通, 但回复不是预期 JSON: {str(text)[:80]}"
