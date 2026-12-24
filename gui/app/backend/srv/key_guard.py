"""Refuse to start with an empty or placeholder API key (the .env.example value)."""
from __future__ import annotations

import os

PLACEHOLDER_PREFIX = "change-me"
_KEY_VARS = ("RYUREX_API_KEYS", "ENGINE_INTERNAL_API_KEY")


def _tokens(raw: str) -> list[str]:
    out = []
    for token in raw.split(","):
        token = token.strip()
        if not token:
            continue
        if ":" in token:
            token = token.split(":", 1)[1].strip()
        out.append(token)
    return out


def placeholder_key_problems(env=None) -> list[str]:
    """Problems with the configured keys. Only checked when RYUREX_API_KEYS is set (self-hosted .env)."""
    env = os.environ if env is None else env
    raw = str(env.get("RYUREX_API_KEYS", "") or "")
    if not raw.strip():
        return []
    problems = []
    for var in _KEY_VARS:
        value = str(env.get(var, "") or "")
        tokens = _tokens(value)
        if var == "RYUREX_API_KEYS" and not tokens:
            problems.append(f"{var} is empty")
        for tok in tokens:
            if tok.lower().startswith(PLACEHOLDER_PREFIX):
                problems.append(f"{var} still has the placeholder value")
                break
    return problems


def require_real_api_keys(env=None) -> None:
    problems = placeholder_key_problems(env)
    if problems:
        raise RuntimeError(
            "Refusing to start: " + "; ".join(problems) + ". Set RYUREX_API_KEYS and ENGINE_INTERNAL_API_KEY in .env "
            "to the same long random value of your own (not 'change-me...')."
        )
