"""Claude via the official Anthropic SDK (native, not an OpenAI shim), so
thinking, prompt caching, effort and refusal fallbacks all keep working.

Role options understood here (all optional):
    effort:            low | medium | high | xhigh | max   -> output_config.effort
    refusal_fallback:  "default" | [model ids] | null      -> server-side fallbacks
                       (beta server-side-fallback-2026-07-01). On by default.
    cache_ttl:         "5m" (default) | "1h" | "off"        -> the prompt cache's lifetime; chosen per call by
                       harness/cachebook.py from the conversation's gaps (providers/cachefacts.py)
"""

from __future__ import annotations

import os
from typing import Any

from ..core import secrets as vault
from .base import ChatResponse, Provider, ProviderError, ToolCall, ToolSpec, Usage

FALLBACK_BETA = "server-side-fallback-2026-07-01"


def _to_anthropic_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    pending_results: list[dict[str, Any]] = []

    def flush():
        if pending_results:
            # all tool results of one turn go back in a single user message
            out.append({"role": "user", "content": list(pending_results)})
            pending_results.clear()

    for m in messages:
        role = m["role"]
        if role == "tool":
            pending_results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": m["tool_call_id"],
                    "content": m["content"] or "(empty)",
                    "is_error": bool(m.get("is_error")),
                }
            )
            continue
        flush()
        if role == "user":
            out.append({"role": "user", "content": m["content"]})
        elif role == "assistant":
            raw = m.get("raw")
            if isinstance(raw, dict) and raw.get("provider") == "anthropic":
                # replay Claude's own blocks unchanged (thinking signatures, fallback markers)
                out.append({"role": "assistant", "content": raw["content"]})
            else:
                blocks: list[dict[str, Any]] = []
                if m.get("content"):
                    blocks.append({"type": "text", "text": m["content"]})
                for c in m.get("tool_calls") or []:
                    blocks.append({"type": "tool_use", "id": c["id"], "name": c["name"], "input": c["arguments"]})
                out.append({"role": "assistant", "content": blocks or [{"type": "text", "text": "(no output)"}]})
    flush()
    return out


