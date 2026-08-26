"""
CLI entry point for Termai.

Commands: login, memory, skills, persona, setup, or a task string (--file for uploads).

When TERMAI_API_URL is set, tasks run via the gateway API; otherwise uses local imports.
"""

import getpass
import os
import sys

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()
API_URL = os.getenv("TERMAI_API_URL", "").rstrip("/")


def _parse_cli_upload(args: list[str]) -> tuple[tuple[str, bytes] | None, list[str]]:
    """Extract --file path from argv; returns (upload_tuple, remaining_args)."""
    upload = None
    rest = []
    i = 0
    while i < len(args):
        if args[i] == "--file" and i + 1 < len(args):
            path = os.path.abspath(args[i + 1])
            with open(path, "rb") as f:
                upload = (os.path.basename(path), f.read())
            i += 2
        else:
            rest.append(args[i])
            i += 1
    return upload, rest


def _api_login(username: str, password: str) -> str:
    from web.api_client import ApiError, TermaiClient

    client = TermaiClient(base_url=API_URL)
    try:
        data = client.login(username, password)
    except ApiError as exc:
        console.print(f"[red]{exc.detail}[/red]")
        sys.exit(1)
    return data["token"]


def _run_task_via_api(token: str, task: str, upload: tuple[str, bytes] | None = None):
    from web.api_client import ApiError, TermaiClient

    client = TermaiClient(token=token, base_url=API_URL)
    try:
        run_id = client.create_run(task, upload=upload)
    except ApiError as exc:
        console.print(f"[red]{exc.detail}[/red]")
        sys.exit(1)

    for event_type, content in client.iter_run_events(run_id):
        if event_type == "thinking":
            console.print(f"[dim]⠿ {content}[/dim]")
        elif event_type == "tool":
            console.print(f"[cyan]🔧 {content}[/cyan]")
        elif event_type == "output":
            console.print(f"  {content}")
        elif event_type == "done":
            console.print(Panel(f"[bold green]{content}[/bold green]", title="Done", border_style="green"))
        elif event_type == "cost":
            console.print(f"[dim]{content}[/dim]")
        elif event_type == "error":
            console.print(f"[red]✗ {content}[/red]")


def show_memory(user_id: str):
    """Print task history table for the memory subcommand."""
    if API_URL:
        from web.api_client import TermaiClient

        token = os.getenv("TERMAI_CLI_TOKEN", "")
        if not token:
            console.print("[red]Set TERMAI_CLI_TOKEN after login for API mode.[/red]")
            sys.exit(1)
        tasks = TermaiClient(token=token, base_url=API_URL).list_tasks()
    else:
        from memory import get_all_tasks

        tasks = get_all_tasks(user_id)

    if tasks:
        table = Table(title=f"Task History ({user_id})", border_style="magenta")
        table.add_column("Time", style="dim")
        table.add_column("Task", style="white")
        table.add_column("Summary", style="green")
        for t in reversed(tasks):
            table.add_row(t["timestamp"], t["task"], t.get("summary", "")[:80])
        console.print(table)
    else:
        console.print("[dim]No memory yet.[/dim]")


def cli_login() -> tuple[str, str | None]:
    """Interactive username/password prompt; returns (user_id, api_token)."""
    from auth import authenticate, users_file_ready

    if not users_file_ready():
        console.print("[red]No users.json found. Copy users.json.example to users.json.[/red]")
        sys.exit(1)
    username = console.input("[cyan]Username:[/cyan] ").strip().lower()
    password = getpass.getpass("Password: ")
    if API_URL:
        token = _api_login(username, password)
        from web.api_client import TermaiClient

        me = TermaiClient(token=token, base_url=API_URL).me()
        return me["user_id"], token
    session = authenticate(username, password)
    if not session:
        console.print("[red]Invalid username or password.[/red]")
        sys.exit(1)
    return session["user_id"], None


def _cli_resolve_user_api(args: list[str]) -> tuple[str | None, list[str], str | None]:
    """Parse --user/--password and login via gateway when TERMAI_API_URL is set."""
    user_id = None
    password = os.getenv("TERMAI_PASSWORD", "")
    token = os.getenv("TERMAI_CLI_TOKEN")
    rest = []
    i = 0
    while i < len(args):
        if args[i] == "--user" and i + 1 < len(args):
            user_id = args[i + 1].strip().lower()
            i += 2
        elif args[i] == "--password" and i + 1 < len(args):
            password = args[i + 1]
            i += 2
        else:
            rest.append(args[i])
            i += 1
    if user_id and password and not token:
        token = _api_login(user_id, password)
    return user_id, rest, token


