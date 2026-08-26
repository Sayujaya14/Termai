"""Tool-call loop for full agent runs."""

from __future__ import annotations

import json

from rich.console import Console
from rich.panel import Panel

from agent.messages import trim_messages
from agent_callbacks import AgentCallback
from config import PROVIDER_PRESETS, calculate_cost
from memory_backend import MemoryBackend
from tools import TOOLS, handle_tool
from user_llm import ResolvedLLMConfig, create_chat_completion

console = Console()


def run_tool_loop(
    *,
    user_id: str,
    task: str,
    workspace: str,
    messages: list,
    mem: MemoryBackend,
    resolved: ResolvedLLMConfig,
    callback: AgentCallback | None,
) -> None:
    """Execute LLM + tool loop until finish_reason is stop."""
    step = 0
    total_input_tokens = 0
    total_output_tokens = 0

    if callback:
        source = "your API key" if resolved.source == "user" else "server defaults"
        cap = resolved.max_output_tokens
        cap_note = f", max {cap} out tokens" if cap else ""
        callback(
            "thinking",
            f"LLM: {resolved.model} ({PROVIDER_PRESETS.get(resolved.provider, {}).get('label', resolved.provider)}, {source}{cap_note})",
        )

    while True:
        step += 1
        messages[:] = trim_messages(messages)

        if callback:
            callback("thinking", f"Thinking... (step {step})")

        with console.status(f"[bold cyan]Thinking... (step {step})[/bold cyan]", spinner="dots"):
            response = create_chat_completion(user_id, tools=TOOLS, messages=messages)

        if response.usage:
            total_input_tokens += response.usage.prompt_tokens
            total_output_tokens += response.usage.completion_tokens

        message = response.choices[0].message
        messages.append(message)
        finish = response.choices[0].finish_reason

        if finish == "stop":
            summary = message.content or ""
            cost = calculate_cost(
                total_input_tokens,
                total_output_tokens,
                model=resolved.model,
            )
            cost_str = f"${cost:.4f}" if cost >= 0.0001 else "< $0.0001"
            usage_str = (
                f"🪙 {total_input_tokens + total_output_tokens} tokens "
                f"({total_input_tokens} in / {total_output_tokens} out) — {cost_str}"
            )

            mem.update_summary(user_id, workspace, f"{summary[:180]} | {usage_str}")
            mem.save_conversation_turn(user_id, task, summary, workspace=workspace)
            if callback:
                callback("done", message.content)
                callback("cost", usage_str)
            console.print(Panel(
                f"[bold green]{message.content}[/bold green]\n[dim]{usage_str}[/dim]",
                title="[bold green]✅ Done[/bold green]",
                border_style="green",
            ))
            return

        if finish == "tool_calls":
            for tool_call in message.tool_calls:
                name = tool_call.function.name
                inputs = json.loads(tool_call.function.arguments)
                console.print(f"\n[bold cyan]🔧 Tool:[/bold cyan] [yellow]{name}[/yellow]")
                if callback:
                    callback("tool", f"{name}: {json.dumps(inputs)[:200]}")
                result = handle_tool(name, inputs, callback=callback, workspace=workspace)
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": result,
                })
