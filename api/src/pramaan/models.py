"""Calls to language models, behind one small interface so that a provider can be swapped."""

from collections.abc import Sequence
from datetime import UTC, datetime, time, timedelta
from typing import Any, Protocol

import httpx

from pramaan.law import Model

TIMEOUT_SECONDS = 40.0


class Reply(Model):
    text: str
    model: str


class ModelUnavailable(Exception):
    """The provider failed. Another one may work."""


class OutOfQuota(ModelUnavailable):
    """The provider's free allowance is used up until ``returns_at``."""

    def __init__(self, returns_at: datetime) -> None:
        super().__init__(f"Out of quota until {returns_at:%Y-%m-%d %H:%M} UTC.")
        self.returns_at = returns_at


class ChatModel(Protocol):
    def complete(self, system: str, user: str, schema: dict[str, Any]) -> Reply:
        """Asks for JSON that fits ``schema``. The caller still has to check what comes back."""
        ...


def _returns_at(response: httpx.Response, now: datetime) -> datetime:
    """When to try again: what the provider says, or else midnight UTC, when free quotas reset."""
    try:
        return now + timedelta(seconds=float(response.headers["retry-after"]))
    except (KeyError, ValueError):
        return datetime.combine(now.date() + timedelta(days=1), time(), UTC)


class OpenAICompatible:
    """Any provider with an OpenAI-style chat endpoint, such as Cloudflare or Groq."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        *,
        enforces_schema: bool,
        thinks: bool = True,
        client: httpx.Client | None = None,
    ) -> None:
        self._url = f"{base_url}/chat/completions"
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._model = model
        self._enforces_schema = enforces_schema
        self._thinks = thinks
        self._client = client or httpx.Client(timeout=TIMEOUT_SECONDS)

    def complete(self, system: str, user: str, schema: dict[str, Any]) -> Reply:
        body: dict[str, Any] = {
            "model": self._model,
            "temperature": 0,
            "max_tokens": 2000,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if self._enforces_schema:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "answer", "strict": True, "schema": schema},
            }
        if not self._thinks:
            body["chat_template_kwargs"] = {"enable_thinking": False}
        try:
            response = self._client.post(self._url, headers=self._headers, json=body)
            if response.status_code == httpx.codes.TOO_MANY_REQUESTS:
                raise OutOfQuota(_returns_at(response, datetime.now(UTC)))
            response.raise_for_status()
            text = response.json()["choices"][0]["message"]["content"]
        except (httpx.HTTPError, ValueError, LookupError, TypeError) as error:
            # The message is left out of what visitors see, but never holds the key either way.
            raise ModelUnavailable(f"{self._model}: {type(error).__name__}") from error
        if not isinstance(text, str) or not text.strip():
            raise ModelUnavailable(f"{self._model}: empty reply")
        return Reply(text=text, model=self._model)


class FirstAvailable:
    """Tries each model in turn. Out of quota only when every one of them is."""

    def __init__(self, models: Sequence[ChatModel]) -> None:
        self._models = models

    def complete(self, system: str, user: str, schema: dict[str, Any]) -> Reply:
        errors: list[ModelUnavailable] = []
        for model in self._models:
            try:
                return model.complete(system, user, schema)
            except ModelUnavailable as error:
                errors.append(error)
        waits = [error.returns_at for error in errors if isinstance(error, OutOfQuota)]
        if waits and len(waits) == len(errors):
            raise OutOfQuota(min(waits))
        raise ModelUnavailable("; ".join(str(error) for error in errors))
