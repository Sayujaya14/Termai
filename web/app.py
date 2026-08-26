"""
Streamlit web UI for Termai (API client mode).

Talks to the gateway over HTTP/SSE — no direct imports of agent, auth, or memory.
"""

import html
import os
import queue
import sys
import threading
from datetime import timedelta

import streamlit as st

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from config import MAX_OUTPUT_TOKENS, PROVIDER_PRESETS
from paths import sanitize_paths_for_ui, workspace_display_name
from skills import (
    build_skill_markdown,
    parse_skill_for_edit,
    slugify_skill_filename,
    validate_skill_basename,
)
from ui_attach import attach_file_picker
from ui_styles import inject_global_css, inject_login_page_css, page_header, render_google_signin_button
from web.api_client import ApiError, TermaiClient

st.set_page_config(
    page_title="Termai",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _client() -> TermaiClient | None:
    token = st.session_state.get("token")
    if not token:
        return None
    return TermaiClient(token=token)


def is_logged_in() -> bool:
    return bool(st.session_state.get("authenticated") and st.session_state.get("token"))


def get_current_user_id() -> str | None:
    return st.session_state.get("user_id") if is_logged_in() else None


def login_session(token: str, user_id: str, display_name: str) -> None:
    st.session_state.authenticated = True
    st.session_state.token = token
    st.session_state.user_id = user_id
    st.session_state.user_name = display_name
    st.session_state.pop("log_lines", None)
    st.session_state.pop("running", None)


def logout_session() -> None:
    for key in list(st.session_state.keys()):
        del st.session_state[key]


def _handle_oauth_redirect() -> bool:
    params = st.query_params
    token = params.get("token")
    user_id = params.get("user_id")
    name = params.get("name")
    if not token or not user_id:
        return False
    login_session(token, user_id, name or user_id)
    st.query_params.clear()
    return True


def render_login_page() -> None:
    inject_global_css()
    inject_login_page_css()

    if _handle_oauth_redirect():
        st.rerun()

    client = TermaiClient()
    try:
        ready = client.auth_ready()
    except Exception:
        ready = {"password_ready": False, "google_ready": False}

    google_ready = ready.get("google_ready", False)
    password_ready = ready.get("password_ready", False)

    st.markdown(
        """
        <div class="login-logo">Termai</div>
        <div class="login-tagline">AI coding agent with terminal access</div>
        """,
        unsafe_allow_html=True,
    )

    if google_ready:
        try:
            auth_url = client.google_auth_url()
            st.markdown(
                render_google_signin_button(href=auth_url),
                unsafe_allow_html=True,
            )
        except ApiError as exc:
            st.markdown(render_google_signin_button(disabled=True), unsafe_allow_html=True)
            st.caption(str(exc.detail))
    else:
        st.markdown(render_google_signin_button(disabled=True), unsafe_allow_html=True)

    submitted = False
    username = ""
    password = ""
    if password_ready:
        st.markdown('<div class="login-divider"><span>or</span></div>', unsafe_allow_html=True)
        with st.form("login_form"):
            username = st.text_input("Username", placeholder="alice")
            password = st.text_input("Password", type="password", placeholder="••••••••")
            submitted = st.form_submit_button("Sign in", type="primary", use_container_width=True)
    elif not google_ready:
        st.error(
            "No sign-in method configured. Copy `users.json.example` to "
            "`users.json`, or set Google OAuth credentials in `.env`."
        )

    if submitted and password_ready:
        if not username.strip() or not password:
            st.warning("Enter username and password.")
        else:
            try:
                data = client.login(username.strip(), password)
                login_session(data["token"], data["user_id"], data["name"])
                st.rerun()
            except ApiError:
                st.error("Invalid username or password.")


# ── Theme bootstrap ──────────────────────────────────────────────────────────

if is_logged_in():
    _theme_uid = get_current_user_id()
    if st.session_state.get("_theme_uid") != _theme_uid:
        try:
            st.session_state.theme = _client().get_theme()
        except Exception:
            st.session_state.theme = "dark"
        st.session_state._theme_uid = _theme_uid
    _active_theme = st.session_state.get("theme", "dark")
else:
    _active_theme = "dark"

inject_global_css(_active_theme)

if not is_logged_in():
    render_login_page()
    st.stop()

user_id = get_current_user_id()
user_name = st.session_state.get("user_name", user_id)
client = _client()
_pages = ["Agent", "Persona", "Memory", "Skills", "Settings"]
if "nav_page" not in st.session_state:
    st.session_state.nav_page = "Agent"

try:
    _llm_data = client.get_llm_settings()
    _llm_status = _llm_data.get("status", {})
except Exception:
    _llm_status = {}
_llm_hint = ""
if _llm_status.get("model"):
    src = "your key" if _llm_status.get("using_personal") else "server"
    _llm_hint = f" · {_llm_status['model']} ({src})"

with st.sidebar:
    st.markdown(
        '<p class="brand-title">Termai</p><p class="brand-sub">AI terminal agent</p>',
        unsafe_allow_html=True,
    )
    st.markdown(
        f'<span class="user-chip">Signed in as <strong>{html.escape(user_name)}</strong> '
        f'({html.escape(user_id)}){html.escape(_llm_hint)}</span>',
        unsafe_allow_html=True,
    )
    page = st.radio(
        "Menu",
        _pages,
        index=_pages.index(st.session_state.nav_page),
        key="sidebar_nav",
        label_visibility="collapsed",
    )
    st.session_state.nav_page = page
    st.divider()
    _is_dark = st.session_state.get("theme", "dark") == "dark"
    if st.button(
        "☀️ Light mode" if _is_dark else "🌙 Dark mode",
        use_container_width=True,
        type="secondary",
        key="theme_toggle",
    ):
        _new_theme = "light" if _is_dark else "dark"
        st.session_state.theme = _new_theme
        try:
            client.save_theme(_new_theme)
        except ApiError as exc:
            st.error(str(exc.detail))
        st.rerun()
    if st.button("Sign out", use_container_width=True, type="secondary"):
        logout_session()
        st.rerun()

page = st.session_state.nav_page


def _append_agent_event(event_type: str, content: str):
    if not content and event_type != "done":
        return
    content = sanitize_paths_for_ui(content or "")
    safe = content.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    if event_type == "thinking":
        line = f'<div class="line-thinking">⠿ {safe}</div>'
    elif event_type == "skill":
        line = f'<div class="line-skill">📖 {safe}</div>'
    elif event_type == "tool":
        line = f'<div class="line-tool">🔧 {safe}</div>'
    elif event_type == "output":
        line = f'<div class="line-output">  {safe}</div>'
    elif event_type == "done":
        line = f'<div class="line-done">✅ {safe}</div>'
    elif event_type == "cost":
        line = (
            f'<div style="color:#6c6c6c;font-family:JetBrains Mono,monospace;'
            f'font-size:12px;margin:2px 0;">🪙 {safe}</div>'
        )
    elif event_type == "error":
        line = f'<div class="line-error">✗ {safe}</div>'
    elif event_type == "file":
        line = f'<div class="line-file">File: {safe}</div>'
    else:
        return
    st.session_state.log_lines.append(line)


def _announce_uploaded_file(filename: str) -> None:
    if st.session_state.get("announced_upload") == filename:
        return
    st.session_state.announced_upload = filename
    _append_agent_event("file", filename)


def _drain_agent_queue():
    q = st.session_state.get("agent_queue")
    if not q:
        return
    while True:
        try:
            event_type, content = q.get_nowait()
        except queue.Empty:
            break
        if event_type == "__done__":
            continue
        if event_type == "workspace":
            st.session_state.task_workspace = content
            continue
        _append_agent_event(event_type, content)


def _terminal_inner_html() -> str:
    if st.session_state.get("log_lines"):
        return "\n".join(st.session_state.log_lines)
    return (
        '<div class="terminal-empty">'
        "<span>$</span> Ready — describe a task below and press "
        "<span>Run</span> or Enter."
        "</div>"
    )


def _render_terminal():
    ph = st.session_state.get("terminal_ph")
    if ph is None:
        return
    ph.markdown(
        f'<div class="terminal-wrap">{_terminal_inner_html()}</div>',
        unsafe_allow_html=True,
    )


def _agent_thread_finished() -> bool:
    thread = st.session_state.get("agent_thread")
    return thread is None or not thread.is_alive()


def _prepare_task_download():
    run_meta = st.session_state.pop("run_meta", None)
    run_id = run_meta.get("run_id") if run_meta else None
    st.session_state.pop("task_zip", None)
    st.session_state.pop("task_zip_name", None)
    if not run_id:
        return
    try:
        packed = client.download_run(run_id)
    except ApiError:
        packed = None
    if packed:
        data, filename = packed
        st.session_state.task_zip = data
        st.session_state.task_zip_name = filename
        st.session_state.log_lines.append(
            f'<div class="line-thinking">📦 Outputs zipped — use Download below '
            f"({html.escape(filename)})</div>"
        )


def _finish_agent_run():
    _drain_agent_queue()
    _prepare_task_download()
    st.session_state.running = False
    st.session_state.pop("agent_thread", None)
    st.session_state.pop("agent_queue", None)
    st.session_state.pop("announced_upload", None)
    st.session_state.pop("pending_upload", None)
    st.session_state.pop("agent_attach_uploader", None)
    try:
        client.sync_memory()
    except ApiError:
        pass


def _maybe_finish_agent_run(*, rerun_after: bool = False) -> bool:
    if not st.session_state.get("running"):
        return False
    if not _agent_thread_finished():
        return False
    _finish_agent_run()
    if rerun_after:
        st.rerun()
    return True


@st.fragment(run_every=timedelta(seconds=0.35))
def poll_agent_terminal():
    if st.session_state.get("nav_page") != "Agent":
        return
    if st.session_state.get("terminal_ph") is None:
        return
    if st.session_state.get("running"):
        _drain_agent_queue()
    _render_terminal()
    if _maybe_finish_agent_run(rerun_after=True):
        return


def _render_task_cards(tasks: list) -> None:
    cards = []
    for t in reversed(tasks):
        ws = t.get("workspace", "")
        title = html.escape(t.get("task", ""))
        ts = html.escape(t.get("timestamp", ""))
        summary = html.escape((t.get("summary") or "")[:300])
        if ws.startswith("(chat"):
            meta = '<span class="badge-chat">Chat only</span>'
        else:
            meta = (
                f'<div class="task-card-meta">📁 '
                f'{html.escape(workspace_display_name(ws))}</div>'
            )
        summary_block = f'<div class="task-card-summary">{summary}</div>' if summary else ""
        cards.append(
            f'<div class="task-card">'
            f'<div class="task-card-head">'
            f'<p class="task-card-title">{title}</p>'
            f'<span class="task-card-time">{ts}</span></div>'
            f"{meta}{summary_block}</div>"
        )
    st.markdown(f'<div class="task-grid">{"".join(cards)}</div>', unsafe_allow_html=True)


if page == "Agent":
    page_header("Agent", "Run tasks — code, shell, and files in your private workspace.")

    _api_ready = bool(_llm_status.get("model"))
    if not _api_ready:
        st.warning(
            "No API key configured. Add your personal key in **Settings**, "
            "or ask an admin to set `OPENAI_API_KEY` in `.env`."
        )
        if st.button("Configure API settings", type="primary", key="agent_go_settings"):
            st.session_state.nav_page = "Settings"
            st.rerun()

    if "log_lines" not in st.session_state:
        st.session_state.log_lines = [
            '<div class="term-banner">'
            "╔══════════════════════════════════════════════════════════════╗\n"
            "║                 Welcome to TermAI                            ║\n"
            "╚══════════════════════════════════════════════════════════════╝"
            "</div>",
            '<div class="term-status">'
            '<div><span class="prompt">$</span> System initialized</div>'
            '<div><span class="prompt">$</span> Awaiting task input…</div>'
            "</div>",
        ]
    if "running" not in st.session_state:
        st.session_state.running = False
    if "pending_upload" not in st.session_state:
        st.session_state.pending_upload = None

    if st.session_state.running:
        _drain_agent_queue()
    _maybe_finish_agent_run(rerun_after=True)

    st.session_state.terminal_ph = st.empty()
    poll_agent_terminal()

    if (
        not st.session_state.running
        and st.session_state.get("task_zip")
        and st.session_state.get("task_zip_name")
    ):
        st.download_button(
            label=f"Download outputs ({st.session_state.task_zip_name})",
            data=st.session_state.task_zip,
            file_name=st.session_state.task_zip_name,
            mime="application/zip",
            type="primary",
            use_container_width=True,
        )

    st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
    st.markdown('<div class="input-bar">', unsafe_allow_html=True)
    col_attach, col_form = st.columns([1, 11], vertical_alignment="bottom")
    with col_attach:
        picked = attach_file_picker(disabled=st.session_state.running)
        if picked is not None:
            st.session_state.pending_upload = picked
            _announce_uploaded_file(picked[0])
    with col_form:
        with st.form("agent_run_form", clear_on_submit=False, border=False):
            col_task, col_run = st.columns([10, 1], vertical_alignment="bottom")
            with col_task:
                task = st.text_input(
                    "task",
                    label_visibility="collapsed",
                    placeholder="Describe your task… (Enter or Run to start)",
                    disabled=st.session_state.running,
                    key="agent_task_input",
                )
            with col_run:
                run_btn = st.form_submit_button(
                    "Run",
                    type="primary",
                    disabled=st.session_state.running or not _api_ready,
                    use_container_width=True,
                )
    st.markdown("</div>", unsafe_allow_html=True)

    task_text = (task or "").strip()
    run_upload = st.session_state.get("pending_upload")

    if run_btn and not st.session_state.running and _api_ready and (task_text or run_upload):
        if not task_text:
            task_text = "Analyze the uploaded data file."
        safe_task = task_text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        st.session_state.log_lines.append(f'<div class="line-task">$ {safe_task}</div>')
        st.session_state.pop("task_zip", None)
        st.session_state.pop("task_zip_name", None)
        st.session_state.pop("task_workspace", None)
        st.session_state.running = True
        event_queue = queue.Queue()
        st.session_state.agent_queue = event_queue

        run_token = st.session_state.token
        run_task = task_text
        captured_upload = run_upload
        run_meta: dict = {"run_id": None}

        def run():
            try:
                run_client = TermaiClient(token=run_token)
                run_id = run_client.create_run(run_task, upload=captured_upload)
                run_meta["run_id"] = run_id
                for event_type, content in run_client.iter_run_events(run_id):
                    event_queue.put((event_type, content))
            except Exception as e:
                event_queue.put(("error", str(e)))
            finally:
                event_queue.put(("__done__", ""))

        st.session_state.run_meta = run_meta

        thread = threading.Thread(target=run, daemon=True)
        st.session_state.agent_thread = thread
        thread.start()
        st.rerun()

elif page == "Memory":
    st.session_state.pop("terminal_ph", None)
    if st.session_state.get("running"):
        st.info("Agent is still running. Open **Agent** from the sidebar for live output.")

    page_header("Memory", "Your task history and saved conversation context.")

    if st.button("Clear conversation memory", type="primary"):
        try:
            client.clear_conversation()
            st.success("Conversation memory cleared.")
            st.rerun()
        except ApiError as exc:
            st.error(str(exc.detail))

    try:
        stats = client.memory_stats()
        tasks = client.list_tasks()
    except ApiError as exc:
        st.error(str(exc.detail))
        stats = {}
        tasks = []

    st.markdown(
        f"""
        <div class="stat-row">
            <div class="stat-pill"><strong>{stats.get('task_count', len(tasks))}</strong> tasks in memory</div>
            <div class="stat-pill"><strong>{stats.get('conversation_turns', 0)}</strong> conversation turns</div>
            <div class="stat-pill"><strong>{stats.get('folder_count', 0)}</strong> workspace folders</div>
            <div class="stat-pill"><strong>{user_id}</strong> user scope</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not tasks:
        st.info("No tasks yet. Run something on the Agent page to build history.")
    else:
        _render_task_cards(tasks)

elif page == "Persona":
    st.session_state.pop("terminal_ph", None)
    page_header("Persona", "OpenClaw-style bootstrap files — injected into every agent session.")

    try:
        client.ensure_persona()
        persona_files = client.list_persona_files()
    except ApiError as exc:
        st.error(str(exc.detail))
        persona_files = []

    file_labels = {row["file"]: f"{row['file']} — {row['description']}" for row in persona_files}
    if "persona_selected_file" not in st.session_state:
        st.session_state.persona_selected_file = "AGENTS.md"

    selected = st.selectbox(
        "Bootstrap file",
        options=list(file_labels.keys()) if file_labels else ["AGENTS.md"],
        format_func=lambda f: file_labels.get(f, f),
        key="persona_file_select",
    )

    try:
        current = client.read_persona_file(selected) or ""
    except ApiError as exc:
        st.error(str(exc.detail))
        current = ""

    edited = st.text_area(
        "Content",
        value=current,
        height=420,
        key=f"persona_editor_{selected}",
        label_visibility="collapsed",
    )

    col_save, col_reset, _ = st.columns([1, 1, 2])
    with col_save:
        if st.button("Save", type="primary", use_container_width=True):
            try:
                client.write_persona_file(selected, edited)
                st.success(f"Saved {selected}")
            except ApiError as exc:
                st.error(str(exc.detail))
    with col_reset:
        if st.button("Reset to template", use_container_width=True):
            try:
                client.reset_persona_file(selected)
                st.rerun()
            except ApiError as exc:
                st.error(str(exc.detail))

elif page == "Skills":
    st.session_state.pop("terminal_ph", None)
    page_header(
        "Skills",
        "Guides the agent may load when the prompt router selects a matching skill.",
    )

    if "skill_form_mode" not in st.session_state:
        st.session_state.skill_form_mode = None
    if "skill_edit_basename" not in st.session_state:
        st.session_state.skill_edit_basename = None

    try:
        builtins = client.list_builtin_skills()
        personal = client.list_personal_skills()
    except ApiError as exc:
        st.error(str(exc.detail))
        builtins = []
        personal = []

    st.subheader("Built-in skills")
    for s in builtins:
        col_main, col_action = st.columns([5, 1])
        with col_main:
            when = html.escape(s.get("when_to_use") or "—")
            st.markdown(
                f'<div class="skill-card" style="margin-bottom:0.5rem">'
                f'<h3>{html.escape(s["title"])}</h3>'
                f'<p class="skill-kw"><code>{html.escape(s["skill_id"])}</code><br>'
                f"When to use: {when}</p></div>",
                unsafe_allow_html=True,
            )
        with col_action:
            if st.button("Copy", key=f"copy_skill_{s['file']}", use_container_width=True):
                try:
                    new_id = client.copy_builtin_to_personal(s["file"])
                    st.session_state.skill_form_mode = "edit"
                    st.session_state.skill_edit_basename = new_id.split("/", 1)[1]
                    st.success(f"Copied to {new_id}")
                    st.rerun()
                except ApiError as exc:
                    st.error(str(exc.detail))

    st.divider()
    st.subheader("My skills")

    form_mode = st.session_state.skill_form_mode
    if form_mode in ("create", "edit"):
        defaults = {"title": "", "when_to_use": "", "steps_and_rules": "", "filename": ""}
        if form_mode == "edit" and st.session_state.skill_edit_basename:
            edit_path_id = f"personal/{st.session_state.skill_edit_basename}"
            raw = client.read_skill_content(edit_path_id)
            if raw:
                parsed = parse_skill_for_edit(raw)
                defaults.update(parsed)
                defaults["filename"] = st.session_state.skill_edit_basename

        with st.form("skill_editor_form", clear_on_submit=False):
            title = st.text_input("Title", value=defaults["title"])
            when_to_use = st.text_area("When to use", value=defaults["when_to_use"], height=80)
            steps_and_rules = st.text_area("Steps and rules", value=defaults["steps_and_rules"], height=220)
            if form_mode == "create":
                suggested = slugify_skill_filename(title) if title.strip() else "my_skill.md"
                filename = st.text_input("Filename", value=defaults["filename"] or suggested)
            else:
                filename = st.session_state.skill_edit_basename
                st.text_input("Filename", value=filename, disabled=True)
            submitted = st.form_submit_button("Save skill", type="primary")
            if submitted:
                try:
                    content = build_skill_markdown(title, when_to_use, steps_and_rules)
                    if form_mode == "create":
                        basename = validate_skill_basename(filename or slugify_skill_filename(title))
                    else:
                        basename = validate_skill_basename(filename)
                    skill_id = client.save_personal_skill(basename, content=content)
                    st.session_state.skill_form_mode = None
                    st.session_state.skill_edit_basename = None
                    st.success(f"Saved {skill_id}")
                    st.rerun()
                except (ValueError, ApiError) as exc:
                    st.error(str(getattr(exc, "detail", exc)))

    if not personal:
        st.info("You have no personal skills yet.")
    else:
        for s in personal:
            col_main, col_edit, col_del = st.columns([5, 1, 1])
            with col_main:
                when = html.escape(s.get("when_to_use") or "—")
                st.markdown(
                    f'<div class="skill-card" style="margin-bottom:0.5rem">'
                    f'<h3>{html.escape(s["title"])}</h3>'
                    f'<p class="skill-kw"><code>{html.escape(s["skill_id"])}</code><br>'
                    f"When to use: {when}</p></div>",
                    unsafe_allow_html=True,
                )
            with col_edit:
                if st.button("Edit", key=f"edit_skill_{s['file']}", use_container_width=True):
                    st.session_state.skill_form_mode = "edit"
                    st.session_state.skill_edit_basename = s["file"]
                    st.rerun()
            with col_del:
                if st.button("Delete", key=f"del_skill_{s['file']}", use_container_width=True):
                    try:
                        client.delete_personal_skill(s["file"])
                        st.success(f"Deleted {s['skill_id']}")
                        st.rerun()
                    except ApiError as exc:
                        st.error(str(exc.detail))

elif page == "Settings":
    st.session_state.pop("terminal_ph", None)
    page_header("Settings", "Configure your personal LLM provider, API key, and model.")

    try:
        llm_data = client.get_llm_settings()
        status = llm_data.get("status", {})
        stored = llm_data.get("stored") or {}
    except ApiError as exc:
        st.error(str(exc.detail))
        status = {}
        stored = {}

    provider_ids = list(PROVIDER_PRESETS.keys())
    provider_labels = {pid: PROVIDER_PRESETS[pid]["label"] for pid in provider_ids}
    current_provider = stored.get("provider", "openai")
    if current_provider not in provider_ids:
        current_provider = "openai"

    with st.form("llm_settings_form"):
        provider = st.selectbox(
            "Provider",
            options=provider_ids,
            index=provider_ids.index(current_provider),
            format_func=lambda pid: provider_labels[pid],
        )
        preset = PROVIDER_PRESETS[provider]
        api_key = st.text_input(
            "API key",
            type="password",
            placeholder="sk-…" if not stored.get("api_key") else "Leave blank to keep current key",
        )
        base_default = stored.get("base_url") or preset["base_url"]
        base_url = st.text_input("Base URL", value=base_default)
        model = st.text_input("Model", value=stored.get("model") or preset["default_model"] or "gpt-4o")
        fallback_model = st.text_input(
            "Fallback model (optional)",
            value=stored.get("fallback_model") or preset.get("default_fallback_model", ""),
        )
        max_out_default = stored.get("max_output_tokens")
        if max_out_default is None:
            max_out_default = MAX_OUTPUT_TOKENS
        max_output_tokens = st.number_input(
            "Max output tokens",
            min_value=16,
            max_value=65536,
            value=int(max_out_default),
            step=256,
        )
        col_save, col_test = st.columns(2)
        with col_save:
            submitted = st.form_submit_button("Save API settings", type="primary", use_container_width=True)
        with col_test:
            test_clicked = st.form_submit_button("Test connection", use_container_width=True)

    payload = {
        "provider": provider,
        "api_key": api_key,
        "base_url": base_url,
        "model": model,
        "fallback_model": fallback_model,
        "max_output_tokens": int(max_output_tokens),
    }

    if submitted:
        try:
            client.save_llm_settings(**payload)
            st.success("API settings saved.")
            st.rerun()
        except ApiError as exc:
            st.error(str(exc.detail))

    if test_clicked:
        try:
            result = client.test_llm_settings(**payload)
            st.success(result.get("message", "Connection OK"))
        except ApiError as exc:
            st.error(str(exc.detail))

    if stored.get("api_key"):
        if st.button("Clear personal settings", type="primary"):
            try:
                client.clear_llm_settings()
                st.success("Personal API settings cleared.")
                st.rerun()
            except ApiError as exc:
                st.error(str(exc.detail))
