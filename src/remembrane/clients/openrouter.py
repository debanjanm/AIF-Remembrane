"""OpenRouter client for LLM completions and embeddings.

OpenRouter exposes an OpenAI-compatible API, routing requests to any
upstream model (Claude, GPT-4, Llama, etc.) with a single API key.

Retries on 429 / 5xx with exponential backoff (up to MAX_RETRIES attempts).
"""
from __future__ import annotations

import asyncio
import json
import structlog
from typing import Any, AsyncIterator, Optional

import httpx

from remembrane.config.settings import Settings

logger = structlog.get_logger(__name__)

MAX_RETRIES = 3
_RETRY_STATUSES = {429, 500, 502, 503, 504}


class OpenRouterError(Exception):
    pass


class RateLimitError(OpenRouterError):
    """Raised when the API returns 429 after all retries are exhausted."""
    pass


async def _backoff(attempt: int, response: Optional[httpx.Response] = None) -> None:
    """Exponential backoff, honouring Retry-After if the server provides it."""
    retry_after = None
    if response is not None:
        ra = response.headers.get("retry-after")
        if ra and ra.isdigit():
            retry_after = int(ra)

    wait = retry_after if retry_after else (2 ** attempt)  # 1s, 2s, 4s …
    logger.warning("Rate limited, retrying", attempt=attempt + 1, wait_seconds=wait)
    await asyncio.sleep(wait)


