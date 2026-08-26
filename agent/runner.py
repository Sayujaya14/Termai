"""Agent run entrypoints: chat-only and full tool runs."""

from __future__ import annotations

import os

from rich.console import Console
from rich.panel import Panel

from agent.deps import AgentDeps
from agent.messages import build_messages
from agent.prompts import (
    build_chat_system,
    build_chat_user_content,
    build_full_run_prompts,
    chat_memory_label,
)
from agent.tool_loop import run_tool_loop
from agent_callbacks import AgentCallback
from config import calculate_cost
from paths import make_task_workspace, user_agent_home, workspace_display_name
from task_router import classify_task
from user_llm import create_chat_completion, resolve_llm_for_run

console = Console()


def answer_directly(
    task: str,
    user_id: str,
    callback: AgentCallback | None = None,
    *,
    needs_memory_log: bool = False,
    deps: AgentDeps | None = None,
):
    """Answer simple questions without workspace, tools or file creation."""
    deps = deps or AgentDeps.for_user(user_id)
    mem = deps.memory
    memory_label = chat_memory_label()
    mem.save_task(deps.user_id, task, memory_label)
    deps.ensure_persona(deps.user_id, deps.display_name)

    chat_system, mem_section = build_chat_system(deps.user_id, deps.display_name, mem, task)
    user_content = build_chat_user_content(
        task, deps.user_id, mem, needs_memory_log=needs_memory_log
    )
    messages = build_messages(chat_system, user_content)

    if callback and (mem_section or needs_memory_log):
        callback("thinking", "💬 Using memory from past runs")

    resolved = resolve_llm_for_run(deps.user_id)
    response = create_chat_completion(deps.user_id, messages=messages)
    answer = response.choices[0].message.content or ""
    mem.save_conversation_turn(deps.user_id, task, answer, workspace=memory_label)

    input_tokens = response.usage.prompt_tokens if response.usage else 0
    output_tokens = response.usage.completion_tokens if response.usage else 0
    cost = calculate_cost(input_tokens, output_tokens, model=resolved.model)
    cost_str = f"${cost:.4f}" if cost >= 0.0001 else "< $0.0001"
    usage_str = f"🪙 {input_tokens + output_tokens} tokens ({input_tokens} in / {output_tokens} out) — {cost_str}"

    mem.update_summary(deps.user_id, memory_label, f"{(answer or '')[:180]} | {usage_str}")

    if callback:
        callback("thinking", "💾 Saved to memory (chat only — no workspace files)")
        callback("done", answer)
        callback("cost", usage_str)
    console.print(Panel(
        f"[bold green]{answer}[/bold green]\n[dim]{usage_str}[/dim]",
        title="[bold green]✅ Answer[/bold green]",
        border_style="green",
    ))


def run_agent(
    task: str,
    user_id: str,
    callback: AgentCallback | None = None,
    upload: tuple[str, bytes] | None = None,
    deps: AgentDeps | None = None,
):
    """Run a full coding task: workspace, tools, persona, memory, optional upload."""
    deps = deps or AgentDeps.for_user(user_id)
    route = classify_task(task, deps.user_id, has_upload=upload is not None)
    route_label = "chat only" if route.mode == "chat" else "full agent"
    console.print(f"[dim]🧭 Routed ({route_label}) via prompt classifier[/dim]")
    if callback:
        callback("thinking", f"🧭 Routed: {route_label}")

    if route.mode == "chat":
        answer_directly(
            task,
            deps.user_id,
            callback,
            needs_memory_log=route.needs_memory_log,
            deps=deps,
        )
        return

    mem = deps.memory
    deps.ensure_persona(deps.user_id, deps.display_name)
    agent_home = user_agent_home(deps.user_id)

    workspace = make_task_workspace(deps.user_id, task)
    console.print(f"[dim]📂 Workspace: {workspace}[/dim]")
    if callback:
        callback("workspace", workspace)
        callback("thinking", f"Workspace ready · {workspace_display_name(workspace)}")

    upload_section = ""
    if upload:
        from uploads import save_upload, upload_prompt_section

        name, data = upload
        path = save_upload(workspace, name, data)
        upload_section = upload_prompt_section(path)
        console.print(f"[dim]📎 Uploaded: {path}[/dim]")
        if callback:
            callback("thinking", f"📎 Uploaded: {os.path.basename(path)}")

    system_content, user_content, mem_section, skill_id = build_full_run_prompts(
        deps.user_id,
        deps.display_name,
        task,
        workspace,
        agent_home,
        mem,
        upload_section=upload_section,
        skill_file=route.skill_file,
    )
    if skill_id:
        console.print(f"[dim]📖 Skill selected: {skill_id}[/dim]")
        if callback:
            callback("skill", f"📖 Skill: {skill_id}")

    mem.save_task(deps.user_id, task, workspace)
    messages = build_messages(system_content, user_content)

    if mem_section:
        console.print("[dim]💬 Loaded relevant memories[/dim]")
        if callback:
            callback("thinking", "💬 Using memory from past runs")

    console.print(Panel(
        f"[bold white]{task}[/bold white]",
        title="[bold magenta]🤖 Agent Task[/bold magenta]",
        border_style="magenta",
    ))

    resolved = resolve_llm_for_run(deps.user_id)
    run_tool_loop(
        user_id=deps.user_id,
        task=task,
        workspace=workspace,
        messages=messages,
        mem=mem,
        resolved=resolved,
        callback=callback,
    )
