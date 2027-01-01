"""Governed local CLI subscription LLM transport ("pure brain, Gnosi hands").

Executes local vendor CLIs (``claude -p``, ``codex exec``) strictly as a
stateless text-generation transport with ALL native CLI tools disabled and an
isolated empty working directory. Tool calling is routed exclusively through
Gnosi's ``JsonToolModel`` and ``GovernedToolNode``, preserving ``ToolEffect``,
``ConfirmationPolicy``, RBAC, and immutable execution traces.

Policy guard: only permitted in local personal mode (``gnosi_mode == 'personal'``)
to comply with consumer subscription Terms of Service.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from typing import Any, Literal

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field

from backend.agent.json_tool_model import JsonToolModel
from backend.config.app_config import load_params

SubscriptionCliProvider = Literal["claude-cli", "codex-cli"]

SUBSCRIPTION_CLI_PROVIDERS = frozenset({"claude-cli", "codex-cli"})

# Secrets that must never leak to a local CLI subprocess.
_STRIPPED_ENV_KEYS = frozenset({
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "OPENROUTER_API_KEY",
    "GROQ_API_KEY",
    "DEEPSEEK_API_KEY",
    "MISTRAL_API_KEY",
    "GNOSI_JWT_SECRET",
})

# Approximate API-equivalent USD per 1M tokens when pricing catalog has no exact match.
_FALLBACK_EQUIV_RATES_PER_M: dict[str, tuple[float, float]] = {
    "claude-cli": (3.0, 15.0),
    "codex-cli": (2.5, 10.0),
}


def is_subscription_cli_allowed() -> bool:
    """Return True only when running in local single-user personal mode."""
    if os.environ.get("GNOSI_DISABLE_CLI_SUBSCRIPTION", "").strip() == "1":
        return False
    cfg = load_params(strict_env=False)
    return str(getattr(cfg, "gnosi_mode", "personal") or "personal").strip().lower() == "personal"


def assert_subscription_cli_allowed() -> None:
    """Raise PermissionError when subscription CLI transport is disallowed by policy."""
    if not is_subscription_cli_allowed():
        raise PermissionError(
            "subscription_cli_requires_local_personal_mode: "
            "CLI subscription providers are disabled in multi-user/org mode; use API providers."
        )


def cli_binary_for_provider(provider: str) -> str:
    return "claude" if provider == "claude-cli" else "codex"


def is_subscription_cli_available(provider: str) -> bool:
    """Check policy AND presence of the official vendor CLI binary on PATH."""
    if provider not in SUBSCRIPTION_CLI_PROVIDERS:
        return False
    if not is_subscription_cli_allowed():
        return False
    return shutil.which(cli_binary_for_provider(provider)) is not None


def _render_messages_prompt(messages: list[BaseMessage]) -> tuple[str, str]:
    """Serialize LangChain messages into (system_prompt, conversation_prompt)."""
    system_parts: list[str] = []
    turns: list[str] = []
    for msg in messages:
        content = msg.content if isinstance(msg.content, str) else json.dumps(msg.content, ensure_ascii=False)
        if isinstance(msg, SystemMessage):
            system_parts.append(content)
        elif isinstance(msg, HumanMessage):
            turns.append(f"User:\n{content}")
        elif isinstance(msg, AIMessage):
            turns.append(f"Assistant:\n{content}")
        else:
            turns.append(f"{msg.type}:\n{content}")
    return "\n\n".join(system_parts).strip(), "\n\n".join(turns).strip()


def _sanitized_env() -> dict[str, str]:
    return {
        key: value
        for key, value in os.environ.items()
        if key not in _STRIPPED_ENV_KEYS
    }


def _parse_cli_json_output(provider: str, raw_stdout: str) -> tuple[str, dict[str, int]]:
    """Extract assistant text and token usage from CLI JSON output."""
    text = raw_stdout.strip()
    usage: dict[str, int] = {}
    if not text:
        return "", usage

    # Try single JSON object first (claude -p --output-format json).
    try:
        payload = json.loads(text)
        if isinstance(payload, dict):
            content = str(payload.get("result") or payload.get("text") or payload.get("content") or "")
            raw_usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
            if raw_usage:
                usage["input_tokens"] = int(raw_usage.get("input_tokens") or 0)
                usage["output_tokens"] = int(raw_usage.get("output_tokens") or 0)
            return content, usage
    except json.JSONDecodeError:
        pass

    # Fallback: NDJSON event stream (codex exec --json).
    collected: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        if isinstance(event.get("usage"), dict):
            u = event["usage"]
            usage["input_tokens"] = int(u.get("input_tokens") or usage.get("input_tokens", 0))
            usage["output_tokens"] = int(u.get("output_tokens") or usage.get("output_tokens", 0))
        if event.get("type") in {"item.completed", "message"}:
            item = event.get("item") if isinstance(event.get("item"), dict) else event
            chunk = item.get("text") or item.get("content")
            if isinstance(chunk, str) and chunk:
                collected.append(chunk)
        elif isinstance(event.get("result"), str):
            collected.append(event["result"])

    if collected:
        return "\n".join(collected), usage
    return text, usage


def estimate_api_equivalent_usd(
    provider: str,
    model_name: str,
    input_tokens: int | None,
    output_tokens: int | None,
) -> float | None:
    """Estimate what this subscription call would have cost on pay-as-you-go API."""
    if input_tokens is None and output_tokens is None:
        return None
    in_tok = max(0, int(input_tokens or 0))
    out_tok = max(0, int(output_tokens or 0))
    in_rate, out_rate = _FALLBACK_EQUIV_RATES_PER_M.get(provider, (3.0, 15.0))
    # Prefer catalog pricing when available for the underlying API vendor.
    api_vendor = "anthropic" if provider == "claude-cli" else "openai"
    try:
        from backend.agent.model_router import load_registry

        for entry in load_registry():
            if entry.get("provider") == api_vendor and entry.get("model_id") == model_name:
                if entry.get("input_per_1m") is not None and entry.get("output_per_1m") is not None:
                    in_rate = float(entry["input_per_1m"])
                    out_rate = float(entry["output_per_1m"])
                    break
    except Exception:
        pass
    return round((in_tok * in_rate + out_tok * out_rate) / 1_000_000.0, 6)


def build_cli_command(provider: SubscriptionCliProvider, model_name: str, system_prompt: str) -> list[str]:
    """Build the strictly zero-tool CLI command list (never shell-interpolated)."""
    binary = cli_binary_for_provider(provider)
    if provider == "claude-cli":
        cmd = [
            binary,
            "-p",
            "--output-format",
            "json",
            "--tools",
            "",
            "--max-turns",
            "1",
            "--no-session-persistence",
        ]
        if model_name:
            cmd.extend(["--model", model_name])
        if system_prompt:
            cmd.extend(["--system-prompt", system_prompt])
        return cmd

    cmd = [
        binary,
        "exec",
        "--sandbox",
        "read-only",
        "--skip-git-repo-check",
        "--ephemeral",
        "--json",
        "-c",
        "features.shell_tool=false",
        "-c",
        "mcp_servers={}",
    ]
    if model_name:
        cmd.extend(["--model", model_name])
    cmd.append("-")
    return cmd


class SubscriptionCliChatModel(BaseChatModel):
    """LangChain chat model backed by a local zero-tool vendor CLI subprocess."""

    provider: SubscriptionCliProvider = "claude-cli"
    model_name: str = ""
    timeout_seconds: float = Field(default=120.0, ge=5.0, le=600.0)

    @property
    def _llm_type(self) -> str:
        return f"gnosi-{self.provider}"

    def bind_tools(self, tools: Any, **kwargs: Any) -> Any:
        """Route all tool calls through Gnosi's validated JsonToolModel."""
        return JsonToolModel(self, list(tools))

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        assert_subscription_cli_allowed()
        binary = cli_binary_for_provider(self.provider)
        if shutil.which(binary) is None:
            raise RuntimeError(f"subscription_cli_binary_not_found:{binary}")

        system_prompt, user_prompt = _render_messages_prompt(messages)
        if self.provider == "codex-cli" and system_prompt:
            user_prompt = f"System instructions:\n{system_prompt}\n\n{user_prompt}"
        cmd = build_cli_command(self.provider, self.model_name, system_prompt)

        # Execute inside an isolated empty temp directory with scrubbed secrets.
        with tempfile.TemporaryDirectory(prefix="gnosi-cli-sandbox-") as isolated_cwd:
            completed = subprocess.run(
                cmd,
                input=user_prompt,
                capture_output=True,
                text=True,
                cwd=isolated_cwd,
                env=_sanitized_env(),
                timeout=self.timeout_seconds,
                shell=False,
                check=False,
            )

        if completed.returncode != 0:
            stderr_preview = (completed.stderr or "").strip()[:300]
            raise RuntimeError(f"subscription_cli_failed:{self.provider}:{completed.returncode}:{stderr_preview}")

        content, usage = _parse_cli_json_output(self.provider, completed.stdout)
        in_tok = usage.get("input_tokens")
        out_tok = usage.get("output_tokens")
        usage_meta = (
            {
                "input_tokens": in_tok or 0,
                "output_tokens": out_tok or 0,
                "total_tokens": (in_tok or 0) + (out_tok or 0),
            }
            if usage
            else None
        )
        msg = AIMessage(
            content=content,
            usage_metadata=usage_meta,
            response_metadata={
                "provider": self.provider,
                "model": self.model_name,
                "billing_mode": "subscription",
                "cost_source": "subscription",
                "native_tools_disabled": True,
            },
        )
        return ChatResult(generations=[ChatGeneration(message=msg)])