class AnthropicProvider(Provider):
    name = "anthropic"

    def __init__(self, api_key_env: str = "ANTHROPIC_API_KEY", base_url: str | None = None, timeout: float = 900.0):
        import anthropic

        self._anthropic = anthropic
        key = vault.get(api_key_env)
        kwargs: dict[str, Any] = {"timeout": timeout, "max_retries": 3}
        if key:
            kwargs["api_key"] = key
        if base_url:
            kwargs["base_url"] = base_url
        try:
            self.client = anthropic.Anthropic(**kwargs)
        except Exception as e:  # missing credentials etc.
            raise ProviderError(f"anthropic: could not create client ({e}); set {api_key_env}") from e

    def list_models(self) -> list[str]:
        a = self._anthropic
        try:
            return sorted(m.id for m in self.client.models.list())
        except a.AuthenticationError as e:
            raise ProviderError(f"anthropic: authentication failed - check your API key ({e.message})") from e
        except a.APIStatusError as e:
            raise ProviderError(f"anthropic: API error {e.status_code} ({e.message})") from e
        except a.APIConnectionError as e:
            raise ProviderError(f"anthropic: connection error ({e})", retryable=True) from e
        except TypeError as e:
            raise ProviderError("anthropic: no credentials - set ANTHROPIC_API_KEY") from e

    def chat(self, model, system, messages, tools=None, max_tokens=16000, options=None, *,
             on_delta=None) -> ChatResponse:
        """One call. Given ``on_delta`` (and unless the role's options say ``stream: false``) the reply is
        streamed, each piece of words or thinking told as it is written; the response is the same either way."""
        a = self._anthropic
        options = options or {}
        params: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": _to_anthropic_messages(messages),
        }
        ttl = options.get("cache_ttl")
        if ttl != "off":  # automatic prompt caching of the growing prefix (5 minutes unless an hour pays off)
            params["cache_control"] = {"type": "ephemeral", "ttl": "1h"} if ttl == "1h" else {"type": "ephemeral"}
        if tools:
            params["tools"] = [
                {"name": t.name, "description": t.description, "input_schema": t.parameters} for t in tools
            ]
        if options.get("effort"):
            params["output_config"] = {"effort": options["effort"]}

        fallback = options.get("refusal_fallback", "default")
        try:
            resp = None
            if on_delta is not None and options.get("stream", True) is not False:
                resp = self._streamed(params, fallback, on_delta)
            if resp is not None:
                pass
            elif fallback:
                resp = self.client.beta.messages.create(betas=[FALLBACK_BETA], fallbacks=fallback, **params)
            else:
                resp = self.client.messages.create(**params)
        except a.AuthenticationError as e:
            raise ProviderError(f"anthropic: authentication failed - check your API key ({e.message})") from e
        except a.NotFoundError as e:
            raise ProviderError(f"anthropic: model or endpoint not found: {model} ({e.message})") from e
        except a.BadRequestError as e:
            raise ProviderError(f"anthropic: bad request ({e.message})") from e
        except a.RateLimitError as e:
            raise ProviderError(f"anthropic: rate limited after retries ({e.message})", retryable=True) from e
        except a.APIStatusError as e:
            raise ProviderError(f"anthropic: API error {e.status_code} ({e.message})", retryable=e.status_code >= 500) from e
        except a.APIConnectionError as e:
            raise ProviderError(f"anthropic: connection error ({e})", retryable=True) from e
        except TypeError as e:  # the SDK raises TypeError when it finds no credentials at request time
            if "authentication" in str(e).lower() or "api_key" in str(e):
                raise ProviderError("anthropic: no credentials - set ANTHROPIC_API_KEY (or log in with `ant auth login`)") from e
            raise

        return self._response(resp)

    def _streamed(self, params: dict[str, Any], fallback, on_delta):
        """The same call streamed (``messages.stream``), each text or thinking piece told to ``on_delta``; the
        final message is the one a plain call returns, usage included. None when it failed before any piece was
        shown: the caller then asks once more the old way. A failure after that is raised as usual."""
        shown = False

        def tell(kind: str, piece: str) -> None:
            nonlocal shown
            if piece:
                shown = True
                try:
                    on_delta(kind, piece)
                except Exception:  # noqa: BLE001 - whoever watches must never break the reply
                    pass

        try:
            if fallback:
                manager = self.client.beta.messages.stream(betas=[FALLBACK_BETA], fallbacks=fallback, **params)
            else:
                manager = self.client.messages.stream(**params)
            with manager as stream:
                for event in stream:
                    if getattr(event, "type", "") != "content_block_delta":
                        continue
                    d = event.delta
                    if d.type == "text_delta":
                        tell("text", d.text)
                    elif d.type == "thinking_delta":
                        tell("thinking", d.thinking)
                return stream.get_final_message()
        except Exception:
            if shown:
                raise
            return None

    def _response(self, resp) -> ChatResponse:
        text_parts, calls = [], []
        for block in resp.content:
            if block.type == "text":
                text_parts.append(block.text)
            elif block.type == "tool_use":
                calls.append(ToolCall(id=block.id, name=block.name, arguments=dict(block.input or {})))

        stop = {
            "end_turn": "end",
            "tool_use": "tool_use",
            "max_tokens": "max_tokens",
            "refusal": "refusal",
        }.get(resp.stop_reason or "", "other")
        u = resp.usage
        usage = Usage(
            input_tokens=u.input_tokens or 0,
            output_tokens=u.output_tokens or 0,
            cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
            cache_write_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
            cache_write_1h_tokens=getattr(getattr(u, "cache_creation", None), "ephemeral_1h_input_tokens", 0) or 0,
        )
        if stop == "refusal":
            details = getattr(resp, "stop_details", None)
            cat = getattr(details, "category", None) if details else None
            text_parts.append(f"[refused{f': {cat}' if cat else ''}]")
        return ChatResponse(
            text="\n".join(text_parts).strip(),
            tool_calls=calls,
            stop_reason=stop,
            usage=usage,
            model=resp.model,
            raw={"provider": "anthropic", "content": [b.to_dict() for b in resp.content]},
        )
