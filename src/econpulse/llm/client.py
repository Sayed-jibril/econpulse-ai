from __future__ import annotations

import logging

import requests

from econpulse.config import get_settings

logger = logging.getLogger(__name__)


class FreeLLMRouter:
    """Routes prompts across free LLM tiers (Cerebras -> Gemini -> Groq -> Ollama)."""

    def __init__(self) -> None:
        self.settings = get_settings()

    def available_providers(self) -> list[str]:
        providers: list[str] = []
        if self.settings.cerebras_api_key:
            providers.append("cerebras")
        if self.settings.gemini_api_key:
            providers.append("gemini")
        if self.settings.groq_api_key:
            providers.append("groq")
        if self._ollama_available():
            providers.append("ollama")
        return providers

    def _ollama_available(self) -> bool:
        try:
            resp = requests.get(f"{self.settings.ollama_base_url}/api/tags", timeout=1.5)
            if resp.status_code != 200:
                return False
            models = [m.get("name", "") for m in resp.json().get("models", [])]
            return any(self.settings.ollama_model in name for name in models)
        except Exception:
            return False

    def complete(
        self, system_prompt: str, user_prompt: str, json_mode: bool = False
    ) -> tuple[str, str]:
        """Return (response_text, provider_name). Raises RuntimeError if all configured providers fail."""
        errors: list[str] = []

        if self.settings.cerebras_api_key:
            try:
                return self._call_openai_compat(
                    url="https://api.cerebras.ai/v1/chat/completions",
                    api_key=self.settings.cerebras_api_key,
                    model="llama-3.3-70b",
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    json_mode=json_mode,
                ), "cerebras"
            except Exception as exc:
                errors.append(f"cerebras: {exc}")

        if self.settings.gemini_api_key:
            try:
                return self._call_gemini(system_prompt, user_prompt, json_mode=json_mode), "gemini"
            except Exception as exc:
                errors.append(f"gemini: {exc}")

        if self.settings.groq_api_key:
            try:
                return self._call_openai_compat(
                    url="https://api.groq.com/openai/v1/chat/completions",
                    api_key=self.settings.groq_api_key,
                    model="llama-3.1-8b-instant",
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    json_mode=json_mode,
                ), "groq"
            except Exception as exc:
                errors.append(f"groq: {exc}")

        if self._ollama_available():
            try:
                return self._call_ollama(system_prompt, user_prompt, json_mode=json_mode), "ollama"
            except Exception as exc:
                errors.append(f"ollama: {exc}")

        raise RuntimeError("No free LLM provider succeeded: " + "; ".join(errors))

    @staticmethod
    def _call_openai_compat(
        url: str,
        api_key: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        json_mode: bool,
    ) -> str:
        payload: dict = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.1,
            "max_tokens": 1800,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        resp = requests.post(
            url,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]

    def _call_gemini(self, system_prompt: str, user_prompt: str, json_mode: bool) -> str:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"gemini-2.5-flash:generateContent?key={self.settings.gemini_api_key}"
        )
        gen_cfg: dict = {"temperature": 0.1, "maxOutputTokens": 2048}
        if json_mode:
            gen_cfg["responseMimeType"] = "application/json"
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"parts": [{"text": user_prompt}]}],
            "generationConfig": gen_cfg,
        }
        resp = requests.post(url, json=payload, timeout=30)
        resp.raise_for_status()
        return resp.json()["candidates"][0]["content"]["parts"][0]["text"]

    def _call_ollama(self, system_prompt: str, user_prompt: str, json_mode: bool) -> str:
        payload: dict = {
            "model": self.settings.ollama_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
        }
        if json_mode:
            payload["format"] = "json"
        resp = requests.post(f"{self.settings.ollama_base_url}/api/chat", json=payload, timeout=45)
        resp.raise_for_status()
        return resp.json()["message"]["content"]
