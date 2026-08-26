"""Streamlit login UI and session helpers (monolith / local dev)."""

from __future__ import annotations

from auth import (
    authenticate,
    load_all_users,
    register_or_update_google_user,
    users_file_ready,
)


def is_logged_in() -> bool:
    import streamlit as st

    return bool(
        st.session_state.get("authenticated")
        and st.session_state.get("user_id")
    )


def get_current_user_id() -> str | None:
    import streamlit as st

    if is_logged_in():
        return st.session_state["user_id"]
    return None


def login_session(user_id: str, display_name: str | None = None) -> None:
    import streamlit as st

    from paths import validate_user_id

    user_id = validate_user_id(user_id)
    if display_name is None:
        display_name = load_all_users().get(user_id, {}).get("name", user_id)

    st.session_state.authenticated = True
    st.session_state.user_id = user_id
    st.session_state.user_name = display_name
    st.session_state.pop("log_lines", None)
    st.session_state.pop("running", None)


def logout_session() -> None:
    import streamlit as st

    for key in list(st.session_state.keys()):
        del st.session_state[key]


def handle_google_oauth_callback() -> bool:
    import streamlit as st

    from google_auth import complete_google_oauth, google_oauth_configured

    if not google_oauth_configured():
        return False

    params = st.query_params
    code = params.get("code")
    state = params.get("state")
    if not code or not state:
        return False

    try:
        result = complete_google_oauth(code, state)
    except PermissionError as exc:
        st.error(str(exc))
        st.query_params.clear()
        return False

    st.query_params.clear()
    if not result:
        st.error("Google sign-in failed. Please try again.")
        return False

    register_or_update_google_user(
        result["user_id"],
        result["name"],
        result.get("email", ""),
        result["google_sub"],
    )
    login_session(result["user_id"], result["name"])
    return True


def render_login_page() -> None:
    import streamlit as st

    from google_auth import (
        build_google_auth_url,
        get_effective_redirect_uri,
        google_oauth_configured,
        streamlit_request_headers,
    )
    from ui_styles import inject_global_css, inject_login_page_css, render_google_signin_button

    inject_global_css()
    inject_login_page_css()

    if handle_google_oauth_callback():
        st.rerun()

    google_ready = google_oauth_configured()
    password_ready = users_file_ready()

    st.markdown(
        """
        <div class="login-logo">Termai</div>
        <div class="login-tagline">AI coding agent with terminal access</div>
        """,
        unsafe_allow_html=True,
    )

    if google_ready:
        headers = streamlit_request_headers()
        redirect_uri = get_effective_redirect_uri(headers)
        try:
            auth_url = build_google_auth_url(redirect_uri)
            st.markdown(
                render_google_signin_button(href=auth_url),
                unsafe_allow_html=True,
            )
        except ValueError as exc:
            st.markdown(render_google_signin_button(disabled=True), unsafe_allow_html=True)
            st.caption(str(exc))
    else:
        st.markdown(render_google_signin_button(disabled=True), unsafe_allow_html=True)

    submitted = False
    username = ""
    password = ""
    if password_ready:
        st.markdown(
            '<div class="login-divider"><span>or</span></div>',
            unsafe_allow_html=True,
        )
        with st.form("login_form"):
            username = st.text_input("Username", placeholder="alice")
            password = st.text_input("Password", type="password", placeholder="••••••••")
            submitted = st.form_submit_button(
                "Sign in", type="primary", use_container_width=True
            )
    elif not google_ready:
        st.error(
            "No sign-in method configured. Copy `users.json.example` to "
            "`users.json`, or set Google OAuth credentials in `.env`."
        )

    if submitted and password_ready:
        if not username.strip() or not password:
            st.warning("Enter username and password.")
        elif authenticate(username, password):
            login_session(username.strip().lower())
            st.rerun()
        else:
            st.error("Invalid username or password.")