class OpenRouterClient:
    """Async HTTP client for OpenRouter (completions + embeddings)."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._base_url = settings.openrouter_base_url.rstrip("/")

        api_key = settings.openrouter_api_key.strip()
        if not api_key:
            raise OpenRouterError(
                "OPENROUTER_API_KEY is not set. "
                "Add it to your .env file: OPENROUTER_API_KEY=sk-or-v1-..."
            )

        self._headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/AIF-Remembrane",
            "X-Title": "AIF-Remembrane",
        }
        self._client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self) -> "OpenRouterClient":
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            headers=self._headers,
            timeout=httpx.Timeout(60.0, connect=10.0),
        )
        return self

    async def __aexit__(self, *args: Any) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            raise RuntimeError("OpenRouterClient must be used as an async context manager.")
        return self._client

    # ── Completions ────────────────────────────────────────────────────────────

    async def complete(
        self,
        messages: list[dict],
        model: Optional[str] = None,
        response_format: Optional[dict] = None,
        temperature: float = 0.1,
        max_tokens: int = 4096,
    ) -> str:
        """Send a chat completion request and return the response text."""
        payload: dict[str, Any] = {
            "model": model or self._settings.llm_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if response_format:
            payload["response_format"] = response_format

        client = self._get_client()
        last_exc: Exception = RuntimeError("No attempts made")

        for attempt in range(MAX_RETRIES):
            try:
                resp = await client.post("/chat/completions", json=payload)
                if resp.status_code in _RETRY_STATUSES:
                    last_exc = OpenRouterError(
                        f"LLM request failed [{resp.status_code}]: {resp.text[:200]}"
                    )
                    if resp.status_code == 429:
                        if attempt < MAX_RETRIES - 1:
                            await _backoff(attempt, resp)
                            continue
                        raise RateLimitError(
                            f"Rate limit hit after {MAX_RETRIES} retries. "
                            "Try a different model or wait before retrying."
                        )
                    if attempt < MAX_RETRIES - 1:
                        await _backoff(attempt)
                        continue
                    raise last_exc
                resp.raise_for_status()
                data = resp.json()

                # Soft-error guard: OpenRouter may return 200 with error body
                if "error" in data and "choices" not in data:
                    err_info = data["error"]
                    err_code = int(err_info.get("code", 0))
                    err_msg = err_info.get("message", str(err_info))
                    logger.warning(
                        "LLM soft error (200 with error body)",
                        code=err_code,
                        message=err_msg,
                        attempt=attempt + 1,
                    )
                    is_retryable = err_code in (429, 500, 502, 503, 504) or \
                                   "rate" in err_msg.lower()
                    if is_retryable and attempt < MAX_RETRIES - 1:
                        await _backoff(attempt)
                        continue
                    if err_code == 429 or "rate" in err_msg.lower():
                        raise RateLimitError(
                            f"LLM rate-limited (soft 429): {err_msg}"
                        )
                    raise OpenRouterError(
                        f"LLM API soft error [{err_code}]: {err_msg}"
                    )

                return data["choices"][0]["message"]["content"]
            except (RateLimitError, OpenRouterError):
                raise
            except httpx.HTTPStatusError as e:
                raise OpenRouterError(
                    f"LLM request failed [{e.response.status_code}]: {e.response.text[:200]}"
                ) from e
            except KeyError as e:
                raise OpenRouterError(
                    f"LLM response missing expected field {e}. "
                    f"Body: {resp.text[:400]}"
                ) from e

        raise last_exc

    async def complete_json(
        self,
        messages: list[dict],
        model: Optional[str] = None,
        temperature: float = 0.1,
    ) -> Any:
        """Request JSON output from the LLM and parse it."""
        text = await self.complete(
            messages=messages,
            model=model,
            response_format={"type": "json_object"},
            temperature=temperature,
        )
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # Some models wrap JSON in markdown fences — strip them
            cleaned = text.strip().removeprefix("```json").removesuffix("```").strip()
            return json.loads(cleaned)

    async def stream_complete(
        self,
        messages: list[dict],
        model: Optional[str] = None,
        temperature: float = 0.7,
    ) -> AsyncIterator[str]:
        """Stream a chat completion, yielding text chunks as they arrive.

        Converts HTTP errors into OpenRouterError so the caller can handle
        them cleanly instead of crashing the ASGI response stream.
        """
        payload: dict[str, Any] = {
            "model": model or self._settings.llm_model,
            "messages": messages,
            "temperature": temperature,
            "stream": True,
        }
        client = self._get_client()
        try:
            async with client.stream("POST", "/chat/completions", json=payload) as resp:
                if resp.status_code == 429:
                    raise RateLimitError(
                        f"Rate limited (429). Try again in a moment or switch to a paid model. "
                        f"Response: {(await resp.aread()).decode()[:200]}"
                    )
                if resp.status_code >= 400:
                    body = (await resp.aread()).decode()[:200]
                    raise OpenRouterError(
                        f"Stream failed [{resp.status_code}]: {body}"
                    )
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if raw == "[DONE]":
                        break
                    try:
                        chunk = json.loads(raw)
                        delta = chunk["choices"][0]["delta"].get("content", "")
                        if delta:
                            yield delta
                    except (json.JSONDecodeError, KeyError):
                        continue
        except (RateLimitError, OpenRouterError):
            raise
        except httpx.HTTPStatusError as e:
            raise OpenRouterError(
                f"Stream request failed [{e.response.status_code}]: {e.response.text[:200]}"
            ) from e

    # ── Embeddings ─────────────────────────────────────────────────────────────

    async def embed(
        self,
        texts: list[str],
        model: Optional[str] = None,
    ) -> list[list[float]]:
        """Return embedding vectors for a list of texts."""
        if not texts:
            return []

        payload = {
            "model": model or self._settings.embedding_model,
            "input": texts,
        }
        client = self._get_client()
        last_exc: Exception = RuntimeError("No attempts made")

        for attempt in range(MAX_RETRIES):
            try:
                resp = await client.post("/embeddings", json=payload)
                if resp.status_code == 429:
                    last_exc = RateLimitError(
                        f"Embedding rate limited. Response: {resp.text[:200]}"
                    )
                    if attempt < MAX_RETRIES - 1:
                        await _backoff(attempt, resp)
                        continue
                    raise last_exc
                resp.raise_for_status()
                data = resp.json()

                # ── Soft-error guard ──────────────────────────────────────────
                # OpenRouter (and some upstream providers) return HTTP 200 with
                # an error body instead of a proper 4xx/5xx when rate-limited or
                # when the model is temporarily unavailable.  Shape:
                #   {"error": {"message": "...", "code": 429, ...}}
                # We MUST check for this before accessing data["data"] or we get
                # a misleading KeyError: 'data'.
                if "error" in data:
                    err_info = data["error"]
                    err_code = int(err_info.get("code", 0))
                    err_msg = err_info.get("message", str(err_info))
                    logger.warning(
                        "Embedding soft error (200 with error body)",
                        code=err_code,
                        message=err_msg,
                        attempt=attempt + 1,
                    )
                    is_retryable = err_code in (429, 500, 502, 503, 504) or \
                                   "rate" in err_msg.lower() or \
                                   "capacity" in err_msg.lower()
                    if is_retryable and attempt < MAX_RETRIES - 1:
                        await _backoff(attempt)
                        continue
                    if err_code == 429 or "rate" in err_msg.lower():
                        raise RateLimitError(
                            f"Embedding rate-limited (soft 429): {err_msg}"
                        )
                    raise OpenRouterError(
                        f"Embedding API soft error [{err_code}]: {err_msg}"
                    )

                if "data" not in data:
                    raise OpenRouterError(
                        f"Embedding API returned unexpected shape "
                        f"(no 'data' key). Status {resp.status_code}. "
                        f"Body: {resp.text[:400]}"
                    )

                items = sorted(data["data"], key=lambda x: x["index"])
                return [item["embedding"] for item in items]
            except (RateLimitError, OpenRouterError):
                raise
            except httpx.HTTPStatusError as e:
                raise OpenRouterError(
                    f"Embedding request failed [{e.response.status_code}]: {e.response.text[:200]}"
                ) from e
            except KeyError as e:
                raise OpenRouterError(
                    f"Embedding response missing expected field {e}. "
                    f"Raw response: {resp.text[:400]}"
                ) from e

        raise last_exc

    async def embed_one(self, text: str, model: Optional[str] = None) -> list[float]:
        """Convenience wrapper to embed a single text."""
        results = await self.embed([text], model=model)
        return results[0]
