"""Optional, bounded OpenAI requests. Callers always have a rules fallback."""
import json
from typing import Any

import httpx

from app.config import Settings

FALLBACK_WARNING = "The language model was unavailable. This turn continued in rules mode."


class ModelUnavailable(Exception):
    """Provider failure or response that cannot be consumed safely."""


class LanguageModel:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.enabled = bool(settings.openai_key)

    def json_object(self, instruction: str, payload: dict) -> dict[str, Any]:
        try:
            response = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {self.settings.openai_key}"},
                json={
                    "model": self.settings.openai_model,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": instruction},
                        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
                    ],
                },
                timeout=8.0,
            )
            response.raise_for_status()
            output = json.loads(response.json()["choices"][0]["message"]["content"])
            if not isinstance(output, dict):
                raise ValueError("Expected a JSON object")
            return output
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            raise ModelUnavailable from exc
