"""One small adapter for every model the firm might allow.

    CREDIT_LEDGER_LLM=offline                     (default) rule-based, no model, no cost
    CREDIT_LEDGER_LLM=ollama:llama3.1             free, local, via Ollama
    CREDIT_LEDGER_LLM=openai:<base_url>|<model>   any OpenAI-compatible endpoint,
                                                  e.g. the firm's approved GenAI gateway
                                                  (key in CREDIT_LEDGER_API_KEY)

If the model can't be reached, the agents fall back to their offline rules and
log it in the trace, so the demo never breaks on stage.
"""
from __future__ import annotations

import json
import os
import urllib.request


class LLM:
    def __init__(self) -> None:
        self.spec = os.getenv("CREDIT_LEDGER_LLM", "offline").strip()
        self.failed = False

    @property
    def mode(self) -> str:
        return "offline" if self.spec == "offline" or self.failed else self.spec.split(":", 1)[0]

    @property
    def label(self) -> str:
        if self.mode == "offline":
            return "Offline rules (no model)"
        if self.mode == "ollama":
            return f"Ollama, {self.spec.split(':', 1)[1]}"
        return "Firm GenAI gateway"

    def json(self, system: str, user: str) -> dict | None:
        """Ask for a JSON object. Returns None in offline mode or on failure."""
        if self.mode == "offline":
            return None
        try:
            kind, rest = self.spec.split(":", 1)
            if kind == "ollama":
                body = {"model": rest, "stream": False, "format": "json",
                        "messages": [{"role": "system", "content": system},
                                     {"role": "user", "content": user}]}
                raw = _post(os.getenv("OLLAMA_URL", "http://localhost:11434") + "/api/chat", body)
                return json.loads(raw["message"]["content"])
            base, model = rest.split("|", 1)
            body = {"model": model, "response_format": {"type": "json_object"},
                    "messages": [{"role": "system", "content": system},
                                 {"role": "user", "content": user}]}
            raw = _post(base.rstrip("/") + "/chat/completions", body,
                        {"Authorization": f"Bearer {os.getenv('CREDIT_LEDGER_API_KEY', '')}"})
            return json.loads(raw["choices"][0]["message"]["content"])
        except Exception:  # noqa: BLE001 - any failure means: use the rules
            self.failed = True
            return None


def _post(url: str, body: dict, headers: dict | None = None) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())
