#!/usr/bin/env python3
from __future__ import annotations
"""
统一 LLM 调用层 —— 优先 Kimi（Moonshot），失败自动回退 DeepSeek。

设计目标：
- 单一入口 chat(system, user)，其它脚本无需关心用的是哪家。
- 双保险：任一 provider 缺 key / 超时 / 非 200 / 返回体异常，都自动尝试下一家。
- 零 pip 依赖，仅标准库（沿用仓库既有 urllib 写法）。

用法：
    from llm_client import chat
    text = chat("你是助手", "说一句你好")

    # 也可命令行自测：
    python llm_client.py "说一句你好"

环境变量：
    KIMI_API_KEY        Kimi/Moonshot 密钥（优先）
    DEEPSEEK_API_KEY    DeepSeek 密钥（回退）
    KIMI_MODEL          可选，默认 moonshot-v1-32k
    DEEPSEEK_MODEL      可选，默认 deepseek-chat
"""

import json
import os
import sys
import urllib.error
import urllib.request

# ── Provider 配置（按优先级排序）─────────────────────────────
# 均为 OpenAI 兼容的 /chat/completions 接口。
PROVIDERS = [
    {
        "name": "kimi",
        "env": "KIMI_API_KEY",
        "url": "https://api.moonshot.cn/v1/chat/completions",
        "model_env": "KIMI_MODEL",
        "model_default": "moonshot-v1-32k",
    },
    {
        "name": "deepseek",
        "env": "DEEPSEEK_API_KEY",
        "url": "https://api.deepseek.com/v1/chat/completions",
        "model_env": "DEEPSEEK_MODEL",
        "model_default": "deepseek-chat",
    },
]


def _log(msg: str) -> None:
    print(msg, file=sys.stderr)


def _call_one(provider: dict, api_key: str, system: str, user: str,
              temperature: float, max_tokens: int, timeout: int,
              response_format: dict | None) -> str:
    """调用单个 provider，成功返回文本，否则抛异常。"""
    model = os.environ.get(provider["model_env"], provider["model_default"])
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if response_format is not None:
        body["response_format"] = response_format
    payload = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        provider["url"], data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read())
    content = data["choices"][0]["message"]["content"].strip()
    if not content:
        raise ValueError("返回内容为空")
    return content


def chat(system: str, user: str, *, temperature: float = 0.4,
         max_tokens: int = 4096, timeout: int = 180,
         response_format: dict | None = None) -> str:
    """按优先级依次尝试各 provider，返回首个成功的文本。全失败则抛 RuntimeError。"""
    errors = []
    for provider in PROVIDERS:
        name = provider["name"]
        api_key = os.environ.get(provider["env"])
        if not api_key:
            errors.append(f"{name}: 未配置 {provider['env']}")
            continue
        try:
            text = _call_one(provider, api_key, system, user,
                             temperature, max_tokens, timeout, response_format)
            _log(f"  🧩 LLM 命中: {name}")
            return text
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode("utf-8", "ignore")[:200]
            except Exception:
                pass
            errors.append(f"{name}: HTTP {e.code} {body}")
            _log(f"  ⚠️  {name} 调用失败 (HTTP {e.code})，尝试回退...")
        except Exception as e:
            errors.append(f"{name}: {type(e).__name__} {e}")
            _log(f"  ⚠️  {name} 调用失败 ({type(e).__name__})，尝试回退...")

    raise RuntimeError("所有 LLM provider 均失败：\n  - " + "\n  - ".join(errors))


def _main() -> None:
    if len(sys.argv) < 2:
        print("用法: python llm_client.py '你的问题'", file=sys.stderr)
        sys.exit(1)
    user = sys.argv[1]
    system = sys.argv[2] if len(sys.argv) > 2 else "你是一个乐于助人的助手，用中文简洁回答。"
    print(chat(system, user))


if __name__ == "__main__":
    _main()