def main():
    """Parse argv, authenticate, dispatch to run_agent or subcommands."""
    if API_URL:
        user_id, args, api_token = _cli_resolve_user_api(sys.argv[1:])
    else:
        from agent import run_agent
        from auth import authenticate, cli_resolve_user, users_file_ready
        from memory import get_all_tasks
        from persona import ensure_persona_files, list_persona_files
        from skills import list_skills
        from paths import user_agent_home

        user_id, args = cli_resolve_user(sys.argv[1:])
        api_token = None

    if args and args[0] == "login":
        user_id, api_token = cli_login()
        if api_token:
            console.print(f"[green]Logged in as {user_id}[/green]")
            console.print(f"[dim]Export token: export TERMAI_CLI_TOKEN={api_token}[/dim]")
        args = args[1:]

    if not user_id:
        if not args:
            console.print(Panel(
                "[bold cyan]Termai Agent[/bold cyan]\n"
                "[dim]Sign in required. Use: python main.py login[/dim]\n"
                "[dim]Or: python main.py --user alice --password ... \"your task\"[/dim]",
                border_style="cyan",
            ))
            sys.exit(0)
        console.print(
            "[red]Authentication required.[/red]\n"
            "  python main.py login\n"
            "  python main.py --user alice --password secret \"task\"\n"
            "  TERMAI_PASSWORD=secret python main.py --user alice \"task\"",
        )
        sys.exit(1)

    if API_URL and not api_token:
        api_token = os.getenv("TERMAI_CLI_TOKEN")
        if not api_token and args:
            console.print("[red]API mode requires TERMAI_CLI_TOKEN or --password login.[/red]")
            sys.exit(1)

    if not args:
        console.print(Panel(
            f"[bold cyan]Termai[/bold cyan] [dim]({user_id})[/dim]\n[dim]Type your task and press Enter[/dim]",
            border_style="cyan",
        ))
        task = console.input("[bold magenta]> [/bold magenta]")
        if API_URL:
            _run_task_via_api(api_token, task)
        else:
            run_agent(task, user_id=user_id)

    elif args[0] == "memory":
        show_memory(user_id)

    elif args[0] == "skills":
        if API_URL:
            from web.api_client import TermaiClient

            client = TermaiClient(token=api_token, base_url=API_URL)
            skills = client.list_builtin_skills() + client.list_personal_skills()
        else:
            skills = list_skills(user_id)
        if not skills:
            console.print("[dim]No skills found.[/dim]")
        else:
            table = Table(title="Available Skills", border_style="cyan")
            table.add_column("Id", style="cyan")
            table.add_column("Title", style="white")
            table.add_column("Source", style="dim")
            table.add_column("When to use", style="dim")
            for s in skills:
                table.add_row(
                    s["skill_id"],
                    s["title"],
                    s.get("source", "—"),
                    (s.get("when_to_use") or "—")[:60],
                )
            console.print(table)

    elif args[0] == "persona":
        if API_URL:
            from web.api_client import TermaiClient

            client = TermaiClient(token=api_token, base_url=API_URL)
            client.ensure_persona()
            rows = client.list_persona_files()
            home = f"(API mode — workspaces/{user_id}/)"
        else:
            from auth import load_users

            display = load_users().get(user_id, {}).get("name", user_id)
            home = ensure_persona_files(user_id, display)
            rows = list_persona_files(user_id)
        table = Table(title=f"Persona files ({user_id})", border_style="cyan")
        table.add_column("File", style="cyan")
        table.add_column("Description", style="white")
        table.add_column("Status", style="dim")
        for row in rows:
            table.add_row(
                row["file"],
                row["description"],
                "present" if row["exists"] else "missing",
            )
        console.print(table)
        console.print(f"[dim]Agent home: {home}[/dim]")

    elif args[0] == "setup":
        if API_URL:
            from web.api_client import TermaiClient

            TermaiClient(token=api_token, base_url=API_URL).ensure_persona()
            home = f"workspaces/{user_id}/"
        else:
            from auth import load_users

            display = load_users().get(user_id, {}).get("name", user_id)
            home = ensure_persona_files(user_id, display)
        console.print(f"[green]✓ Persona files ready at:[/green] {home}")

    else:
        upload, rest = _parse_cli_upload(args)
        task = " ".join(rest).strip() or (
            "Analyze the uploaded data file." if upload else ""
        )
        if not task:
            console.print("[red]Provide a task or --file path.[/red]")
            sys.exit(1)
        if API_URL:
            _run_task_via_api(api_token, task, upload=upload)
        else:
            run_agent(task, user_id=user_id, upload=upload)


if __name__ == "__main__":
    main()
