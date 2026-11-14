"""Read the available translation endpoints (NVIDIA + Cloudflare Workers AI).

The user keeps their API tokens and account ids in ``.env``. Each Cloudflare
Workers AI account is a separate OpenAI-compatible endpoint with its own free
10,000-neuron/day budget, so the pipeline can fan batches out across all of
them in parallel (plus NVIDIA, which has a requests/min limit instead).
"""

from __future__ import annotations

import os
from pathlib import Path

CLOUDFLARE_BASE = "https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1"

# Model used on every Cloudflare account. llama-3.3-70b-fast is the best
# quality/neuron/latency tradeoff measured so far (~5s and ~65 neurons per
# 8-item batch, versus ~35s on NVIDIA's deepseek-v4-flash).
CLOUDFLARE_MODEL = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"


def load_env_file(path=None) -> dict[str, str]:
    path = Path(path) if path else Path(__file__).resolve().parent.parent / ".env"
    env: dict[str, str] = {}
    if not path.is_file():
        return env
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip().strip('"').strip("'")
    return env


def default_endpoints(env=None) -> list[dict]:
    """Build endpoint configs from .env, with OS env taking precedence."""
    merged = load_env_file()
    merged.update({k: v for k, v in os.environ.items() if v})
    if env:
        merged.update(env)

    endpoints = []

    if merged.get("NVIDIA_API"):
        endpoints.append(
            {
                "name": "nvidia",
                "base": "https://integrate.api.nvidia.com/v1",
                "key": merged["NVIDIA_API"],
                "model": merged.get("NVIDIA_MODEL", "deepseek-ai/deepseek-v4-flash-0731"),
                "rate": float(merged.get("NVIDIA_RATE", "20")),
            }
        )

    for index in range(1, 5):
        suffix = "" if index == 1 else f"_{index}"
        token = merged.get(f"WORKERS_AI{suffix}")
        account = merged.get(f"ACCOUNT_ID{suffix}")
        if not token or not account:
            continue
        endpoints.append(
            {
                "name": f"cf{index}",
                "base": CLOUDFLARE_BASE.format(account=account),
                "key": token,
                "model": merged.get(f"WORKERS_AI_MODEL{suffix}", CLOUDFLARE_MODEL),
                "rate": float(merged.get(f"WORKERS_AI_RATE{suffix}", "60")),
            }
        )

    return endpoints
