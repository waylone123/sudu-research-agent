"""Optional Gemini or OpenAI requests with a rules fallback."""
import json
import re
from typing import Any

import httpx

from app.config import Settings

FALLBACK_WARNING = "The language model was unavailable. This turn continued in rules mode."


class ModelUnavailable(Exception):
    """Provider failure or response that cannot be consumed safely."""


class LanguageModel:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.enabled = settings.mode == "llm"

    def json_object(self, instruction: str, payload: dict) -> dict[str, Any]:
        try:
            prompt = json.dumps(payload, ensure_ascii=False)
            if self.settings.gemini_key:
                content = self._gemini_text(instruction, prompt)
            elif self.settings.openai_key:
                content = self._openai_text(instruction, prompt)
            else:
                raise ModelUnavailable("No language model is configured.")
            output = json.loads(content)
            if not isinstance(output, dict):
                raise ValueError("Expected a JSON object")
            return output
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            raise ModelUnavailable from exc

    def _gemini_text(self, instruction: str, prompt: str) -> str:
        model = self.settings.gemini_model.removeprefix("models/")
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", model):
            raise ValueError("Invalid Gemini model identifier")
        response = httpx.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": self.settings.gemini_key},
            json={
                "systemInstruction": {"parts": [{"text": instruction}]},
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json"},
            },
            timeout=8.0,
        )
        response.raise_for_status()
        parts = response.json()["candidates"][0]["content"]["parts"]
        # Gemini can return thinking parts alongside the actual structured answer.
        return "".join(
            part["text"]
            for part in parts
            if isinstance(part, dict) and not part.get("thought") and isinstance(part.get("text"), str)
        )

    def _openai_text(self, instruction: str, prompt: str) -> str:
        response = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {self.settings.openai_key}"},
            json={
                "model": self.settings.openai_model,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": instruction},
                    {"role": "user", "content": prompt},
                ],
            },
            timeout=8.0,
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]
