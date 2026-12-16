"""Explicit, fixed-destination AI adapters for the teaching dashboard."""
from pathlib import Path
import os
import re
import time

ROOT = Path(__file__).resolve().parents[1]
# Never infer the provider from a key or reuse a different provider's credential.
PROVIDERS = {
    "nvidia": ("https://integrate.api.nvidia.com/v1/chat/completions", "qwen/qwen4-35b-a3b",
               "nvida api.txt", {"chat_template_kwargs": {"enable_thinking": False}}),
    "deepseek": ("https://api.deepseek.com/chat/completions", "deepseek-flash",
                 "deepseek api.txt", {"reasoning": {"effort": "none"}}),
}


def configuration(provider):
    url, default, filename, options = PROVIDERS[provider]
    prefix = "FLOWTRACE_" + provider.upper()
    model = os.getenv(prefix + "_MODEL", default)
    if not re.fullmatch(r"[a-zA-Z0-9./_-]{1,100}", model) or model.startswith(("nvapi-", "sk-")):
        raise ValueError("Invalid model")
    path = Path(os.getenv(prefix + "_KEY_FILE", ROOT.parent / filename))
    return url, model, path, options if model == default else {}


def available():
    result = {}
    for name in PROVIDERS:
        try:
            _, model, path, _ = configuration(name)
            result[name] = {"model": model, "ready": path.is_file() and path.stat().st_size > 0}
        except (OSError, ValueError):
            result[name] = {"model": "配置无效", "ready": False}
    return result


class ServiceError(Exception):
    pass


class LiveClient:
    """Matches the existing project's tool loop. Never writes prompts, headers or responses."""
    def __init__(self, provider):
        self.url, self.model, path, self.options = configuration(provider)
        self._token = path.read_text(encoding="utf-8-sig").strip()
        if not self._token or not self._token.isascii() or any(c.isspace() for c in self._token):
            raise ServiceError("请检查模型密钥文件格式")
        self.total_calls = self.json_retries = self.tokens = 0

    def get_usage_summary(self):
        return {"calls": self.total_calls, "total_tokens": self.tokens, "json_retries": self.json_retries}

    def chat(self, messages, tools=None, tool_choice=None, max_tokens=2048, tag="chat", **kwargs):
        import requests
        from src.control_plane.llm_client import LLMCallResult

        if self.total_calls >= 32:
            raise ServiceError("已达到本轮调用上限")
        payload = {"model": self.model, "messages": messages, "temperature": 0,
                   "stream": False, "max_tokens": max_tokens, **self.options}
        if tools:
            payload.update(tools=tools, tool_choice=tool_choice or "auto")
        for attempt in range(2):
            start = time.monotonic()
            try:
                resp = requests.post(self.url, headers={"Authorization": "Bearer " + self._token},
                                     json=payload, timeout=(8, 60), allow_redirects=False)
                if resp.status_code == 200:
                    data = resp.json()
                    choice = data["choices"][0]
                    msg = choice["message"]
                    if self._token in str(msg):
                        raise ServiceError("服务返回异常，已终止")
                    usage = data.get("usage") or {}
                    self.total_calls += 1
                    self.tokens += int(usage.get("total_tokens") or 0)
                    return LLMCallResult(content=msg.get("content") or "", tool_calls=msg.get("tool_calls") or [],
                        finish_reason=choice.get("finish_reason", ""), total_tokens=int(usage.get("total_tokens") or 0),
                        latency_s=time.monotonic()-start, model=self.model)
                if resp.status_code not in (429, 500, 502, 503, 504) or attempt:
                    raise ServiceError(f"模型服务返回 HTTP {resp.status_code}，请检查密钥、配额与模型配置")
            except (requests.RequestException, ValueError, KeyError, IndexError):
                if attempt:
                    raise ServiceError("模型连接超时或返回格式异常，请检查网络后重试") from None
            time.sleep(1.5)
