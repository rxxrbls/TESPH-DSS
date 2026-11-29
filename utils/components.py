"""Shared Streamlit presentation components for the TESPH DSS foundation."""

import base64
import html
import json
import re
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any
from uuid import uuid4

import streamlit as st
import streamlit.components.v1 as st_components

from utils.account_store import (
    get_account_profile,
    get_business_name,
    get_logo_path,
    is_two_factor_enabled,
    verify_user_two_factor,
)
from utils.auth import (
    authenticate,
    get_session_timeout_minutes,
    is_authentication_configured,
    is_authenticated,
    logout,
    start_authenticated_session,
)
from utils.icons import icon_svg
from utils.notifications import (
    format_notification_time,
    generate_system_notifications,
    get_all_notifications,
    mark_all_read,
    unread_count,
)
from utils.state import DataStatus, get_data_status, get_etl_active_step, initialize_app_state


LOGO_PATH = "assets/theeverythingshopph-logo.png"
SIDEBAR_COLLAPSED_KEY = "tesph_sidebar_collapsed"
ETL_STEPS = (
    ("Ingest", "Receive the selected Shopee export"),
    ("Clean", "Check duplicate and missing source values"),
    ("Validate", "Check date, numeric, and financial values"),
    ("Transform", "Build canonical transactions and star schema"),
    ("Load", "Hand validated outputs to session and database"),
)
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@st.cache_data(show_spinner=False)
def _logo_data_uri() -> str:
    """Embed the configured business logo in custom sidebar markup."""
    path = get_logo_path()
    encoded = base64.b64encode(Path(path).read_bytes()).decode("ascii")
    suffix = Path(path).suffix.lower()
    mime = "image/jpeg" if suffix in {".jpg", ".jpeg"} else "image/png"
    return f"data:{mime};base64,{encoded}"


@st.cache_data(show_spinner=False)
def _background_data_uri() -> str:
    """Embed the warm cream waves background in global styles."""
    opt_path = Path("assets/warm-cream-waves-background-opt.jpg")
    if opt_path.is_file():
        encoded = base64.b64encode(opt_path.read_bytes()).decode("ascii")
        return f"data:image/jpeg;base64,{encoded}"
    png_path = Path("assets/warm-cream-waves-background.png")
    if not png_path.is_file():
        png_path = Path("refinements/Warm Cream Waves Background.png")
    if png_path.is_file():
        encoded = base64.b64encode(png_path.read_bytes()).decode("ascii")
        return f"data:image/png;base64,{encoded}"
    return ""


def refresh_branding_assets() -> None:
    """Clear cached branding assets after Settings updates."""
    _logo_data_uri.clear()
    _background_data_uri.clear()


def inject_global_styles() -> None:
    """Apply the consolidated TESPH-DSS visual system across Streamlit."""
    st.html(Path(__file__).resolve().parents[1] / "assets" / "frontend_refinement.css")
    bg_uri = _background_data_uri()
    if bg_uri:
        st.markdown(
            f'<style>.stApp, [data-testid="stAppViewContainer"] {{ background-image: url("{bg_uri}") !important; background-repeat: no-repeat !important; background-position: center top !important; background-size: cover !important; background-attachment: fixed !important; }}</style>',
            unsafe_allow_html=True,
        )
    st.markdown(
        """
        <style>
        :root {
          --tesph-canvas:#FCFAF7; --tesph-bg:#FCFAF7; --tesph-surface:#FFFFFF; --tesph-surface-muted:#FCFAF7;
          --tesph-surface-cream:#FFF8EB; --tesph-text:#101B35; --tesph-ink:#101B35; --tesph-text-muted:#46516A;
          --tesph-ink-soft:#46516A; --tesph-text-subtle:#81786D; --tesph-ink-faint:#81786D; --tesph-border:#EAE4DA;
          --tesph-line:#EAE4DA; --tesph-border-strong:#D5CEBE; --tesph-line-strong:#D5CEBE; --tesph-brand:#D99500;
          --tesph-brand-strong:#B87500; --tesph-brand-soft:#FFE3A4; --tesph-brand-bright:#F2B32C; --tesph-amber:#D99500;
          --tesph-amber-hover:#B87500; --tesph-amber-tint:#FFF5D6; --tesph-amber-soft:#FFF3A6;
          --tesph-focus:rgba(217,149,0,.24); --tesph-success:#14833B; --tesph-success-bg:#EAF5EE;
          --tesph-warning:#D99000; --tesph-warning-bg:#FFF5D6; --tesph-error:#BD1523; --tesph-error-bg:#FFEBEB;
          --tesph-info:#356F8C; --tesph-info-bg:#EEF6FA; --tesph-risk-high:#BD1523; --tesph-risk-medium:#D99000;
          --tesph-risk-low:#14833B; --tesph-peach:#F8DEC5; --tesph-green:#EAF5EE; --tesph-radius:12px;
          --tesph-radius-sm:8px; --tesph-shadow:0 1px 3px rgba(16,27,53,.04), 0 4px 16px rgba(16,27,53,.03);
          --tesph-shadow-md:0 4px 20px rgba(16,27,53,.06);
          --tesph-transition:150ms ease; --tesph-topbar-height:4.5rem; --tesph-topbar-control-height:2.45rem;
          --tesph-topbar-notification-width:3.15rem; --tesph-topbar-profile-width:11.25rem;
          --tesph-topbar-control-gap:.75rem; --tesph-topbar-control-inset:1.35rem;
          --tesph-upload-schema-card-height:34rem;
          --tesph-sidebar-expanded-width:18.75rem;
          --tesph-sidebar-collapsed-width:5.25rem; --tesph-sidebar-toggle-size:1.6rem;
          --tesph-sidebar-toggle-top:calc(var(--tesph-topbar-height) - 3rem);
          --tesph-sidebar-toggle-expanded-left:calc(var(--tesph-sidebar-expanded-width) - 3.5rem);
          --tesph-sidebar-toggle-collapsed-left:calc(var(--tesph-sidebar-collapsed-width) - .8rem);
          --tesph-content-gutter:clamp(1rem, 2vw, 2rem);
        }

        .stApp, [data-testid="stAppViewContainer"] {
            min-height:100vh;
            background-color:#FCFAF7 !important;
            color:var(--tesph-text) !important;
        }
        html, body, [class*="css"] { font-family:Inter, "Segoe UI", Arial, sans-serif; letter-spacing:0; }
        [data-testid="stHeader"], [data-testid="stToolbar"] { background:transparent; pointer-events:none; }
        [data-testid="stToolbarActions"], [data-testid="stAppDeployButton"], [data-testid="stMainMenu"] { display:none !important; }
        .block-container { max-width:1440px !important; padding:0 var(--tesph-content-gutter) 2.5rem !important; }
        [data-testid="stElementContainer"]:has(.tesph-topbar-spacer) { margin:0 !important; padding:0 !important; }
        .tesph-topbar-spacer { display:block; height:var(--tesph-topbar-height) !important; margin:0 !important; padding:0 !important; }

        [data-testid="stMarkdownContainer"] h1 a,
        [data-testid="stMarkdownContainer"] h2 a,
        [data-testid="stMarkdownContainer"] h3 a {
         display: none !important;
        }

        section[data-testid="stSidebar"] {
            top:var(--tesph-topbar-height) !important;
            height:calc(100vh - var(--tesph-topbar-height)) !important;
            max-height:calc(100vh - var(--tesph-topbar-height)) !important;
            border-right:1px solid var(--tesph-border) !important;
            background:#FFFFFF !important;
        }
        [data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"], [data-testid="stSidebarCollapsedControl"] { display:none !important; }
        [data-testid="stSidebar"] [data-testid="stSidebarContent"],
        [data-testid="stSidebar"] [data-testid="stSidebarUserContent"],
        [data-testid="stSidebar"] > div:first-child {
            padding-top:0 !important;
            padding-bottom:.35rem !important;
            margin-top:0 !important;
        }
        [data-testid="stSidebar"] [data-testid="stSidebarContent"] {
            height:100% !important;
            min-height:0 !important;
            box-sizing:border-box !important;
        }
        [data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {
            flex:1 1 auto !important;
            min-height:0 !important;
            max-height:100% !important;
            box-sizing:border-box !important;
            overflow-y:hidden !important;
            overflow:hidden !important;
            overscroll-behavior:contain;
        }
        [data-testid="stSidebar"] [data-testid="stElementContainer"]:has(.tesph-sidebar-expanded),
        [data-testid="stSidebar"] [data-testid="stElementContainer"]:has(.tesph-sidebar-collapsed) {
            display:none !important;
        }
        [data-testid="stSidebar"]:has(.tesph-sidebar-expanded) { min-width:var(--tesph-sidebar-expanded-width) !important; width:var(--tesph-sidebar-expanded-width) !important; max-width:var(--tesph-sidebar-expanded-width) !important; display:block !important; visibility:visible !important; transform:none !important; overflow-x:hidden !important; }
        [data-testid="stSidebar"]:has(.tesph-sidebar-expanded)
[data-testid="stSidebarUserContent"] > div {
            padding-top:0 !important;
            padding-bottom:.35rem !important;
            margin-top:0 !important;
        }
        [data-testid="stSidebar"] [data-testid="stSidebarUserContent"] > [data-testid="stVerticalBlock"] {
            gap:0 !important;
        }

/* Upload card styles */
.card-header.upload-card-header {
    margin-left:-.200rem !important;
    margin-right:-.200rem !important;
    padding:.25rem 1.15rem .75rem !important;
    margin-bottom:.75rem !important;
}

        [data-testid="stSidebar"]:has(.tesph-sidebar-collapsed), [data-testid="stSidebar"][aria-expanded="false"]:not(:has(.tesph-sidebar-expanded)) { min-width:var(--tesph-sidebar-collapsed-width) !important; width:var(--tesph-sidebar-collapsed-width) !important; max-width:var(--tesph-sidebar-collapsed-width) !important; display:block !important; visibility:visible !important; transform:none !important; overflow-x:hidden !important; }
        [data-testid="stSidebar"]:has(.tesph-sidebar-collapsed) [data-testid="stSidebarContent"], [data-testid="stSidebar"]:has(.tesph-sidebar-collapsed) [data-testid="stSidebarUserContent"], [data-testid="stSidebar"][aria-expanded="false"]:not(:has(.tesph-sidebar-expanded)) [data-testid="stSidebarContent"], [data-testid="stSidebar"][aria-expanded="false"]:not(:has(.tesph-sidebar-expanded)) [data-testid="stSidebarUserContent"] { min-width:var(--tesph-sidebar-collapsed-width) !important; width:var(--tesph-sidebar-collapsed-width) !important; max-width:var(--tesph-sidebar-collapsed-width) !important; padding:0 !important; overflow-x:hidden !important; }

        div.stElementContainer:has(.tesph-topbar), .tesph-topbar { pointer-events:none; }
        .tesph-topbar { position:fixed; inset:0 0 auto 0; z-index:100; display:grid; grid-template-columns:var(--tesph-sidebar-expanded-width) minmax(0, 1fr) auto; align-items:stretch; width:auto; height:var(--tesph-topbar-height) !important; min-height:var(--tesph-topbar-height) !important; margin:0; padding:0; overflow:hidden; background:#FFFFFF !important; border-bottom:1px solid var(--tesph-border) !important; box-shadow:0 1px 3px rgba(16,27,53,.04) !important; }
        .tesph-topbar-collapsed { grid-template-columns:var(--tesph-sidebar-collapsed-width) minmax(0, 1fr) auto !important; }

        .topbar-brand { display:flex; align-items:center; gap:.65rem; min-width:0; padding:0 3rem 0 1.15rem !important; border-right:1px solid var(--tesph-border) !important; background:#FFFFFF !important; }
        .topbar-brand img { width:2.15rem !important; height:2.15rem !important; flex:0 0 2.15rem; box-sizing:border-box; object-fit:contain; padding:.16rem; border:1px solid var(--tesph-border); border-radius:.42rem !important; background:#FFFFFF; }
        .topbar-brand-name { overflow:hidden; color:#101B35 !important; font-size:.78rem !important; font-weight:800 !important; line-height:1.2; text-overflow:ellipsis; white-space:nowrap; }
        .topbar-brand-subtitle { color:#625C54 !important; font-size:.68rem !important; line-height:1.25; }
        .tesph-topbar-collapsed .topbar-brand { justify-content:flex-start !important; padding:0 0 0 .6rem !important; gap:0 !important; }
        .topbar-brand > div { min-width:0; flex:1; overflow:hidden; }
        .tesph-topbar-collapsed .topbar-brand > div { display:none !important; }
        .tesph-topbar-collapsed .topbar-brand-name,
        .tesph-topbar-collapsed .topbar-brand-subtitle { display:none !important; }
        .topbar-page { display:flex; flex-direction:column; justify-content:center; min-width:0; padding:0 1.35rem !important; background:transparent !important; }
        .topbar-breadcrumb { margin-bottom:.18rem !important; color:#625C54 !important; font-size:.67rem !important; font-weight:700 !important; letter-spacing:.045em !important; text-transform:uppercase; }
        .topbar-title { overflow:hidden; max-width:100%; color:#101B35 !important; font-size:1.05rem !important; font-weight:800 !important; line-height:1.25 !important; text-overflow:ellipsis; white-space:nowrap; }
        .topbar-right { display:flex !important; align-items:center !important; justify-content:flex-end !important; box-sizing:border-box; height:var(--tesph-topbar-height); min-width:0; gap:var(--tesph-topbar-control-gap) !important; padding:0 var(--tesph-topbar-control-inset) 0 .7rem !important; background:transparent !important; }
        .topbar-divider { align-self:center; flex:0 0 1px; width:1px; height:1.35rem !important; background:var(--tesph-border) !important; }
        .topbar-admin { display:inline-flex; align-items:center; gap:.42rem; height:2.15rem !important; box-sizing:border-box; padding:.25rem .55rem !important; border:1px solid rgba(26,18,8,.15); border-radius:.45rem !important; background:rgba(255,255,255,.5) !important; color:#1A1208; font-size:.75rem; font-weight:750 !important; line-height:1; }
        .topbar-admin-icon { display:grid; place-items:center; width:1.1rem; height:1.1rem; border-radius:50%; background:rgba(255,255,255,.65) !important; color:#3E2C0B !important; }
        .topbar-admin-icon svg { width:.78rem; height:.78rem; fill:currentColor; }
        .topbar-admin-caret { display:inline-block !important; width:0; height:0; border-left:4px solid transparent; border-right:4px solid transparent; border-top:5px solid #3E2C0B; }
        .topbar-account-divider { height:1.25rem; margin:0 .08rem; }
        .topbar-logout-slot { width:5.25rem; height:2.25rem; flex:0 0 5.25rem; }
        div.st-key-topbar_logout { position:fixed; top:1.175rem !important; right:1.35rem !important; z-index:101; width:auto !important; }
        div.st-key-topbar_logout button { display:inline-flex !important; align-items:center !important; gap:.35rem !important; min-height:2.15rem !important; padding:.35rem .72rem !important; border:1px solid rgba(26,18,8,.18) !important; border-radius:.45rem !important; background:#FFFDF8 !important; color:#5E420B !important; font-size:.74rem !important; font-weight:750 !important; line-height:1 !important; box-shadow:none !important; }
        div.st-key-topbar_logout button::before { content:"" !important; display:none !important; }
        div.st-key-topbar_logout button:hover, div.st-key-topbar_logout button:focus { border-color:rgba(26,18,8,.32) !important; background:#FFF4C8 !important; box-shadow:0 0 0 3px rgba(255,255,255,.35) !important; }
        .topbar-control-reservation { width:calc(var(--tesph-topbar-notification-width) + var(--tesph-topbar-control-gap) + var(--tesph-topbar-profile-width)); height:var(--tesph-topbar-control-height); flex:0 0 calc(var(--tesph-topbar-notification-width) + var(--tesph-topbar-control-gap) + var(--tesph-topbar-profile-width)); }
        [data-testid="stElementContainer"]:has(div.st-key-topbar_notifications),
        [data-testid="stElementContainer"]:has(div.st-key-topbar_profile),
        [data-testid="stElementContainer"]:has(div.st-key-profile_action),
        [data-testid="stElementContainer"]:has(div.st-key-logout_action) {
            position:fixed !important;
            inset:0 auto auto 0 !important;
            z-index:101 !important;
            width:0 !important;
            height:0 !important;
            min-height:0 !important;
            margin:0 !important;
            padding:0 !important;
            overflow:visible !important;
        }
        div.st-key-topbar_notifications,
        div.st-key-topbar_profile { position:fixed !important; top:calc((var(--tesph-topbar-height) - var(--tesph-topbar-control-height)) / 2) !important; z-index:101; height:var(--tesph-topbar-control-height) !important; min-height:var(--tesph-topbar-control-height) !important; margin:0 !important; padding:0 !important; }
        div.st-key-topbar_notifications { top:calc((var(--tesph-topbar-height) - var(--tesph-topbar-control-height)) / 3 + 1rem) !important; }
        div.st-key-topbar_notifications { right:calc(var(--tesph-topbar-control-inset) + var(--tesph-topbar-profile-width) + var(--tesph-topbar-control-gap)) !important; width:var(--tesph-topbar-notification-width) !important; }
        div.st-key-topbar_profile { right:var(--tesph-topbar-control-inset) !important; width:var(--tesph-topbar-profile-width) !important; }
        div.st-key-topbar_notifications button { position:relative !important; display:grid !important; place-items:center !important; box-sizing:border-box !important; width:100% !important; min-width:100% !important; height:100% !important; min-height:100% !important; margin:0 !important; padding:0 !important; border:1px solid var(--tesph-border) !important; border-radius:999px !important; background:#FFFFFF !important; color:#101B35 !important; box-shadow:none !important; overflow:visible !important; }
        div.st-key-topbar_notifications button::before { content:"" !important; position:absolute !important; inset:-.25rem !important; z-index:0 !important; border-radius:999px !important; background:rgba(217,149,0,.10) !important; opacity:0 !important; transition:opacity var(--tesph-transition) !important; pointer-events:none !important; }
        div.st-key-topbar_notifications button:hover::before { opacity:1 !important; }
        div.st-key-topbar_notifications button svg { position:relative !important; z-index:1 !important; display:block !important; width:1.25rem !important; height:1.25rem !important; margin:auto !important; color:#101B35 !important; fill:currentColor !important; transform:none !important; }
        div.st-key-topbar_notifications button > div[data-testid="stMarkdownContainer"] { position:absolute !important; width:1px !important; height:1px !important; overflow:hidden !important; clip-path:inset(50%) !important; }
        div.st-key-topbar_notifications button:hover { background:#FFF8EB !important; border-color:#E4C164 !important; box-shadow:none !important; }
        div.st-key-topbar_notifications button:focus-visible { outline:2px solid var(--tesph-brand) !important; outline-offset:2px !important; }
        div.st-key-topbar_profile button { display:flex !important; align-items:center !important; gap:.52rem !important; width:100% !important; min-width:100% !important; height:100% !important; min-height:100% !important; box-sizing:border-box !important; margin:0 !important; padding:.28rem .65rem .28rem .34rem !important; border:1px solid var(--tesph-border) !important; border-radius:999px !important; background:#FFFFFF !important; color:#101B35 !important; text-align:left !important; box-shadow:none !important; }
        div.st-key-topbar_profile button::before { display:grid; place-items:center; width:1.72rem; height:1.72rem; flex:0 0 1.72rem; border-radius:999px; background:#FFF8EB; color:#B87500; font-size:.62rem; font-weight:850; line-height:1; }
        div.st-key-topbar_profile button > div[data-testid="stMarkdownContainer"] { display:flex !important; flex:1 1 auto !important; flex-direction:column !important; justify-content:center !important; min-width:0 !important; line-height:1.05 !important; }
        div.st-key-topbar_profile button p { overflow:hidden; margin:0 !important; text-overflow:ellipsis; white-space:nowrap; }
        div.st-key-topbar_profile button p:first-child { color:#101B35 !important; font-size:.72rem !important; font-weight:850 !important; line-height:1.08 !important; }
        div.st-key-topbar_profile button p:last-child { color:#625C54 !important; font-size:.54rem !important; font-weight:650 !important; line-height:1.05 !important; }
        div.st-key-topbar_profile button::after { content:""; width:.44rem; height:.44rem; flex:0 0 .44rem; border-right:1.8px solid #625C54; border-bottom:1.8px solid #625C54; transform:rotate(45deg) translateY(-1px); }
        div.st-key-topbar_profile button:hover { background:#FFF8EB !important; border-color:#E4C164 !important; box-shadow:0 0 0 3px rgba(217,149,0,.12) !important; }
        div.st-key-topbar_profile button:focus-visible { outline:2px solid var(--tesph-brand) !important; outline-offset:2px !important; }
        [data-testid="stElementContainer"]:has(.topbar-panel) { position:fixed !important; inset:0 auto auto 0 !important; z-index:103 !important; width:0 !important; height:0 !important; min-height:0 !important; margin:0 !important; padding:0 !important; overflow:visible !important; pointer-events:none !important; }
        [data-testid="stElementContainer"]:has(.topbar-panel) [data-testid="stMarkdownContainer"] { width:0 !important; height:0 !important; overflow:visible !important; }
        .topbar-panel { position:fixed; top:calc(var(--tesph-topbar-height) + .45rem); z-index:103; width:min(22rem, calc(100vw - 2rem)); max-height:calc(100vh - var(--tesph-topbar-height) - 1rem); overflow-y:auto; overscroll-behavior:contain; padding:.55rem; border:1px solid var(--tesph-border); border-radius:.5rem; background:#FBFCFC; box-shadow:0 18px 42px rgba(32,24,12,.18); pointer-events:auto; }
        .topbar-panel-notifications { right:calc(var(--tesph-topbar-control-inset) + var(--tesph-topbar-profile-width) + var(--tesph-topbar-control-gap)); }
        .topbar-panel-profile { right:var(--tesph-topbar-control-inset); width:min(21rem, calc(100vw - 2rem)); min-height:12.6rem; padding:1rem 1.05rem 6.25rem; border-radius:.9rem; background:#FFFFFF; box-shadow:0 14px 30px rgba(32,24,12,.14); }
        .topbar-profile-head { display:flex; align-items:center; gap:.85rem; min-width:0; padding:.15rem .1rem .85rem; border-bottom:1px solid #E8E0D5; }
        .topbar-profile-avatar { display:grid; place-items:center; width:3rem; height:3rem; flex:0 0 3rem; border-radius:999px; background:#FFF8E8; color:#D9980F; font-size:.95rem; font-weight:850; }
        .topbar-profile-name { overflow:hidden; color:#252525; font-size:1rem; font-weight:850; line-height:1.2; text-overflow:ellipsis; white-space:nowrap; }
        .topbar-profile-role { margin-top:.2rem; color:#625C54; font-size:.86rem; line-height:1.25; }
        .topbar-panel-title { margin:.25rem .35rem .5rem; font-weight:800; color:#252525; }
        .topbar-empty { margin:.25rem .35rem; color:var(--tesph-text-muted); font-size:.82rem; line-height:1.4; }
        .topbar-notification-item { padding:.65rem .7rem; border:1px solid #EFEDEB; border-radius:.45rem; background:#FFFFFF; margin:.35rem 0; }
        .topbar-notification-head { display:flex; justify-content:space-between; gap:.75rem; color:#252525; font-size:.82rem; font-weight:800; }
        .topbar-notification-copy { margin:.25rem 0 0 !important; color:var(--tesph-text-muted) !important; font-size:.75rem !important; line-height:1.35 !important; }
        .topbar-notification-time { color:#81786D; font-size:.7rem; white-space:nowrap; }
        div.st-key-profile_action button,
        div.st-key-logout_action button { justify-content:center !important; min-height:2.50rem !important; padding:.45rem .65rem !important; border:1px solid #F6F1E8 !important; border-radius:.6rem !important; background:#FFFFFF !important; color:#3D3832 !important; text-align:center !important; font-size:.92rem !important; font-weight:500 !important; box-shadow:0 6px 16px rgba(32,24,12,.025) !important; }
        div.st-key-profile_action button:hover,
        div.st-key-logout_action button:hover { background:#FEF7E7 !important; border-color:#F1D28B !important; }
        div.st-key-profile_action,
        div.st-key-logout_action { position:fixed !important; right:calc(var(--tesph-topbar-control-inset) + 1.05rem) !important; z-index:104 !important; width:min(18.9rem, calc(100vw - 4.1rem)) !important; margin:0 !important; padding:0 !important; }
        div.st-key-profile_action { top:calc(var(--tesph-topbar-height) + 6.5rem) !important; }
        div.st-key-logout_action { top:calc(var(--tesph-topbar-height) + 9.5rem) !important; }

        div.st-key-tesph_sidebar_toggle_expanded, div.st-key-tesph_sidebar_toggle_collapsed { width:var(--tesph-sidebar-toggle-size) !important; min-width:var(--tesph-sidebar-toggle-size) !important; }
        div.st-key-tesph_sidebar_toggle_expanded { position:fixed !important; top:var(--tesph-sidebar-toggle-top) !important; left:var(--tesph-sidebar-toggle-expanded-left) !important; z-index:102 !important; margin:0 !important; }
        div.st-key-tesph_sidebar_toggle_collapsed { position:fixed !important; top:var(--tesph-sidebar-toggle-top) !important; left:var(--tesph-sidebar-toggle-collapsed-left) !important; z-index:102 !important; width:var(--tesph-sidebar-toggle-size) !important; min-width:var(--tesph-sidebar-toggle-size) !important; margin:0 !important; }
        div.st-key-tesph_sidebar_toggle_expanded button, div.st-key-tesph_sidebar_toggle_collapsed button { display:grid !important; place-items:center !important; width:var(--tesph-sidebar-toggle-size) !important; min-width:var(--tesph-sidebar-toggle-size) !important; height:var(--tesph-sidebar-toggle-size) !important; min-height:var(--tesph-sidebar-toggle-size) !important; padding:0 !important; border:#c78616 !important; border-radius:.42rem !important; background:rgba(255, 212, 138, 0.35) !important; color:#FFFFFF !important; font-size:.8rem !important; font-weight:800 !important; line-height:1 !important; box-shadow:none !important; }
        div.st-key-tesph_sidebar_toggle_expanded button [data-testid="stMarkdownContainer"], div.st-key-tesph_sidebar_toggle_collapsed button [data-testid="stMarkdownContainer"] { display:none !important; }
        div.st-key-tesph_sidebar_toggle_expanded button svg, div.st-key-tesph_sidebar_toggle_collapsed button svg { width:1rem !important; height:1rem !important; }
        div.st-key-tesph_sidebar_toggle_collapsed button { border-color: #c78616 !important; background: rgba(255, 212, 138, 0.35) !important; color: #FFFFFF !important; }
        div.st-key-tesph_sidebar_toggle_expanded button:hover, div.st-key-tesph_sidebar_toggle_collapsed button:hover { border-color:#a36e14 !important; background:rgba(280, 240, 138, 0.35) !important; }
        div.st-key-tesph_sidebar_toggle_collapsed button:hover { border-color:#a36e14 !important; background: rgba(280, 240, 138, 0.35) !important; }

        [data-testid="stSidebar"]:has(.tesph-sidebar-expanded) .nav-section {
            margin:.75rem .4rem .64rem !important;
            color:#625C54 !important;
            font-size:.68rem !important;
            font-weight:900 !important;
            line-height:1.2 !important;
            text-transform:uppercase;
            letter-spacing:.075em !important;
        }
        [data-testid="stSidebar"]:has(.tesph-sidebar-expanded) .nav-section-first {
            margin-top:0 !important;
        }
        [data-testid="stSidebar"]:has(.tesph-sidebar-expanded)
        [data-testid="stElementContainer"]:has(.nav-section) {
            padding-top:0 !important;
        }
        .nav-gate-note { margin:.25rem .5rem !important; padding:.35rem .5rem !important; border:1px solid var(--tesph-border) !important; border-left:3px solid var(--tesph-info) !important; border-radius:.45rem !important; background:var(--tesph-info-bg) !important; color:#305D72 !important; font-size:.70rem !important; line-height:1.3 !important; }
        [data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stPageLink-NavLink"] { display:flex !important; align-items:center !important; box-sizing:border-box !important; width: calc(100% - 0rem) !important;
        max-width: calc(100% - 0.20rem) !important;
        min-height:2rem !important;
        margin: .15rem .1rem !important;
        padding: .15rem .56rem !important;border:1px solid transparent !important; border-radius:.45rem !important; color:var(--tesph-text-muted) !important; font-size:.88rem !important; font-weight:500 !important; line-height:1.50 !important; opacity:1 !important; transition:background var(--tesph-transition), border-color var(--tesph-transition), color var(--tesph-transition), transform var(--tesph-transition); }
        [data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] * { color:inherit !important; opacity:1 !important; }
        [data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] svg { stroke:currentColor !important; }
        [data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stPageLink-NavLink"]:hover { border-color:#E8D6A6 !important; background:#FFF8E2 !important; color:var(--tesph-text) !important; transform:translateX(1px); }
        [data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [aria-current="page"] { border-color:#E4C164 !important; background:#FFF4C8 !important; color:var(--tesph-text) !important; font-weight:750 !important; }
        [data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [aria-current="page"]::before { content:""; position:absolute; left:0; top:50%; transform:translateY(-50%); width:3px !important; height:1.25rem !important; border-radius:0 4px 4px 0; background:var(--tesph-brand-strong) !important; }
        [data-testid="stSidebar"]:has(.tesph-sidebar-collapsed) .nav-section, [data-testid="stSidebar"]:has(.tesph-sidebar-collapsed) .nav-gate-note { display:none !important; }
        .tesph-rail-group-start { display:none; }
        [data-testid="stSidebar"]:has(.tesph-sidebar-collapsed) .tesph-rail-group-start { display:block; height:.18rem; }
        [data-testid="stSidebar"]:has(.tesph-sidebar-collapsed) [data-testid="stPageLink-NavLink"] { justify-content:center !important; width:2.35rem !important; min-width:2.75rem !important; height:2.75rem !important; min-height:2.75rem !important; margin:.16rem 0 .16rem .35rem !important; padding:0 0 0 0!important; border-radius:.6rem !important; overflow:hidden !important; color:#625C54 !important; transform:none !important; }
        [data-testid="stSidebar"]:has(.tesph-sidebar-collapsed) [data-testid="stPageLink-NavLink"] * { margin:0 !important; }
        [data-testid="stSidebar"]:has(.tesph-sidebar-collapsed) [data-testid="stPageLink-NavLink"] svg { width:1.25rem !important; height:1.25rem !important; flex:0 0 1.25rem !important; color:inherit !important; fill:currentColor !important; stroke:currentColor !important; }
        [data-testid="stSidebar"]:has(.tesph-sidebar-collapsed) [data-testid="stPageLink-NavLink"] span { color:inherit !important; }
        [data-testid="stSidebar"]:has(.tesph-sidebar-collapsed) [data-testid="stPageLink-NavLink"] span:not(:first-child), [data-testid="stSidebar"]:has(.tesph-sidebar-collapsed) [data-testid="stPageLink-NavLink"] p, [data-testid="stSidebar"]:has(.tesph-sidebar-collapsed) [data-testid="stPageLink-NavLink"] div:not(:first-child), [data-testid="stSidebar"]:has(.tesph-sidebar-collapsed) [data-testid="stPageLink-NavLink"] [data-testid="stMarkdownContainer"] { position:absolute !important; width:1px !important; height:1px !important; overflow:hidden !important; clip:rect(0 0 0 0) !important; white-space:nowrap !important; }
        [data-testid="stSidebar"]:has(.tesph-sidebar-collapsed) [data-testid="stPageLink-NavLink"]:hover,
        [data-testid="stSidebar"]:has(.tesph-sidebar-collapsed) [data-testid="stPageLink-NavLink"][aria-current="page"] { margin-left:.35rem !important; transform:none !important; }
        [data-testid="stSidebar"]:has(.tesph-sidebar-collapsed) [aria-current="page"] { border-color:#E4C164 !important; background:#FFF4C8 !important; color:#3D3832 !important; box-shadow:inset 0 0 0 1px rgba(183,121,8,.18) !important; }
        [data-testid="stSidebar"]:has(.tesph-sidebar-collapsed) [aria-current="page"]::before { display:none !important; }

        h1, h2, h3, h4, h5, h6, .section-title, .card-title, .empty-title, .state-title { color:var(--tesph-text) !important; letter-spacing:0 !important; }
        [data-testid="stCaptionContainer"], .section-description, .card-subtitle, .empty-copy, .state-copy, .file-meta, .schema-copy, .upload-zone-copy { color:var(--tesph-text-muted) !important; }
        .section-title { margin:1.65rem 0 .12rem !important; color:#1F1F1F !important; font-size:1.55rem !important; line-height:.25 !important; font-weight:700 !important; }
        .section-description { max-width:72rem; margin:0 0 .7rem !important; color:#6B6259 !important; font-size:.82rem !important; line-height:1.45 !important; }
        [data-testid="stVerticalBlockBorderWrapper"] { border:1px solid var(--tesph-border) !important; border-radius:var(--tesph-radius) !important; background:var(--tesph-surface) !important; box-shadow:var(--tesph-shadow); }
        .card-header { display:flex; justify-content:space-between; align-items:flex-start; gap:1rem; padding:1rem 1.15rem !important; border-bottom:1px solid var(--tesph-border) !important; }
        .card-title {
            margin:0;
            color:#1F1F1F !important;
            font-size:1.55rem !important;
            font-weight:700 !important;
            line-height:.25 !important;
        }
        .card-subtitle { margin:.16rem 0 0; color:var(--tesph-text-muted) !important; font-size:.75rem; }
        .category-mix-card { overflow:hidden; border:1px solid #E4DDD2 !important; border-radius:0 !important; background:#FFFFFF !important; box-shadow:none !important; }
        .category-mix-body { display:grid; grid-template-columns:minmax(7.5rem, .85fr) minmax(10rem, 1fr); align-items:center; gap:1.05rem; min-height:360px; padding:1.15rem 1rem !important; }
        .category-mix-donut { width:min(11.5rem, 100%); aspect-ratio:1; border-radius:50%; position:relative; justify-self:center; box-shadow:inset 0 0 0 1px rgba(32,24,12,.04); }
        .category-mix-donut::after { content:""; position:absolute; inset:24%; border-radius:50%; background:var(--tesph-surface); box-shadow:0 0 0 1px rgba(32,24,12,.03); }
        .category-mix-legend { display:flex; flex-direction:column; gap:.62rem; min-width:0; }
        .category-mix-row { display:grid; grid-template-columns:.65rem minmax(0, 1fr) auto; align-items:start; gap:.55rem; color:var(--tesph-text-muted) !important; font-size:.84rem !important; line-height:1.25 !important; }
        .category-mix-dot { width:.58rem; height:.58rem; margin-top:.23rem; border-radius:.2rem; }
        .category-mix-name { min-width:0; overflow-wrap:anywhere; }
        .category-mix-share { color:var(--tesph-text) !important; font-family:"SFMono-Regular", Consolas, "Liberation Mono", monospace; font-size:.82rem !important; font-weight:700 !important; white-space:nowrap; }
        .priority-list { display:flex; flex-direction:column; overflow:hidden; box-sizing:border-box; border:0px solid var(--tesph-border) !important; border-radius:0 !important; background:var(--tesph-surface) !important; box-shadow:none !important; }
        .priority-row { display:flex; flex:1 1 0; align-items:center; justify-content:space-between; gap:1rem; min-height:0; padding:.82rem 1.05rem !important; border-bottom:1px solid var(--tesph-border) !important; }
        .priority-item { min-width:0; }
        .priority-product { overflow:hidden; color:var(--tesph-text) !important; font-size:.9rem !important; font-weight:400 !important; line-height:1.22 !important; text-overflow:ellipsis; white-space:nowrap; }
        .priority-units { margin-top:.14rem; color:var(--tesph-text-subtle) !important; font-size:.78rem !important; font-family:"SFMono-Regular", Consolas, "Liberation Mono", monospace; line-height:1.2 !important; }
        .priority-badge { flex:0 0 auto; display:inline-flex; align-items:center; justify-content:center; max-width:8rem; min-height:1.5rem; padding:.22rem .52rem !important; border:1px solid #E9C9AA !important; border-radius:.45rem !important; background:#F7DEC5 !important; color:#805127 !important; font-size:.7rem !important; font-weight:750 !important; line-height:1 !important; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
        .priority-note { margin:0 !important; padding:.9rem 1.05rem 1rem !important; color:var(--tesph-text-subtle) !important; font-size:.78rem !important; line-height:1.35 !important; }
        .kpi-card {
            min-height:6.8rem !important;
            padding:1.1rem 1.15rem !important;
            border:1px solid var(--tesph-border) !important;
            border-radius:var(--tesph-radius) !important;
            background:#FFFFFF !important;
            box-shadow:var(--tesph-shadow);
            display:flex !important;
            flex-direction:column !important;
            justify-content:space-between !important;
            transition:transform var(--tesph-transition), box-shadow var(--tesph-transition);
        }
        .kpi-card:hover { transform:translateY(-1px); box-shadow:var(--tesph-shadow-md); }
        .kpi-header { display:flex; align-items:center; gap:.65rem; }
        .kpi-icon-badge { display:flex; align-items:center; justify-content:center; width:2.2rem; height:2.2rem; border-radius:8px; background:#FFF8EB; color:#D99500; font-size:1.15rem; flex-shrink:0; }
        .kpi-label { color:var(--tesph-text-muted) !important; font-size:.74rem !important; font-weight:700 !important; letter-spacing:.02em !important; text-transform:uppercase; }
        .kpi-skeleton { width:4.8rem; height:1.55rem; margin-top:.75rem; border-radius:.25rem; background:#EEE8DE !important; }
        .kpi-value { margin:.35rem 0 .2rem !important; color:var(--tesph-text) !important; font-size:clamp(1.35rem, 1.8vw, 1.65rem) !important; font-weight:800 !important; line-height:1.2 !important; }
        .kpi-subtext { color:#81786D !important; font-size:.72rem !important; display:flex; align-items:center; gap:.3rem; }
        .kpi-info-icon { display:inline-flex; align-items:center; justify-content:center; width:.9rem; height:.9rem; border-radius:50%; background:#F0EDE8; color:#81786D; font-size:.62rem; font-weight:700; cursor:help; }
        .empty-panel { display:flex; flex-direction:column; align-items:center; justify-content:center; min-height:16rem !important; padding:3rem 1.5rem; border:1px dashed var(--tesph-border-strong) !important; border-radius:var(--tesph-radius) !important; background:var(--tesph-surface) !important; text-align:center; }
        .empty-icon { display:grid; place-items:center; width:3rem; height:3rem; border-radius:var(--tesph-radius) !important; background:var(--tesph-brand-soft) !important; color:var(--tesph-warning) !important; font-size:1.25rem; }
        .empty-title { margin:1rem 0 .4rem; color:var(--tesph-text) !important; font-size:1.05rem; font-weight:700; }
        .empty-copy { max-width:25rem; margin:0; color:var(--tesph-text-muted) !important; font-size:.85rem; line-height:1.5; }
        .status-badge { display:inline-flex; align-items:center; gap:.3rem; border:1px solid var(--tesph-border); border-radius:999px !important; padding:.22rem .55rem; font-size:.72rem; font-weight:700 !important; }
        .badge-high, .badge-urgent { background:#FFEBEB !important; color:#BD1523 !important; border-color:#F5BCBC !important; }
        .badge-medium, .badge-consider, .badge-monitor { background:#FFF5D6 !important; color:#B87500 !important; border-color:#F5D98A !important; }
        .badge-low, .badge-safe, .badge-enough { background:#EAF5EE !important; color:#14833B !important; border-color:#B9D9C1 !important; }
        .badge-neutral, .badge-no-demand { background:#F0F1F5 !important; color:#46516A !important; border-color:#D5D8E2 !important; }

        .hero-header-container { display:flex; justify-content:space-between; align-items:center; gap:1rem; padding:0.85rem 0 1.15rem 0; margin-bottom:0.35rem; }
        .hero-header-left { display:flex; align-items:center; gap:1rem; }
        .hero-header-icon { display:flex; align-items:center; justify-content:center; width:2.85rem; height:2.85rem; border-radius:12px; background:linear-gradient(135deg, #F2B32C 0%, #D99500 100%); color:#FFFFFF; font-size:1.35rem; flex-shrink:0; box-shadow:0 4px 12px rgba(217, 149, 0, 0.22); }
        .hero-header-tag { color:#81786D; font-size:0.68rem; font-weight:800; letter-spacing:0.08em; text-transform:uppercase; margin-bottom:0.15rem; }
        .hero-header-title { margin:0 !important; color:#101B35 !important; font-size:1.65rem !important; font-weight:800 !important; line-height:1.2 !important; }
        .hero-header-subtitle { margin:0.25rem 0 0 0 !important; color:#46516A !important; font-size:0.84rem !important; line-height:1.4 !important; }
        .hero-header-right { display:flex; align-items:center; }
        .coverage-pill { display:inline-flex; align-items:center; gap:0.45rem; padding:0.45rem 0.95rem; border:1px solid var(--tesph-border); border-radius:8px; background:#FFFFFF; color:#46516A; font-size:0.78rem; font-weight:600; box-shadow:var(--tesph-shadow); }

        .filter-panel-box { padding:1rem 1.25rem; border:1px solid var(--tesph-border); border-radius:var(--tesph-radius); background:#FFFFFF; box-shadow:var(--tesph-shadow); margin-bottom:1rem; }
        .filter-panel-header { display:flex; align-items:center; gap:0.5rem; margin-bottom:0.75rem; color:#101B35; font-size:0.95rem; font-weight:700; }

        .highlights-banner { padding:0.95rem 1.25rem; border:1px solid #E8D6A6; border-left:4px solid var(--tesph-brand); border-radius:var(--tesph-radius); background:#FFFBF0; margin-bottom:1rem; display:flex; justify-content:space-between; align-items:center; gap:1rem; }
        .highlights-banner-title { color:#101B35; font-size:0.9rem; font-weight:750; margin-bottom:0.25rem; display:flex; align-items:center; gap:0.45rem; }
        .highlights-banner-text { color:#46516A; font-size:0.82rem; line-height:1.45; }

        .review-banner { padding:0.95rem 1.25rem; border:1px solid #E8D6A6; border-radius:var(--tesph-radius); background:#FFFBF0; margin-bottom:1rem; display:flex; align-items:flex-start; gap:0.75rem; }
        .review-banner-icon { color:var(--tesph-brand); font-size:1.25rem; flex-shrink:0; margin-top:0.1rem; }
        .review-banner-title { color:#101B35; font-size:0.9rem; font-weight:750; margin-bottom:0.2rem; }
        .review-banner-text { color:#46516A; font-size:0.82rem; line-height:1.45; }

        .progress-step-container { display:flex; align-items:flex-start; justify-content:space-between; padding:1.15rem 1.5rem; border:1px solid var(--tesph-border); border-radius:var(--tesph-radius); background:#FFFFFF; box-shadow:var(--tesph-shadow); margin-bottom:1.25rem; }
        .progress-step { display:flex; flex-direction:column; align-items:center; text-align:center; gap:0.35rem; flex:1; }
        .progress-step-circle { display:flex; align-items:center; justify-content:center; width:2.4rem; height:2.4rem; border-radius:50%; border:2px solid var(--tesph-border); background:#FFFFFF; color:#81786D; font-size:0.85rem; font-weight:750; transition:all var(--tesph-transition); }
        .progress-step-circle.active { border-color:var(--tesph-brand); background:var(--tesph-brand-soft); color:var(--tesph-brand-strong); }
        .progress-step-circle.completed { border-color:var(--tesph-success); background:var(--tesph-success-bg); color:var(--tesph-success); }
        .progress-step-label { font-size:0.82rem; font-weight:750; color:#101B35; }
        .progress-step-sublabel { font-size:0.72rem; color:#625C54; }
        .progress-connector { flex:1; height:2px; background:var(--tesph-border); margin-top:1.2rem; }
        .progress-connector.completed { background:var(--tesph-success); }

        .movement-card { padding:0.95rem 1.1rem; border:1px solid var(--tesph-border); border-radius:var(--tesph-radius); background:#FFFFFF; box-shadow:var(--tesph-shadow); display:flex; flex-direction:column; gap:0.35rem; }
        .movement-fast { border-left:3.5px solid #14833B !important; }
        .movement-regular { border-left:3.5px solid #D99500 !important; }
        .movement-slow { border-left:3.5px solid #D99000 !important; }
        .movement-none { border-left:3.5px solid #9B9BAD !important; }
        .movement-count { font-size:1.65rem; font-weight:800; color:#101B35; line-height:1.1; }
        .movement-label { font-size:0.75rem; font-weight:700; color:#46516A; display:flex; align-items:center; gap:0.35rem; }

        .how-card { padding:1.15rem 1.25rem; border:1px solid var(--tesph-border); border-radius:var(--tesph-radius); background:#FFFFFF; box-shadow:var(--tesph-shadow); margin-bottom:1rem; }
        .how-card-title { margin:0 0 0.35rem; font-size:0.95rem; font-weight:750; color:#101B35; display:flex; align-items:center; gap:0.45rem; }
        .how-card-desc { margin:0 0 0.85rem; font-size:0.78rem; color:#625C54; }
        .how-row { display:flex; align-items:flex-start; gap:0.75rem; padding:0.65rem 0; border-bottom:1px solid var(--tesph-border); }
        .how-row:last-child { border-bottom:none; }
        .how-row-icon { font-size:1.15rem; color:var(--tesph-brand); flex-shrink:0; margin-top:0.1rem; }
        .how-row-title { font-size:0.82rem; font-weight:750; color:#101B35; }
        .how-row-text { font-size:0.75rem; color:#625C54; line-height:1.35; }

        .summary-card-tint { padding:1.1rem 1.25rem; border:1px solid var(--tesph-border); border-radius:var(--tesph-radius); background:#FFFFFF; box-shadow:var(--tesph-shadow); transition:transform var(--tesph-transition), box-shadow var(--tesph-transition); }
        .summary-card-tint:hover { transform:translateY(-1px); box-shadow:var(--tesph-shadow-md); }
        .summary-card-tint-red { background:linear-gradient(180deg, #FFFFFF 60%, #FFF5F5 100%) !important; border-color:#F5BCBC !important; }
        .summary-card-tint-amber { background:linear-gradient(180deg, #FFFFFF 60%, #FFFBF0 100%) !important; border-color:#F5D98A !important; }
        .summary-card-tint-blue { background:linear-gradient(180deg, #FFFFFF 60%, #F5F8FF 100%) !important; border-color:#C8D8FA !important; }
        .summary-card-tint-green { background:linear-gradient(180deg, #FFFFFF 60%, #F2FAF5 100%) !important; border-color:#B9D9C1 !important; }
        .summary-card-tint-neutral { background:linear-gradient(180deg, #FFFFFF 60%, #F8F9FA 100%) !important; border-color:#D5D8E2 !important; }

        .action-banner { display:flex; align-items:center; justify-content:space-between; gap:1rem; padding:1.15rem 1.5rem; border:1px solid var(--tesph-border); border-radius:var(--tesph-radius); background:#FFFFFF; box-shadow:var(--tesph-shadow); margin-top:1.25rem; }
        .action-banner-left { display:flex; align-items:center; gap:0.85rem; }
        .action-banner-icon { font-size:1.45rem; color:var(--tesph-brand); flex-shrink:0; }
        .action-banner-title { font-size:0.95rem; font-weight:750; color:#101B35; margin-bottom:0.15rem; }
        .action-banner-desc { font-size:0.8rem; color:#625C54; }

        .sidebar-tagline-box {
            margin-top:auto !important;
            padding:1.1rem 0.85rem 0.5rem !important;
            border-top:1px solid var(--tesph-border) !important;
            display:flex !important;
            align-items:center !important;
            gap:0.5rem !important;
            color:#625C54 !important;
            font-size:0.75rem !important;
            font-weight:600 !important;
        }
        .sidebar-tagline-icon {
            display:flex !important;
            align-items:center !important;
            justify-content:center !important;
            width:1.45rem !important;
            height:1.45rem !important;
            border-radius:4px !important;
            background:#FFF8EB !important;
            color:#D99500 !important;
            font-size:0.85rem !important;
            font-weight:800 !important;
            flex-shrink:0 !important;
        }

        .data-status { display:inline-flex; align-self:center; align-items:center; box-sizing:border-box; gap:.43rem; height:2.15rem !important; padding:0 .7rem !important; border:1px solid rgba(26,18,8,.18) !important; border-radius:var(--tesph-radius-sm); background:rgba(255,255,255,.56) !important; color:#1A1208 !important; font-size:.74rem !important; font-weight:750 !important; white-space:nowrap; }
        .data-dot { width:.5rem !important; height:.5rem !important; border-radius:50%; }
        .status-empty .data-dot { background:#C8C4BC; }
        .status-processing .data-dot { background:#D4904A; animation:tesph-pulse 1.2s infinite; }
        .status-ready .data-dot { background:var(--tesph-success); }
        .topbar-right .data-status.status-ready { position:relative; left:-1.20rem; gap:.45rem; padding:0 .8rem !important; border-color:#B9D9C1 !important; border-radius:999px !important; background:#EAF5EC !important; color:#285C37 !important; box-shadow:0 1px 2px rgba(32,94,53,.08); }
        .topbar-right .status-ready .data-dot { display:grid; place-items:center; width:1rem !important; height:1rem !important; background:#3F8B56; }
        .topbar-right .status-ready .data-dot::after { content:"\2713"; color:#FFFFFF; font-size:.62rem; font-weight:800; line-height:1; }
        @keyframes tesph-pulse { 0%,100% { opacity:1; } 50% { opacity:.35; } }

        .stButton > button, [data-testid="stFormSubmitButton"] > button, [data-testid="stFileUploaderDropzone"] button { min-height:2.45rem; border-radius:var(--tesph-radius-sm) !important; font-size:.84rem; font-weight:600; transition:background var(--tesph-transition), border-color var(--tesph-transition), box-shadow var(--tesph-transition); }
        .stButton > button:focus, [data-testid="stFormSubmitButton"] > button:focus, [data-testid="stTextInput"] [data-baseweb="input"]:focus-within, [data-testid="stNumberInput"] [data-baseweb="input"]:focus-within, [data-testid="stDateInput"] [data-baseweb="input"]:focus-within, [data-testid="stFileUploaderDropzone"] button:focus { box-shadow:0 0 0 3px var(--tesph-focus) !important; }
        [data-testid="stFormSubmitButton"] > button, .stButton > button[kind="primary"] { border-color:var(--tesph-brand) !important; background:var(--tesph-brand) !important; color:#1A1208 !important; }
        [data-testid="stFormSubmitButton"] > button:hover, .stButton > button[kind="primary"]:hover { border-color:var(--tesph-brand-strong) !important; background:var(--tesph-brand-strong) !important; color:#FFFFFF !important; }
        .stButton > button[kind="secondary"], [data-testid="stFileUploaderDropzone"] button { border-color:var(--tesph-border-strong) !important; background:var(--tesph-surface) !important; color:var(--tesph-text) !important; }
        .stButton > button[kind="secondary"]:hover, [data-testid="stFileUploaderDropzone"] button:hover { border-color:var(--tesph-brand) !important; background:var(--tesph-brand-soft) !important; }
        .stButton > button:disabled { background:#EEE9DF !important; border-color:var(--tesph-border) !important; color:var(--tesph-text-subtle) !important; opacity:1 !important; }
        [data-testid="stTextInput"] label, [data-testid="stTextInput"] label span, [data-testid="stNumberInput"] label, [data-testid="stDateInput"] label, [data-testid="stCheckbox"] label { color:var(--tesph-text-muted) !important; font-size:.76rem !important; font-weight:700 !important; }
        [data-testid="stTextInput"] [data-baseweb="input"], [data-testid="stNumberInput"] [data-baseweb="input"], [data-testid="stDateInput"] [data-baseweb="input"] { min-height:2.625rem; border:1px solid var(--tesph-border-strong) !important; border-radius:var(--tesph-radius-sm) !important; background:var(--tesph-surface) !important; box-shadow:none !important; }
        [data-testid="stTextInput"] input, [data-testid="stNumberInput"] input, [data-testid="stDateInput"] input { background:#FFFFFF !important; color:var(--tesph-text) !important; -webkit-text-fill-color:var(--tesph-text) !important; }
        [data-testid="stTextInput"] input::placeholder { color:#827A70 !important; opacity:1 !important; -webkit-text-fill-color:#827A70 !important; }
        [data-testid="stTextInput"] button { color:var(--tesph-text-muted) !important; }
        [data-testid="stTextInput"] button:hover { color:var(--tesph-text) !important; background:var(--tesph-brand-soft) !important; }
        :is([data-testid="stForm"], [data-testid="stVerticalBlockBorderWrapper"]):not(:where(
            [class*="st-key-display_panel_"], [class*="st-key-display_panel_"] *
        )) { background:#FFFFFF !important; }

        .block-container:has(.login-spacer) { padding-top:0 !important; padding-bottom:.5rem !important; }
        .login-spacer { height:clamp(.15rem, 1vh, .5rem) !important; }
        .login-brand { display:flex; flex-direction:column; align-items:center; text-align:center; margin-bottom:clamp(.55rem, 1.5vh, 1rem) !important; }
        .login-brand img { width:min(9rem, 17vh) !important; height:min(9rem, 17vh) !important; object-fit:contain; padding:.42rem; border:1px solid var(--tesph-border) !important; border-radius:.75rem !important; background:#FFFFFF; box-shadow:0 10px 28px rgba(55,43,22,.08); }
        .login-title { margin:clamp(.35rem, 1vh, .65rem) 0 .15rem !important; color:var(--tesph-text) !important; font-size:clamp(1.45rem, 4vh, 2rem) !important; font-weight:750 !important; line-height:1.12 !important; }
        .login-subtitle { max-width:22rem; margin:0 auto !important; color:var(--tesph-text-muted) !important; font-size:clamp(.8rem, 2vh, .92rem) !important; line-height:1.3 !important; }
        .login-form-heading, .login-form-note { display:none; }
        .login-forgot-wrap { position:relative; top:-.35rem; display:flex; height:2rem; min-height:2rem; align-items:center; justify-content:flex-end; }
        .login-forgot-link { display:inline-flex; align-items:center; height:2rem; color:#D9980F !important; font-size:.82rem; font-weight:700; line-height:1; text-decoration:none !important; cursor:pointer; white-space:nowrap; }
        .login-forgot-link:hover, .login-forgot-link:focus { color:#B77908 !important; text-decoration:underline !important; }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) { border:1px solid var(--tesph-border) !important; border-radius:.75rem !important; box-shadow:0 14px 40px rgba(42,31,12,.08) !important; }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) > div { padding:clamp(.85rem, 2.2vh, 1.5rem) !important; }
        [data-testid="stElementContainer"]:has(.two-factor-verification-anchor) { display:none !important; }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.two-factor-verification-anchor) > div { padding-top:0 !important; }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.two-factor-verification-anchor) [data-testid="stVerticalBlock"] { gap:0 !important; }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-testid="stForm"] { border:0 !important; padding:0 !important; }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor):has(h3):has([data-testid="stTextInput"]) h3,
        [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor):has(h3):has([data-testid="stTextInput"]) [data-testid="stCaptionContainer"] { text-align:center !important; }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.two-factor-verification-anchor) h1,
        [data-testid="stVerticalBlockBorderWrapper"]:has(.two-factor-verification-anchor) h2,
        [data-testid="stVerticalBlockBorderWrapper"]:has(.two-factor-verification-anchor) h3 { margin-top:0 !important; }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-testid="stElementContainer"]:has(.login-options-anchor) + [data-testid="stHorizontalBlock"] { align-items:center !important; min-height:2rem !important; margin-top:-.2rem !important; margin-bottom:.85rem !important; }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-testid="stElementContainer"]:has(.login-options-anchor) + [data-testid="stHorizontalBlock"] [data-testid="stColumn"] { display:flex !important; align-items:center !important; }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-testid="stElementContainer"]:has(.login-options-anchor) + [data-testid="stHorizontalBlock"] [data-testid="stColumn"]:last-child { justify-content:flex-end !important; }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-testid="stElementContainer"]:has(.login-options-anchor) + [data-testid="stHorizontalBlock"] [data-testid="stElementContainer"]:has([data-testid="stCheckbox"]) { margin:0 !important; }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-testid="stElementContainer"]:has(.login-options-anchor) + [data-testid="stHorizontalBlock"] [data-testid="stCheckbox"] { height:2rem !important; min-height:1rem !important; display:flex !important; align-items:center !important; }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-testid="stElementContainer"]:has(.login-options-anchor) + [data-testid="stHorizontalBlock"] [data-testid="stCheckbox"] label { display:flex !important; align-items:center !important; height:2rem !important; min-height:2rem !important; padding:0 !important; }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-testid="stElementContainer"]:has(.login-options-anchor) + [data-testid="stHorizontalBlock"] [data-testid="stCheckbox"] label p { margin:0 !important; line-height:1 !important; }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-testid="stTextInput"] { margin-bottom:clamp(.3rem, 1vh, .65rem) !important; }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-testid="stTextInput"] label,
        [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-testid="stTextInput"] label span { font-size:.78rem !important; }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-testid="stTextInput"] [data-baseweb="input"] { min-height:clamp(2.35rem, 5vh, 2.8rem) !important; border-radius:.45rem !important; }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-testid="stTextInput"] button,
        [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-testid="stTextInput"] button:hover,
        [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-testid="stTextInput"] button:focus { background:#FFFFFF !important; }
        [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-testid="stFormSubmitButton"] > button { min-height:clamp(2.35rem, 5vh, 2.8rem) !important; margin-top:.1rem !important; border-radius:.45rem !important; font-size:.94rem !important; font-weight:750 !important; }
        .login-note { max-width:26rem !important; margin:clamp(.5rem, 1.4vh, .9rem) auto 0 !important; color:var(--tesph-text-subtle) !important; font-size:.76rem !important; line-height:1.35 !important; text-align:center; }
        @media (max-height:640px) {
            .login-brand { margin-bottom:.4rem !important; }
            .login-brand img { width:min(6rem, 14vh) !important; height:min(6rem, 14vh) !important; }
            .login-title { margin:.25rem 0 .1rem !important; font-size:clamp(1.3rem, 3.5vh, 1.65rem) !important; }
            [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) > div { padding:.65rem !important; }
            [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-testid="stTextInput"] { margin-bottom:.2rem !important; }
            [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-baseweb="input"] { min-height:2.1rem !important; }
            [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-testid="stFormSubmitButton"] > button { min-height:2.1rem !important; }
            .login-note { margin:.35rem auto 0 !important; line-height:1.2 !important; }
        }

        [data-testid="stElementContainer"]:has(.validation-cards-start)
        + [data-testid="stHorizontalBlock"] {
            margin-left:1rem !important;
            margin-right:1rem !important;
            width:calc(100% - 2rem) !important;
        }
        @media (max-width:600px) {
          .tesph-topbar { grid-template-columns:minmax(0, 1fr) auto; }
          .topbar-brand, .topbar-right > :not(.topbar-logout-slot) { display:none; }
          .topbar-page { padding:0 .5rem 0 3rem; }
          .topbar-title { font-size:.9rem; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
          .topbar-breadcrumb { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
        }

    .validation-card-header {
    display:flex !important;
    align-items:center !important;
    justify-content:space-between !important;
    gap:.5rem !important;
    margin-bottom:.75rem !important;
}

.validation-checks-title {
    margin:1.25rem 1rem 1rem !important;
    color:var(--tesph-text) !important;
    font-size:1.55rem !important;
    font-weight:700 !important;
    line-height:1.25 !important;
}

.validation-card {
    height:130px !important;
    box-sizing:border-box !important;
    padding:1rem !important;
    margin-bottom:1rem !important;

    background:#FFFFFF !important;
    border:1px solid var(--tesph-border) !important;
    border-radius:.5rem !important;

    overflow:hidden !important;
}

.validation-card-title {
    margin:0 !important;
    color:var(--tesph-text) !important;
    font-size:.88rem !important;
    font-weight:700 !important;
}

.validation-card-status {
    margin:0 !important;
    color:var(--tesph-text-subtle) !important;
    font-size:.72rem !important;
    font-weight:500 !important;
    line-height:1.3 !important;
}

.validation-card-info {
    margin:0 !important;
    color:var(--tesph-text-muted) !important;
    font-size:.72rem !important;
    line-height:1.35 !important;
}

        .upload-zone { text-align: center !important; border:1px dashed rgba(137, 103, 37, .42); border-radius:.75rem; background:#FFFDF8; padding:1.25rem; margin-bottom:.75rem; }
        .upload-zone-title { margin-top:.85rem !important; }
        [data-testid="stFileUploader"] { border:1px dashed rgba(137, 103, 37, .38) !important; border-radius:.75rem !important; padding:.85rem !important; background:#FFFDF8 !important; }
        [data-testid="stFileUploader"] section { border:0 !important; padding:.5rem !important; }
        [data-testid="stFileUploader"] small { color:var(--tesph-text-subtle) !important; }
        [data-testid="stFileUploader"] {
            margin-top: 0 !important;
        }

        [data-testid="stFileUploaderDropzone"] {
            min-height: 72px !important;
            padding: .75rem 1rem !important;

            display: flex !important;
            align-items: center !important;
            justify-content: center !important;
        }

        [data-testid="stFileUploaderDropzoneInstructions"] {
            display: flex !important;
            align-items: center !important;
            justify-content: center !important;
        }
        [data-testid="stFileUploaderDropzone"] > div {
            width: auto !important;
            flex: 0 1 auto !important;
        }

        [data-testid="stFileUploaderDropzone"] button {
            margin: 0 !important;
        }

        .etl-grid { display:grid; grid-template-columns:repeat(5, minmax(0, 1fr)); gap:.7rem; padding:1.15rem; }
        .etl-step { min-height:8.1rem; padding:.85rem; border:1px solid var(--tesph-border); border-radius:.5rem; background:var(--tesph-bg); }
        .etl-step-active { border-color:#E8D8A0; background:var(--tesph-brand-soft); }
        .etl-step-done { border-color:#C8E0D0; background:#EDF7F0; }
        .etl-number { display:grid; place-items:center; width:1.45rem; height:1.45rem; border-radius:50%; background:var(--tesph-border-strong); color:#FFFFFF; font-size:.67rem; font-weight:700; }
        .etl-step-active .etl-number { background:var(--tesph-brand); color:#22201D; }
        .etl-step-done .etl-number { background:var(--tesph-success); }
        .etl-name { margin-top:.72rem; color:var(--tesph-text); font-size:.78rem; font-weight:700; }
        .etl-copy { margin:.3rem 0 0; color:var(--tesph-text-subtle); font-size:.67rem; line-height:1.35; }
        .etl-ready { display:flex; justify-content:space-between; align-items:center; gap:1rem; margin:0 1.15rem 1.15rem; padding:.85rem 1rem; border:1px solid #C8E0D0; border-radius:.5rem; background:#EDF7F0; }
        .etl-ready-title { color:var(--tesph-success); font-size:.82rem; font-weight:700; }
        .etl-ready-copy { margin-top:.12rem; color:var(--tesph-text-muted); font-size:.72rem; }
        .processing-panel, .success-panel, .validation-panel { margin:.9rem 0; padding:1rem 1.1rem; border-radius:.5rem; }
        .processing-panel { border:1px solid #E8D9A8; background:#FFFAE8; }
        .success-panel { border:1px solid #C8E0D0; background:#EDF7F0; }
        .validation-panel { border:1px solid #E9C8BF; background:#FFF6F3; }
        .state-title { margin:0 0 .24rem; color:var(--tesph-text); font-size:.93rem; font-weight:700; }
        .state-copy { margin:0; color:var(--tesph-text-muted); font-size:.8rem; line-height:1.45; }
        .validation-list { margin:.7rem 0 0 1.15rem; padding:0; color:var(--tesph-text-muted); font-size:.8rem; line-height:1.55; }
        .success-metric { margin-top:.7rem; color:var(--tesph-success); font-size:.78rem; font-weight:600; }

        .status-message, .empty-state, .validation-state, .loading-state { border-radius:.75rem !important; border:1px solid var(--tesph-border); padding:1rem 1.1rem; background:#FFFFFF; }
        .empty-state { display:flex; flex-direction:column; gap:.35rem; align-items:flex-start; }
        .empty-state h3 { margin:0 !important; color:var(--tesph-text) !important; font-size:1rem !important; }
        .empty-state p { margin:0 !important; color:var(--tesph-text-muted) !important; font-size:.86rem !important; }
        .validation-state { border-color:rgba(178, 92, 0, .32); background:#FFF7EA; color:var(--tesph-warning); }
        .loading-state { border-color:rgba(52, 97, 167, .24); background:#F4F8FF; color:var(--tesph-info); }
        [data-testid="stAlert"] { border-radius:.65rem !important; border:1px solid var(--tesph-border) !important; box-shadow:none !important; }
        [data-testid="stAlert"] div { font-size:.86rem !important; line-height:1.45 !important; }

        [data-testid="stDataFrame"] { border:1px solid var(--tesph-border) !important; border-radius:.65rem !important; overflow:visible !important; }
        [data-testid="stTable"] { border:1px solid var(--tesph-border) !important; border-radius:.65rem !important; overflow:visible !important; }
        [data-testid="stMetric"] { background:#FFFFFF !important; border:1px solid var(--tesph-border) !important; border-radius:.65rem !important; padding:.85rem !important; }
        [data-testid="stMetricLabel"] { color:var(--tesph-text-muted) !important; font-size:.75rem !important; font-weight:700 !important; text-transform:uppercase !important; letter-spacing:.04em !important; }
        [data-testid="stMetricValue"] { color:var(--tesph-text) !important; font-size:1.55rem !important; font-weight:760 !important; }

        [data-testid="stAppViewContainer"],
        [data-testid="stMain"],
        .block-container {
            overflow-x:clip !important;
            box-sizing:border-box !important;
        }

        [data-testid="stVerticalBlock"],
        [data-testid="stHorizontalBlock"],
        [data-testid="column"],
        [data-testid="stElementContainer"] {
            min-width:0 !important;
            box-sizing:border-box !important;
        }

        [data-testid="stMarkdownContainer"],
        [data-testid="stCaptionContainer"],
        .card-title,
        .card-subtitle,
        .section-title,
        .section-description,
        .priority-product,
        .category-mix-name,
        .schema-copy,
        .upload-summary-name,
        .validation-card-title,
        .validation-card-status,
        .validation-card-info {
            overflow-wrap:anywhere;
        }

        [data-testid="stDataFrame"],
        [data-testid="stTable"],
        [data-testid="stDataFrameResizable"],
        [data-testid="stDataFrameGlideDataEditor"] {
            max-width:100% !important;
            overflow:visible !important;
        }

        [data-testid="stTable"] table {
            width:max-content !important;
            min-width:100% !important;
        }

        [data-testid="stPlotlyChart"],
        [data-testid="stVegaLiteChart"],
        [data-testid="stAltairChart"],
        [data-testid="stDeckGlJsonChart"] {
            max-width:100% !important;
            overflow:visible !important;
        }


        @media (max-width:1100px) {
            :root {
                --tesph-topbar-profile-width:9.75rem;
                --tesph-topbar-control-gap:.55rem;
                --tesph-topbar-control-inset:1rem;
            }
            .block-container { padding-left:1.25rem !important; padding-right:1.25rem !important; }
            .topbar-brand { padding:0 3rem 0 1rem !important; }
            .topbar-page { padding:0 1rem !important; }
            .topbar-right { padding:0 var(--tesph-topbar-control-inset) 0 .55rem !important; }
            .topbar-title { font-size:1rem !important; }
            .topbar-breadcrumb { font-size:.65rem !important; }
            .data-status, .topbar-admin { padding:0 .55rem !important; }
            .data-status span { max-width:8.5rem; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
            div.st-key-topbar_profile button { gap:.42rem !important; padding:.24rem .55rem .24rem .3rem !important; }
            .etl-grid { grid-template-columns:repeat(3, minmax(0, 1fr)); }
        }

        @media (max-width:960px) {
            :root {
                --tesph-topbar-profile-width:8.75rem;
                --tesph-topbar-notification-width:2.85rem;
                --tesph-topbar-control-gap:.45rem;
                --tesph-topbar-control-inset:.85rem;
                --tesph-sidebar-toggle-expanded-left:calc(var(--tesph-sidebar-collapsed-width) - .85rem);
            }
            .tesph-topbar { grid-template-columns:var(--tesph-sidebar-collapsed-width) minmax(0, 1fr) auto !important; }
            .topbar-brand { justify-content:center !important; padding:0 !important; gap:0 !important; }
            .topbar-brand-name,
            .topbar-brand-subtitle { display:none !important; }
            .topbar-page { padding:0 .85rem !important; }
            .topbar-title { font-size:.96rem !important; }
            .data-status span { max-width:5.5rem; }
            div.st-key-topbar_profile button p:first-child { font-size:.68rem !important; }
        }

        @media (max-width:860px) {
            .block-container { padding-left:1rem !important; padding-right:1rem !important; }
            .tesph-topbar { grid-template-columns:minmax(0, 1fr) auto !important; }
            .topbar-brand { display:none !important; }
            .topbar-admin span, .data-status span { max-width:7rem; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
            .etl-grid { grid-template-columns:1fr; }
            .etl-step { min-height:auto; }
            .category-mix-body { grid-template-columns:1fr; min-height:auto; }
            .priority-row { align-items:flex-start; flex-wrap:wrap; }
        }

        @media (max-width:620px) {
            :root {
                --tesph-topbar-profile-width:6.35rem;
                --tesph-topbar-notification-width:2.55rem;
                --tesph-topbar-control-gap:.4rem;
                --tesph-topbar-control-inset:.7rem;
                --tesph-sidebar-toggle-size:1.45rem;
                --tesph-sidebar-toggle-top:calc(var(--tesph-topbar-height) - 2.9rem);
                --tesph-sidebar-toggle-expanded-left:calc(var(--tesph-sidebar-collapsed-width) - .9rem);
                --tesph-sidebar-toggle-collapsed-left:calc(var(--tesph-sidebar-collapsed-width) - .9rem);
            }
            .block-container { padding-left:.85rem !important; padding-right:.85rem !important; }
            .topbar-page { padding:0 .65rem !important; }
            .topbar-right { padding:0 var(--tesph-topbar-control-inset) 0 .25rem !important; }
            .topbar-title { font-size:.92rem !important; }
            .topbar-breadcrumb { display:none !important; }
            .data-status { display:none !important; }
            .topbar-admin { max-width:8rem !important; }
            div.st-key-topbar_profile button { gap:.28rem !important; padding:.22rem .42rem .22rem .24rem !important; }
            div.st-key-topbar_profile button::before { width:1.5rem; height:1.5rem; flex-basis:1.5rem; }
            div.st-key-topbar_profile button p:first-child { max-width:3.2rem; font-size:.62rem !important; }
            div.st-key-topbar_profile button p:last-child { display:none !important; }
            div.st-key-topbar_profile button::after { width:.34rem; height:.34rem; flex-basis:.34rem; }
            .topbar-panel-notifications { right:.7rem !important; }
            .topbar-panel-profile { right:.7rem !important; }
            div.st-key-topbar_logout button { padding:.38rem .52rem !important; }
            .category-mix-body { grid-template-columns:1fr; }
            .category-mix-donut { width:min(11rem, 70vw); }
        }

        @media (max-width:720px) {
            [data-testid="stHorizontalBlock"] {
                flex-wrap:wrap !important;
                gap:.75rem !important;
            }

            [data-testid="stHorizontalBlock"] > [data-testid="column"] {
                flex:1 1 100% !important;
                width:100% !important;
                min-width:100% !important;
            }

            [data-testid="stVerticalBlockBorderWrapper"] > div {
                max-width:100% !important;
            }

            .card-header,
            .etl-ready,
            .topbar-notification-head {
                align-items:flex-start !important;
                flex-wrap:wrap !important;
            }

            .kpi-card,
            [data-testid="stMetric"] {
                min-height:auto !important;
            }

            .validation-card {
                height:auto !important;
                min-height:8rem !important;
            }

            .topbar-panel {
                right:.7rem !important;
                width:calc(100vw - 1.4rem) !important;
                max-height:calc(100vh - var(--tesph-topbar-height) - 1rem) !important;
            }

            div.st-key-profile_action,
            div.st-key-logout_action {
                right:1.25rem !important;
                width:calc(100vw - 2.5rem) !important;
            }
        }

        @media (max-width:430px) {
            :root {
                --tesph-topbar-profile-width:3.1rem;
                --tesph-topbar-notification-width:2.35rem;
                --tesph-topbar-control-inset:.5rem;
                --tesph-topbar-control-gap:.28rem;
                --tesph-sidebar-toggle-size:1.35rem;
                --tesph-sidebar-toggle-top:calc(var(--tesph-topbar-height) - 2.85rem);
                --tesph-sidebar-toggle-expanded-left:calc(var(--tesph-sidebar-collapsed-width) - .85rem);
                --tesph-sidebar-toggle-collapsed-left:calc(var(--tesph-sidebar-collapsed-width) - .85rem);
            }

            .block-container { padding-left:.65rem !important; padding-right:.65rem !important; }
            .topbar-page { padding:0 .55rem !important; }
            .topbar-title { font-size:.8rem !important; }
            div.st-key-topbar_profile button { justify-content:center !important; gap:0 !important; padding:0 !important; }
            div.st-key-topbar_profile button::before { width:1.72rem; height:1.72rem; flex-basis:1.72rem; }
            div.st-key-topbar_profile button > div[data-testid="stMarkdownContainer"],
            div.st-key-topbar_profile button::after { display:none !important; }
            .topbar-panel { right:.5rem !important; width:calc(100vw - 1rem) !important; }
            div.st-key-profile_action,
            div.st-key-logout_action {
                right:.75rem !important;
                width:calc(100vw - 1.5rem) !important;
            }
        }

        /* Shared decision-workspace polish. These selectors cover stable
           Streamlit primitives without changing their data contracts. */
        :root {
            --tesph-radius-lg:12px;
            --tesph-shadow-raised:0 2px 5px rgba(45,33,17,.06), 0 16px 32px rgba(45,33,17,.06);
            --tesph-control-height:2.55rem;
        }

        [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] {
            gap:1rem !important;
        }

        .section-title {
            margin:1.4rem 0 .3rem !important;
            font-size:clamp(1.18rem, 1.4vw, 1.55rem) !important;
            font-weight:780 !important;
            letter-spacing:-.02em !important;
            line-height:1.2 !important;
        }

        .section-description {
            max-width:78ch !important;
            margin-bottom:.9rem !important;
            font-size:.86rem !important;
            line-height:1.55 !important;
        }

        .card-header {
            align-items:flex-start !important;
            gap:1rem !important;
            padding-bottom:.7rem !important;
            border-bottom:1px solid var(--tesph-border) !important;
        }

        .card-title {
            font-size:.95rem !important;
            letter-spacing:-.01em !important;
        }

        [data-testid="stVerticalBlockBorderWrapper"] {
            border-radius:var(--tesph-radius-lg) !important;
            box-shadow:0 1px 2px rgba(45,33,17,.03) !important;
        }

        [data-testid="stVerticalBlockBorderWrapper"] > div {
            border-radius:inherit !important;
        }

        [data-testid="stButton"] > button,
        [data-testid="stDownloadButton"] > button {
            min-height:var(--tesph-control-height) !important;
            border-radius:8px !important;
            font-weight:700 !important;
            transition:transform 120ms ease, box-shadow 120ms ease, background-color 120ms ease, border-color 120ms ease !important;
        }

        [data-testid="stButton"] > button:not(:disabled):hover,
        [data-testid="stDownloadButton"] > button:not(:disabled):hover {
            transform:translateY(-1px) !important;
            box-shadow:0 5px 14px rgba(74,52,18,.13) !important;
        }

        [data-testid="stButton"] > button:active,
        [data-testid="stDownloadButton"] > button:active {
            transform:translateY(0) !important;
        }

        [data-testid="stTextInput"] [data-baseweb="input"],
        [data-testid="stDateInput"] [data-baseweb="input"],
        [data-testid="stMultiSelect"] [data-baseweb="select"],
        [data-baseweb="select"] > div {
            min-height:var(--tesph-control-height) !important;
            border-radius:8px !important;
            transition:border-color 120ms ease, box-shadow 120ms ease, background-color 120ms ease !important;
        }

        [data-testid="stTextInput"] [data-baseweb="input"]:hover,
        [data-testid="stDateInput"] [data-baseweb="input"]:hover,
        [data-testid="stMultiSelect"] [data-baseweb="select"]:hover,
        [data-baseweb="select"] > div:hover {
            border-color:var(--tesph-border-strong) !important;
            background:#FFFDF9 !important;
        }

        [data-testid="stTextInput"] [data-baseweb="input"]:focus-within,
        [data-testid="stDateInput"] [data-baseweb="input"]:focus-within,
        [data-testid="stMultiSelect"] [data-baseweb="select"]:focus-within,
        [data-baseweb="select"] > div:focus-within {
            border-color:var(--tesph-brand-strong) !important;
            box-shadow:0 0 0 3px var(--tesph-focus) !important;
        }

        button:focus-visible,
        a:focus-visible,
        input:focus-visible,
        [role="button"]:focus-visible,
        [role="tab"]:focus-visible {
            outline:3px solid var(--tesph-focus) !important;
            outline-offset:2px !important;
        }

        [data-testid="stTabs"] [role="tablist"] {
            gap:.35rem !important;
            border-bottom:1px solid var(--tesph-border) !important;
        }

        [data-testid="stTabs"] [role="tab"] {
            min-height:2.4rem !important;
            padding:.45rem .8rem !important;
            border-radius:8px 8px 0 0 !important;
            color:var(--tesph-text-muted) !important;
            font-size:.82rem !important;
            font-weight:700 !important;
        }

        [data-testid="stTabs"] [role="tab"][aria-selected="true"] {
            color:var(--tesph-text) !important;
            background:var(--tesph-brand-soft) !important;
        }

        [data-testid="stExpander"] {
            border:1px solid var(--tesph-border) !important;
            border-radius:10px !important;
            background:var(--tesph-surface-muted) !important;
        }

        [data-testid="stExpander"] summary {
            font-size:.84rem !important;
            font-weight:750 !important;
        }

        [data-testid="stDataFrame"],
        [data-testid="stTable"] {
            box-shadow:0 1px 2px rgba(45,33,17,.025) !important;
        }

        [data-testid="stSidebar"] [data-testid="stPageLink-NavLink"]:focus-visible {
            outline:3px solid var(--tesph-focus) !important;
            outline-offset:1px !important;
        }

        [data-testid="stSidebar"] {
            transition:width 160ms ease, min-width 160ms ease, max-width 160ms ease !important;
        }

        @media (prefers-reduced-motion: reduce) {
            *, *::before, *::after {
                scroll-behavior:auto !important;
                transition-duration:.01ms !important;
                animation-duration:.01ms !important;
                animation-iteration-count:1 !important;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def hide_sidebar_for_logged_out_user() -> None:
    """Hide Streamlit's otherwise-empty native sidebar before authentication."""
    st.markdown(
        """
        <style>
        section[data-testid="stSidebar"],
        [data-testid="stSidebar"],
        [data-testid="stSidebar"][aria-expanded="true"],
        [data-testid="stSidebar"][aria-expanded="false"],
        [data-testid="stSidebar"][aria-expanded="false"]:not(:has(.tesph-sidebar-expanded)),
        [data-testid="stSidebar"]:not(:has(.tesph-sidebar-expanded)):not(:has(.tesph-sidebar-collapsed)),
        [data-testid="stSidebarCollapseButton"],
        [data-testid="stSidebarCollapsedControl"],
        [data-testid="stExpandSidebarButton"] {
            display:none !important;
            visibility:hidden !important;
            min-width:0 !important;
            width:0 !important;
            max-width:0 !important;
            transform:translateX(-100%) !important;
            border-right:0 !important;
        }
        [data-testid="stSidebarContent"],
        [data-testid="stSidebarUserContent"] {
            display:none !important;
        }
        [data-testid="stAppViewContainer"],
        [data-testid="stMain"] {
            margin-left:0 !important;
            padding-left:0 !important;
        }
        [data-testid="stHeader"] { height:0; min-height:0; visibility:hidden; }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _status_parts(status: DataStatus) -> tuple[str, str]:
    return {DataStatus.NO_DATA: ("status-empty", "No data"), DataStatus.PROCESSING: ("status-processing", "Processing"), DataStatus.DATA_READY: ("status-ready", "Data ready")}[status]


def data_status_indicator(status: DataStatus | None = None) -> str:
    """Return the prototype-style dot and label for a shared data state."""
    style, label = _status_parts(status or get_data_status())
    return f'<span class="data-status {style}"><span class="data-dot"></span>{label}</span>'


def _toggle_sidebar_collapsed() -> None:
    st.session_state[SIDEBAR_COLLAPSED_KEY] = not st.session_state.get(SIDEBAR_COLLAPSED_KEY, False)


SIDEBAR_GROUPS = (
    ("Overview", (("pages/dashboard.py", "Dashboard", ":material/dashboard:"),)),
    ("Data Management", (("pages/data_upload.py", "Upload & Manage Data", ":material/cloud_upload:"),)),
    (
        "Business Insights",
        (
            ("pages/sales_product_analytics.py", "Sales Performance", ":material/analytics:"),
            ("pages/demand_forecast.py", "Sales Forecast", ":material/trending_up:"),
            ("pages/stock_out_risk.py", "Inventory Risk", ":material/warning:"),
        ),
    ),
    (
        "Action Planning",
        (
            ("pages/replenishment_recommendations.py", "Restock Recommendations", ":material/refresh:"),
            ("pages/product_prioritization.py", "Product Priorities", ":material/format_list_numbered:"),
        ),
    ),
    (
        "Support",
        (
            ("pages/settings.py", "Settings", ":material/settings:"),
            ("pages/help_user_guide.py", "Help & Guide", ":material/help:"),
        ),
    ),
)


def page_eyebrow(page_file: str) -> str:
    """Return the heading label for a page's visible sidebar group."""
    filename = Path(page_file).name
    for label, links in SIDEBAR_GROUPS:
        if any(Path(route).name == filename for route, _, _ in links):
            return f'<div class="tesph-page-eyebrow">{html.escape(label)}</div>'
    return ""


def render_sidebar() -> None:
    """Render the approved navigation below the application-wide top bar."""
    st.session_state.setdefault(SIDEBAR_COLLAPSED_KEY, False)
    collapsed = bool(st.session_state[SIDEBAR_COLLAPSED_KEY])
    with st.sidebar:
        state_class = "tesph-sidebar-collapsed" if collapsed else "tesph-sidebar-expanded"
        st.markdown(f'<span class="{state_class}" aria-hidden="true"></span>', unsafe_allow_html=True)
        for group_index, (section, links) in enumerate(SIDEBAR_GROUPS):
            if not collapsed:
                first_section_class = " nav-section-first" if group_index == 0 else ""
                st.markdown(
                    f'<div class="nav-section{first_section_class}">'
                    f'{section}</div>',
                    unsafe_allow_html=True,
                )
            elif group_index:
                st.markdown('<span class="tesph-rail-group-start" aria-hidden="true"></span>', unsafe_allow_html=True)
            for target, label, icon in links:
                st.page_link(target, label=label, icon=icon, width="stretch" if not collapsed else "content")
        if collapsed:
            st.button(
                "Expand navigation",
                icon=":material/chevron_right:",
                key="tesph_sidebar_toggle_collapsed",
                help="Expand navigation",
                on_click=_toggle_sidebar_collapsed,
            )
        else:
            st.button(
                "Collapse navigation",
                icon=":material/chevron_left:",
                key="tesph_sidebar_toggle_expanded",
                help="Collapse navigation",
                on_click=_toggle_sidebar_collapsed,
            )
        if not collapsed and get_data_status() is DataStatus.NO_DATA:
            st.markdown('<div class="nav-gate-note">Analytics and decision pages require a processed dataset. They remain available for review.</div>', unsafe_allow_html=True)
        if not collapsed:
            active_page = str(st.session_state.get("_topbar_active_page", ""))
            tagline = "Better data. Smarter decisions."
            if "Sales Forecast" in active_page or "demand_forecast" in active_page:
                tagline = "Better planning. Smarter inventory."
            elif "Inventory Risk" in active_page or "stock_out_risk" in active_page:
                tagline = "Better stock. Fewer stock-outs."
            elif "Restock" in active_page or "replenishment" in active_page:
                tagline = "Right stock. Right products. Better sales."
            elif "Focus" in active_page or "priorit" in active_page:
                tagline = "Focus on what sells. Fix what doesn't."

            st.markdown(
                f'<div class="sidebar-tagline-box">'
                f'<span class="sidebar-tagline-icon">{icon_svg("trending_up", size=14, color="#D99500")}</span>'
                f'<span>{tagline}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )


@st.dialog("Forgot Password?")
def _forgot_password_dialog() -> None:
    from utils.account_store import EMAIL_PATTERN, password_reset_email_configured, request_password_reset
    if not password_reset_email_configured():
        st.info("Email recovery is not configured for this installation. Contact the project administrator to restore access or configure recovery email.")
        return
    st.write("Enter your registered email address to request a password reset link.")
    with st.form("password_recovery"):
        email = st.text_input("Email Address")
        send = st.form_submit_button("Send Reset Link")
    if send:
        if not EMAIL_PATTERN.fullmatch(email.strip()):
            st.error("Enter a valid email address.")
        else:
            try:
                result = request_password_reset(email.strip())
                st.info(result.message)
            except Exception:
                st.error("The reset email could not be sent. Contact the project administrator or try again later.")


_TESPH_LUXURY_LOGIN_CSS = '\n<style>\n/* TESPH login only: scoped so authenticated dashboard pages are untouched. */\n.stApp:has(.login-spacer),[data-testid="stAppViewContainer"]:has(.login-spacer){\n background:#fffaf4 url("data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAxNjQ4IDkzMCIgcHJlc2VydmVBc3BlY3RSYXRpbz0ieE1pZFlNaWQgc2xpY2UiPjxkZWZzPjxsaW5lYXJHcmFkaWVudCBpZD0iZyIgeDE9IjAiIHkxPSIwIiB4Mj0iMSIgeTI9IjEiPjxzdG9wIHN0b3AtY29sb3I9IiNmZmZlZmQiLz48c3RvcCBvZmZzZXQ9Ii42NSIgc3RvcC1jb2xvcj0iI2ZmZjlmMCIvPjxzdG9wIG9mZnNldD0iMSIgc3RvcC1jb2xvcj0iI2ZmZjVlNiIvPjwvbGluZWFyR3JhZGllbnQ+PGxpbmVhckdyYWRpZW50IGlkPSJnb2xkIiB4MT0iMCIgeTE9IjAiIHgyPSIwIiB5Mj0iMSI+PHN0b3Agc3RvcC1jb2xvcj0iI2ZmYzQ1MyIgc3RvcC1vcGFjaXR5PSIuNyIvPjxzdG9wIG9mZnNldD0iMSIgc3RvcC1jb2xvcj0iI2ZmZjFkNSIgc3RvcC1vcGFjaXR5PSIuMTUiLz48L2xpbmVhckdyYWRpZW50PjxsaW5lYXJHcmFkaWVudCBpZD0icGFsZSIgeDE9IjAiIHkxPSIwIiB4Mj0iMCIgeTI9IjEiPjxzdG9wIHN0b3AtY29sb3I9IiNmZmRmYTQiIHN0b3Atb3BhY2l0eT0iLjYyIi8+PHN0b3Agb2Zmc2V0PSIxIiBzdG9wLWNvbG9yPSIjZmZmOWYwIiBzdG9wLW9wYWNpdHk9Ii4xIi8+PC9saW5lYXJHcmFkaWVudD48L2RlZnM+PHJlY3Qgd2lkdGg9IjE2NDgiIGhlaWdodD0iOTMwIiBmaWxsPSJ1cmwoI2cpIi8+PHBhdGggZD0iTTEwMzAgMEgxNjQ4VjE0OEMxNDgwIDEyMCAxMzkwIDI3OCAxMjIyIDI4MiAxMTEwIDI4NCAxMDcwIDIzOCA5ODAgMjE4IDExNjAgMjI4IDEyODAgNzAgMTQyMCAwWiIgZmlsbD0iI2ZmZWRkMCIgb3BhY2l0eT0iLjcyIi8+PHBhdGggZD0iTTE0MTAgMEgxNjQ4VjExMkMxNDgwIDkyIDE0MzAgMTkyIDEyOTIgMjE2IDExNzUgMjM2IDEwOTAgMjEzIDEwMzAgMTk4IDEyMjAgMjEwIDEzMDAgNjIgMTQxMCAwWiIgZmlsbD0idXJsKCNnb2xkKSIvPjxwYXRoIGQ9Ik0xNTIyIDBDMTQxNSA3NCAxMzk4IDE3NiAxMjI1IDIyOSAxMzk1IDIxMyAxNDkwIDk5IDE2NDggMTEwVjBaIiBmaWxsPSIjZmZlMGFhIiBvcGFjaXR5PSIuNTUiLz48cGF0aCBkPSJNMTY0OCAwQzE0NjAgOTAgMTQ1MCAyMTYgMTI0MCAyMzAiIGZpbGw9Im5vbmUiIHN0cm9rZT0iI2VmYWExNiIgc3Ryb2tlLXdpZHRoPSIzIiBvcGFjaXR5PSIuODUiLz48cGF0aCBkPSJNMCA0OTBDMTkwIDQxMiAzMDAgNjQwIDQ1MiA3MjAgNTk2IDc5MyA2NjYgNjM4IDg1MiA3NDAgMTAyOCA4NDAgMTExNCA3MjIgMTI3MCA3NTAgMTQzNSA3NzUgMTU0NSA3MDAgMTY0OCA3NDBWOTMwSDBaIiBmaWxsPSIjZmZmMGQ5IiBvcGFjaXR5PSIuNyIvPjxwYXRoIGQ9Ik0wIDU4NkMxNDUgNTEwIDI3OCA1NzQgNDE4IDcwOCA1NjAgODQyIDY2NSA3NjAgODIwIDgwMyAxMDEwIDg2MCAxMTMwIDc3MiAxMjYwIDgxMCAxNDE1IDg1NSAxNTE4IDc3MCAxNjQ4IDc5MFY5MzBIMFoiIGZpbGw9InVybCgjcGFsZSkiLz48cGF0aCBkPSJNMCA3NDJDMTQyIDY1MSAyODQgNzMwIDQyNyA4MjYgNTc1IDkyMiA3MzQgOTEyIDg2OCA4NzEgMTA1MCA4MTYgMTE1OCA4NDIgMTI5MiA4ODAgMTQ1MCA5MjYgMTU1MCA4NDMgMTY0OCA4NTBWOTMwSDBaIiBmaWxsPSJ1cmwoI2dvbGQpIi8+PHBhdGggZD0iTTAgNzQyQzE0MiA2NTEgMjg0IDczMCA0MjcgODI2IDU3NSA5MjIgNzM0IDkxMiA4NjggODcxIiBmaWxsPSJub25lIiBzdHJva2U9IiNmMWE4MGIiIHN0cm9rZS13aWR0aD0iMyIgb3BhY2l0eT0iLjgiLz48L3N2Zz4=") center center/cover no-repeat fixed!important;\n color:#0b1b3d!important;\n}\n.stApp:has(.login-spacer) [data-testid="stHeader"]{display:none!important}\n.block-container:has(.login-spacer){max-width:none!important;min-height:100vh!important;padding:clamp(18px,4vh,54px) 18px!important;display:flex!important;flex-direction:column!important;justify-content:center!important}\n.login-spacer{height:0!important;margin:0!important}\n.block-container:has(.login-spacer) [data-testid="stHorizontalBlock"]:has(.login-brand){justify-content:center!important}\n.block-container:has(.login-spacer) [data-testid="stColumn"]:has(.login-brand){\n flex:0 1 600px!important;width:min(600px,100%)!important;min-width:0!important;\n padding:14px clamp(24px,3.5vw,50px) 10px!important;\n border:1px solid #e9cba2!important;border-radius:44px!important;\n background:linear-gradient(145deg,rgba(255,255,255,.96),rgba(255,252,248,.96))!important;\n box-shadow:0 18px 38px rgba(89,58,18,.15),inset 0 0 0 5px rgba(255,255,255,.8)!important;\n}\n.login-brand{margin:0 auto 8px!important;gap:0!important}\n.login-brand img{width:clamp(110px,11vw,155px)!important;height:84px!important;object-fit:contain!important;padding:0!important;border:0!important;background:transparent!important;border-radius:0!important;box-shadow:none!important}\n.login-brand .login-title{font-family:Georgia,"Times New Roman",serif!important;font-size:clamp(42px,4vw,59px)!important;font-weight:700!important;color:#0a1a3b!important;letter-spacing:-1.5px!important;margin:11px 0 5px!important;line-height:1.1!important}\n.login-brand .login-subtitle{font-size:17px!important;line-height:1.35!important;color:#74695e!important;max-width:420px!important}\n.login-eyebrow{display:flex;align-items:center;gap:17px;justify-content:center;color:#96672c;font-size:13px;font-weight:800;letter-spacing:.26em;text-transform:uppercase;white-space:nowrap;margin-top:8px}\n.login-eyebrow::before,.login-eyebrow::after{content:"";width:56px;height:1px;background:linear-gradient(90deg,transparent,#e3a11e)}\n.login-eyebrow::after{transform:rotate(180deg)}\n[data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor){border:0!important;background:transparent!important;box-shadow:none!important;border-radius:0!important}\n[data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor)>div{padding:0!important}\n[data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-testid="stForm"]{border:0!important;padding:0!important;background:transparent!important}\n[data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-testid="stTextInput"] label p{font-size:15px!important;font-weight:750!important;color:#0b1b3d!important}\n[data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-baseweb="input"]{min-height:45px!important;border:1px solid #d7c8b7!important;border-radius:12px!important;background:rgba(255,255,255,.93)!important}\n[data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-baseweb="input"]:focus-within{border-color:#d99b16!important;box-shadow:0 0 0 3px #f6d58c55!important}\n[data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) input{font-size:15px!important;color:#0b1b3d!important}\n[data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) input::placeholder{color:#a08e7d!important}\n[data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-testid="stFormSubmitButton"] button{height:53px!important;border-radius:13px!important;border:0!important;background:linear-gradient(180deg,#f7b51b,#dc9100)!important;color:white!important;font-size:21px!important;font-weight:800!important;box-shadow:0 8px 15px #9d67002b!important}\n[data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-testid="stFormSubmitButton"] button:hover{background:linear-gradient(180deg,#f6bb2f,#c98200)!important}\n.login-forgot-link{color:#cc8500!important;font-size:14px!important}\n.login-forgot-wrap{top:0!important}\n.login-note{height:88px!important;max-width:none!important;margin:10px 0 0!important;background:url("data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCA1MTAgMTQwIj48ZGVmcz48bGluZWFyR3JhZGllbnQgaWQ9ImJhcnMiIHgxPSIwIiB5MT0iMCIgeDI9IjAiIHkyPSIxIj48c3RvcCBzdG9wLWNvbG9yPSIjZjZiYTRlIiBzdG9wLW9wYWNpdHk9Ii4zNiIvPjxzdG9wIG9mZnNldD0iMSIgc3RvcC1jb2xvcj0iI2Y2YmE0ZSIgc3RvcC1vcGFjaXR5PSIuMDYiLz48L2xpbmVhckdyYWRpZW50PjwvZGVmcz48ZyBmaWxsPSJ1cmwoI2JhcnMpIj48cmVjdCB4PSI3MCIgeT0iMTA0IiB3aWR0aD0iMjgiIGhlaWdodD0iMjYiLz48cmVjdCB4PSIxNTIiIHk9IjkxIiB3aWR0aD0iMjgiIGhlaWdodD0iMzkiLz48cmVjdCB4PSIyMzMiIHk9Ijc2IiB3aWR0aD0iMjgiIGhlaWdodD0iNTQiLz48cmVjdCB4PSIzMTMiIHk9IjYzIiB3aWR0aD0iMjgiIGhlaWdodD0iNjciLz48cmVjdCB4PSIzOTUiIHk9IjIzIiB3aWR0aD0iMjgiIGhlaWdodD0iMTA3Ii8+PC9nPjxwYXRoIGQ9Ik0yMCAxMTFMODggODJMMTU2IDkxTDIyNSA1OUwyOTIgNjRMMzU5IDI5TDQxOCAxMiIgZmlsbD0ibm9uZSIgc3Ryb2tlPSIjZDk5NTAwIiBzdHJva2Utd2lkdGg9IjIuNSIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPjxnIGZpbGw9IiNmZmZhZjAiIHN0cm9rZT0iI2Q5OTUwMCIgc3Ryb2tlLXdpZHRoPSIyLjUiPjxjaXJjbGUgY3g9IjIwIiBjeT0iMTExIiByPSI1Ii8+PGNpcmNsZSBjeD0iODgiIGN5PSI4MiIgcj0iNSIvPjxjaXJjbGUgY3g9IjE1NiIgY3k9IjkxIiByPSI1Ii8+PGNpcmNsZSBjeD0iMjI1IiBjeT0iNTkiIHI9IjUiLz48Y2lyY2xlIGN4PSIyOTIiIGN5PSI2NCIgcj0iNSIvPjxjaXJjbGUgY3g9IjM1OSIgY3k9IjI5IiByPSI1Ii8+PGNpcmNsZSBjeD0iNDE4IiBjeT0iMTIiIHI9IjUiLz48L2c+PC9zdmc+") center bottom/contain no-repeat!important;font-size:0!important}\n@media(max-width:700px){\n .block-container:has(.login-spacer){padding:14px!important}\n .block-container:has(.login-spacer) [data-testid="stColumn"]:has(.login-brand){padding:18px 22px!important;border-radius:27px!important}\n .login-brand .login-title{font-size:41px!important}\n .login-brand .login-subtitle{font-size:14px!important}\n .login-eyebrow{font-size:10px!important;letter-spacing:.15em}\n .login-eyebrow::before,.login-eyebrow::after{width:22px}\n .login-note{height:80px!important}\n}\n@media(max-height:760px){.block-container:has(.login-spacer){justify-content:flex-start!important}.login-note{height:75px!important}}\n\n/* COMPACT LOGIN FIX — controls real Streamlit wrappers and internal gaps. */\n.stApp:has(.login-spacer) .block-container:has(.login-spacer){padding:12px 14px!important;min-height:100vh!important;justify-content:center!important}\n.stApp:has(.login-spacer) [data-testid="stColumn"]:has(.login-brand){flex:0 1 570px!important;width:min(570px,100%)!important;max-width:570px!important;padding:14px 34px 12px!important;border-radius:35px!important;box-sizing:border-box!important}\n.stApp:has(.login-spacer) [data-testid="stColumn"]:has(.login-brand) > div[data-testid="stVerticalBlock"]{gap:.48rem!important}\n.stApp:has(.login-spacer) [data-testid="stColumn"]:has(.login-brand) [data-testid="stVerticalBlock"]{gap:.5rem!important}\n.stApp:has(.login-spacer) .login-brand{margin:0 auto 4px!important}\n.stApp:has(.login-spacer) .login-brand img{height:72px!important;width:120px!important}\n.stApp:has(.login-spacer) .login-brand .login-title{font-size:45px!important;margin:9px 0 5px!important;line-height:1.06!important}\n.stApp:has(.login-spacer) .login-brand .login-subtitle{font-size:14px!important;line-height:1.3!important}\n.stApp:has(.login-spacer) .login-eyebrow{margin-top:3px!important;font-size:11px!important}\n.stApp:has(.login-spacer) [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor){border:0!important;border-radius:0!important;background:transparent!important;box-shadow:none!important;padding:0!important}\n.stApp:has(.login-spacer) [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) > div{border:0!important;padding:0!important;background:transparent!important;box-shadow:none!important}\n.stApp:has(.login-spacer) [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-testid="stForm"]{border:0!important;border-radius:0!important;padding:0!important;background:transparent!important;box-shadow:none!important}\n.stApp:has(.login-spacer) [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-baseweb="input"]{min-height:43px!important}\n.stApp:has(.login-spacer) [data-testid="stVerticalBlockBorderWrapper"]:has(.login-form-anchor) [data-testid="stFormSubmitButton"] button{min-height:49px!important;height:49px!important;font-size:18px!important;color:#fff!important}\n.stApp:has(.login-spacer) .login-note{height:64px!important;margin:3px 0 0!important}\n.stApp:has(.login-spacer) [data-testid="stColumn"]:has(.login-brand) [data-testid="stElementContainer"]{margin-bottom:0!important}\n@media(max-width:700px){.stApp:has(.login-spacer) [data-testid="stColumn"]:has(.login-brand){max-width:100%!important;padding:14px 18px!important}.stApp:has(.login-spacer) .login-brand .login-title{font-size:37px!important}}\n\n/* DEFINITIVE LOGIN CARD: keyed Streamlit container, not an inferred column selector. */\n.stApp:has(.login-spacer) .st-key-tesph_login_card {\n width:min(580px,calc(100vw - 32px))!important;\n max-width:580px!important;\n margin:18px auto!important;\n padding:20px 38px 14px!important;\n box-sizing:border-box!important;\n border:1px solid #e5cba8!important;\n border-radius:38px!important;\n background:linear-gradient(150deg,#fffefd,#fffaf5)!important;\n box-shadow:0 14px 34px #6c421a25!important;\n}\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stVerticalBlock"]{gap:.6rem!important}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-brand{margin:0 auto 2px!important}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-brand img{height:72px!important;width:120px!important}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-title{font-size:43px!important;margin:10px 0 6px!important;line-height:1.08!important}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-subtitle{font-size:14px!important;line-height:1.3!important;margin-bottom:4px!important}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-eyebrow{font-size:10px!important;margin-top:2px!important}\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stForm"]{border:none!important;box-shadow:none!important;background:transparent!important;padding:0!important}\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stVerticalBlockBorderWrapper"],\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stVerticalBlockBorderWrapper"]>div{border:none!important;box-shadow:none!important;background:transparent!important;padding:0!important}\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-baseweb="input"]{min-height:44px!important}\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stFormSubmitButton"] button{height:49px!important;min-height:49px!important;font-size:18px!important;color:white!important}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-note{height:65px!important;margin:4px 0 0!important}\n.stApp:has(.login-spacer) .block-container:has(.login-spacer){min-height:100vh!important;padding:10px 14px!important;justify-content:center!important}\n@media(max-width:650px){.stApp:has(.login-spacer) .st-key-tesph_login_card{padding:16px 22px 10px!important;border-radius:28px!important}}\n\n\n/* FINAL LOGIN REFINEMENTS — dedicated Streamlit card, desktop and mobile */\n.stApp:has(.login-spacer) .st-key-tesph_login_card{\n width:min(510px,calc(100vw - 36px))!important;\n max-width:510px!important;\n margin:0 auto!important;\n padding:18px 34px 9px!important;\n position:relative!important;\n overflow:hidden!important;\n border-radius:34px!important;\n}\n.stApp:has(.login-spacer) .st-key-tesph_login_card > div{position:relative!important;z-index:1!important}\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stVerticalBlock"]{gap:.32rem!important}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-brand{margin:0 auto 0!important}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-brand img{width:145px!important;height:96px!important;object-fit:contain!important}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-eyebrow{margin-top:0!important;margin-bottom:0!important;line-height:1.2!important}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-title{font-size:43px!important;line-height:1.06!important;margin:5px 0 1px!important}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-subtitle{font-size:14px!important;line-height:1.3!important;margin:0 auto 4px!important}\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stForm"]{border:0!important;padding:0!important;background:transparent!important}\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stTextInput"] [data-baseweb="input"]{position:relative!important;}\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stTextInput"] [data-baseweb="input"]::before{content:"";display:block;position:absolute;left:12px;top:50%;transform:translateY(-50%);width:19px;height:19px;background-position:center;background-size:contain;background-repeat:no-repeat;pointer-events:none;z-index:2}\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stTextInput"]:has(input[type="text"]) [data-baseweb="input"]::before{background-image:url("data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCIgZmlsbD0ibm9uZSIgc3Ryb2tlPSIjOWI3YzVkIiBzdHJva2Utd2lkdGg9IjEuOCIgc3Ryb2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5kIj48Y2lyY2xlIGN4PSIxMiIgY3k9IjgiIHI9IjQiLz48cGF0aCBkPSJNNC41IDIwdi0xLjVhNy41IDcuNSAwIDAgMSAxNSAwVjIwWiIvPjwvc3ZnPg==")}\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stTextInput"]:has(input[type="password"]) [data-baseweb="input"]::before{background-image:url("data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCIgZmlsbD0ibm9uZSIgc3Ryb2tlPSIjOWI3YzVkIiBzdHJva2Utd2lkdGg9IjEuOCIgc3Ryb2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5kIj48cmVjdCB4PSI1IiB5PSIxMCIgd2lkdGg9IjE0IiBoZWlnaHQ9IjExIiByeD0iMiIvPjxwYXRoIGQ9Ik04IDEwVjdhNCA0IDAgMCAxIDggMHYzIi8+PHBhdGggZD0iTTEyIDE1djIiLz48L3N2Zz4=")}\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stTextInput"] input{padding-left:41px!important}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-note{position:relative!important;z-index:1!important;height:105px!important;width:100%!important;margin:4px auto 0!important;background:url("data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCA0MjAgMTIwIj48ZGVmcz48bGluZWFyR3JhZGllbnQgaWQ9ImIiIHgxPSIwIiB5MT0iMCIgeDI9IjAiIHkyPSIxIj48c3RvcCBzdG9wLWNvbG9yPSIjZWZiNTQ0IiBzdG9wLW9wYWNpdHk9Ii40MiIvPjxzdG9wIG9mZnNldD0iMSIgc3RvcC1jb2xvcj0iI2Y0Yzk3NyIgc3RvcC1vcGFjaXR5PSIuMDgiLz48L2xpbmVhckdyYWRpZW50PjwvZGVmcz48ZyBmaWxsPSJ1cmwoI2IpIj48cmVjdCB4PSI2OCIgeT0iODkiIHdpZHRoPSIyNCIgaGVpZ2h0PSIyNyIvPjxyZWN0IHg9IjEyMyIgeT0iNzYiIHdpZHRoPSIyNCIgaGVpZ2h0PSI0MCIvPjxyZWN0IHg9IjE3OCIgeT0iODQiIHdpZHRoPSIyNCIgaGVpZ2h0PSIzMiIvPjxyZWN0IHg9IjIzMyIgeT0iNTQiIHdpZHRoPSIyNCIgaGVpZ2h0PSI2MiIvPjxyZWN0IHg9IjI4OCIgeT0iNjMiIHdpZHRoPSIyNCIgaGVpZ2h0PSI1MyIvPjxyZWN0IHg9IjM0MyIgeT0iMjAiIHdpZHRoPSIyNCIgaGVpZ2h0PSI5NiIvPjwvZz48cGF0aCBkPSJNMjAgMTA1TDgwIDc2TDEzNSA4M0wxOTAgNTVMMjQ1IDYzTDMwMCAzMEwzNTUgMTIiIGZpbGw9Im5vbmUiIHN0cm9rZT0iI2Q5OTUwMCIgc3Ryb2tlLXdpZHRoPSIyLjUiIHN0cm9rZS1saW5lam9pbj0icm91bmQiLz48ZyBmaWxsPSIjZmZmYWYwIiBzdHJva2U9IiNkOTk1MDAiIHN0cm9rZS13aWR0aD0iMiI+PGNpcmNsZSBjeD0iMjAiIGN5PSIxMDUiIHI9IjQiLz48Y2lyY2xlIGN4PSI4MCIgY3k9Ijc2IiByPSI0Ii8+PGNpcmNsZSBjeD0iMTM1IiBjeT0iODMiIHI9IjQiLz48Y2lyY2xlIGN4PSIxOTAiIGN5PSI1NSIgcj0iNCIvPjxjaXJjbGUgY3g9IjI0NSIgY3k9IjYzIiByPSI0Ii8+PGNpcmNsZSBjeD0iMzAwIiBjeT0iMzAiIHI9IjQiLz48Y2lyY2xlIGN4PSIzNTUiIGN5PSIxMiIgcj0iNCIvPjwvZz48L3N2Zz4=") center bottom/contain no-repeat!important}\n.stApp:has(.login-spacer) .st-key-tesph_login_card::after{content:"";position:absolute;z-index:0;pointer-events:none;bottom:0;left:0;right:0;height:116px;background:url("data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCA1MjAgMTM1Ij48ZGVmcz48bGluZWFyR3JhZGllbnQgaWQ9InciIHgyPSIwIiB5Mj0iMSI+PHN0b3Agc3RvcC1jb2xvcj0iI2ZmZGY5ZSIgc3RvcC1vcGFjaXR5PSIuNDUiLz48c3RvcCBvZmZzZXQ9IjEiIHN0b3AtY29sb3I9IiNmZmY0ZGYiIHN0b3Atb3BhY2l0eT0iLjMiLz48L2xpbmVhckdyYWRpZW50PjwvZGVmcz48cGF0aCBkPSJNMCA3N1E5MCAyNCAxNzIgODRUMzU1IDc2VDUyMCA0MlYxMzVIMFoiIGZpbGw9InVybCgjdykiLz48cGF0aCBkPSJNMCAxMDRRODggNjUgMTY2IDExMVQzNTEgMTAzVDUyMCA3OFYxMzVIMFoiIGZpbGw9IiNmZmVmY2YiIG9wYWNpdHk9Ii42NSIvPjwvc3ZnPg==") center bottom/100% 100% no-repeat!important}\n@media(max-width:650px){.stApp:has(.login-spacer) .st-key-tesph_login_card{padding:14px 23px 8px!important;width:min(510px,calc(100vw - 24px))!important}.stApp:has(.login-spacer) .st-key-tesph_login_card .login-title{font-size:37px!important}}\n\n/* 2026-11-19 final requested adjustments: only keyed login card */\n.stApp:has(.login-spacer) .st-key-tesph_login_card{\n width:min(480px,calc(100vw - 28px))!important;\n max-width:480px!important;\n margin:0 auto!important;\n padding:16px 30px 7px!important;\n box-sizing:border-box!important;\n overflow:hidden!important;\n}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-brand img{width:156px!important;height:102px!important}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-eyebrow{margin-top:0!important;margin-bottom:-2px!important}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-title{margin:3px 0 0!important}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-subtitle{margin:-2px auto 4px!important}\n/* Use input background icons, not pseudo-elements on Streamlit\'s generated wrappers. */\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stTextInput"] input:not([type="password"]){\n background-image:url("data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCIgZmlsbD0ibm9uZSIgc3Ryb2tlPSIjOTY3MzRlIiBzdHJva2Utd2lkdGg9IjEuOSIgc3Ryb2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5kIj48Y2lyY2xlIGN4PSIxMiIgY3k9IjgiIHI9IjQiLz48cGF0aCBkPSJNNC41IDIwYy4zLTQuMyAzLTYuNSA3LjUtNi41czcuMiAyLjIgNy41IDYuNSIvPjwvc3ZnPg==")!important;\n background-position:13px center!important;background-repeat:no-repeat!important;background-size:19px 19px!important;\n padding-left:43px!important;\n}\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stTextInput"] input[type="password"]{\n background-image:url("data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCIgZmlsbD0ibm9uZSIgc3Ryb2tlPSIjOTY3MzRlIiBzdHJva2Utd2lkdGg9IjEuOSIgc3Ryb2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5kIj48cmVjdCB4PSI1IiB5PSIxMCIgd2lkdGg9IjE0IiBoZWlnaHQ9IjExIiByeD0iMiIvPjxwYXRoIGQ9Ik04IDEwVjdhNCA0IDAgMCAxIDggMHYzIi8+PGNpcmNsZSBjeD0iMTIiIGN5PSIxNS41IiByPSIxIi8+PC9zdmc+")!important;\n background-position:13px center!important;background-repeat:no-repeat!important;background-size:19px 19px!important;\n padding-left:43px!important;\n}\n/* Keep chart foreground and extend wave illustration edge-to-edge behind it. */\n.stApp:has(.login-spacer) .st-key-tesph_login_card::after{\n left:0!important;right:0!important;width:100%!important;\n bottom:0!important;height:116px!important;\n background-size:100% 100%!important;\n background-position:center bottom!important;\n background-repeat:no-repeat!important;\n}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-note{height:105px!important;margin:4px auto 0!important}\n@media(max-width:650px){.stApp:has(.login-spacer) .st-key-tesph_login_card{width:min(480px,calc(100vw - 24px))!important;padding:14px 22px 7px!important}}\n\n/* 30% SMALLER CARD — final, single authoritative override */\n.stApp:has(.login-spacer) .st-key-tesph_login_card {\n width:min(370px,calc(100vw - 28px))!important;\n max-width:370px!important;\n min-width:0!important;\n margin:0 auto!important;\n padding:12px 20px 0!important;\n transform:translateY(-10vh)!important;\n border-radius:26px!important;\n box-sizing:border-box!important;\n overflow:hidden!important;\n}\n.stApp:has(.login-spacer) .block-container:has(.login-spacer){\n min-height:100vh!important;\n padding:10px 12px!important;\n display:flex!important;\n flex-direction:column!important;\n justify-content:center!important;\n align-items:stretch!important;\n}\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stVerticalBlock"]{gap:.22rem!important;}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-brand{\n display:flex!important;flex-direction:column!important;align-items:center!important;\n gap:0!important;margin:0!important;padding:0!important;\n}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-brand img{\n width:132px!important;height:83px!important;object-fit:contain!important;\n margin:0!important;padding:0!important;\n}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-eyebrow{\n font-size:8px!important;letter-spacing:.18em!important;line-height:1.1!important;\n margin:-2px 0 0!important;gap:7px!important;\n}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-eyebrow::before,\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-eyebrow::after{width:24px!important;}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-title{\n font-size:32px!important;line-height:1.02!important;letter-spacing:-.8px!important;\n margin:2px 0 0!important;padding:0!important;\n}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-subtitle{\n font-size:11px!important;line-height:1.22!important;\n margin:2px auto 0!important;padding:0!important;max-width:100%!important;\n}\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stForm"]{\n gap:.28rem!important;margin:0!important;padding:0!important;\n}\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stTextInput"] label p{\n font-size:12px!important;line-height:1.1!important;\n}\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stTextInput"] [data-baseweb="input"]{\n min-height:38px!important;height:38px!important;border-radius:9px!important;\n}\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stTextInput"] input{\n font-size:12px!important;padding-left:38px!important;\n}\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stFormSubmitButton"] button{\n height:42px!important;min-height:42px!important;font-size:15px!important;border-radius:9px!important;\n}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-note{\n display:block!important;position:relative!important;z-index:1!important;\n width:calc(100% + 40px)!important;max-width:none!important;\n height:83px!important;margin:2px 0 0 -20px!important;\n background-position:center bottom!important;background-size:100% 100%!important;\n background-repeat:no-repeat!important;\n}\n.stApp:has(.login-spacer) .st-key-tesph_login_card::after{\n left:0!important;right:0!important;width:100%!important;\n height:95px!important;bottom:0!important;\n background-size:100% 100%!important;\n background-position:center bottom!important;\n}\n@media(max-width:380px){\n .stApp:has(.login-spacer) .st-key-tesph_login_card{width:calc(100vw - 20px)!important;padding-left:16px!important;padding-right:16px!important;}\n .stApp:has(.login-spacer) .st-key-tesph_login_card .login-note{width:calc(100% + 32px)!important;margin-left:-16px!important;}\n}\n@media(max-height:680px),(max-width:650px){\n .stApp:has(.login-spacer) .st-key-tesph_login_card{transform:none!important;}\n}\n\n/* Latest requested size: 370px -> 481px (+30%); viewport centered. */\n@media (min-width:651px) {\n .stApp:has(.login-spacer) .st-key-tesph_login_card {\n  position:fixed!important;left:50vw!important;top:50dvh!important;\n  transform:translate(-50%,-50%)!important;\n  width:min(481px,calc(100vw - 32px))!important;max-width:481px!important;\n  height:min(774px,calc(100dvh - 28px))!important;min-height:0!important;\n  margin:0!important;padding:20px 26px 0!important;\n  display:flex!important;flex-direction:column!important;\n  box-sizing:border-box!important;overflow:hidden!important;z-index:10!important;\n }\n .stApp:has(.login-spacer) .st-key-tesph_login_card .login-note {\n  width:calc(100% + 52px)!important;margin-left:-26px!important;\n }\n}\n@media (max-width:650px) {\n .stApp:has(.login-spacer) .st-key-tesph_login_card {\n  width:min(481px,calc(100vw - 24px))!important;max-width:481px!important;\n  transform:none!important;margin:12px auto!important;\n }\n}\n\n/* Final viewport breathing room, vertical padding, logo and full-bleed waves */\n@media (min-width:651px) {\n .stApp:has(.login-spacer) .st-key-tesph_login_card {\n   top:50dvh!important;\n   height:min(774px,80dvh)!important;\n   max-height:80dvh!important;\n   padding:22px 26px 0!important;\n }\n}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-brand img {\n width:139px!important;\n height:87px!important;\n}\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stVerticalBlock"] {\n gap:.242rem!important;\n}\n/* Waves reach both inner panel edges regardless of content padding. */\n.stApp:has(.login-spacer) .st-key-tesph_login_card::after {\n left:0!important;\n right:0!important;\n width:100%!important;\n bottom:0!important;\n background-position:center bottom!important;\n background-size:100% 100%!important;\n}\n@media (min-width:651px) {\n .stApp:has(.login-spacer) .st-key-tesph_login_card .login-note {\n  width:calc(100% + 52px)!important;\n  max-width:none!important;\n  margin-left:-26px!important;\n  background-size:100% 100%!important;\n }\n}\n\n/* 2026-11-20: scoped fine adjustments; preserve existing login styling */\n.stApp:has(.login-spacer) .st-key-tesph_login_card {\n isolation:isolate!important;\n}\n/* True full-bleed waves, independent of the chart\'s narrower artwork. */\n.stApp:has(.login-spacer) .st-key-tesph_login_card::after {\n content:""!important;\n position:absolute!important;\n left:0!important;right:0!important;bottom:0!important;\n width:100%!important;height:124px!important;\n background-image:url("data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAxMDAwIDE5MCIgcHJlc2VydmVBc3BlY3RSYXRpbz0ibm9uZSI+PGRlZnM+PGxpbmVhckdyYWRpZW50IGlkPSJ3YXZlQSIgeDE9IjAiIHkxPSIwIiB4Mj0iMCIgeTI9IjEiPjxzdG9wIHN0b3AtY29sb3I9IiNGRkUzQTgiIHN0b3Atb3BhY2l0eT0iLjU4Ii8+PHN0b3Agb2Zmc2V0PSIxIiBzdG9wLWNvbG9yPSIjRkZGMEQzIiBzdG9wLW9wYWNpdHk9Ii43MiIvPjwvbGluZWFyR3JhZGllbnQ+PC9kZWZzPjxwYXRoIGQ9Ik0wIDkyIEMxMzAgOCAyMzIgNDIgMzYwIDExMiBDNTAwIDE5MSA2MzAgMTE5IDc0NCA3MiBDODU2IDI1IDkzMCAzMyAxMDAwIDcyIEwxMDAwIDE5MCBMMCAxOTBaIiBmaWxsPSJ1cmwoI3dhdmVBKSIvPjxwYXRoIGQ9Ik0wIDEzNSBDMTUwIDY5IDIzMiAxMDAgMzQ1IDE0NiBDNDg3IDIwNCA2MDkgMTU1IDczMiAxMTYgQzg1MiA3OCA5NDQgOTQgMTAwMCAxMTUgTDEwMDAgMTkwIEwwIDE5MFoiIGZpbGw9IiNGRkYwRDciIG9wYWNpdHk9Ii44MyIvPjwvc3ZnPg==")!important;\n background-repeat:no-repeat!important;\n background-position:center bottom!important;\n background-size:100% 100%!important;\n z-index:0!important;\n pointer-events:none!important;\n}\n/* Lower chart approximately 3% of panel height, without moving waves. */\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-note {\n position:relative!important;\n z-index:1!important;\n transform:translateY(20px)!important;\n}\n/* Shift only Welcome Back and its subtitle down by ~2% of panel height. */\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-title {\n transform:translateY(13px)!important;\n}\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-subtitle {\n transform:translateY(13px)!important;\n}\n/* Move Sign In away from Forgot Password; maintain checkbox/link row. */\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stFormSubmitButton"] {\n margin-top:12px!important;\n}\n/* Reduce form fields and Sign In button width by 7%, centered. */\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stTextInput"],\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stFormSubmitButton"] {\n width:93%!important;\n max-width:93%!important;\n margin-left:auto!important;\n margin-right:auto!important;\n}\n/* Ensure foreground controls remain above the decorative waves. */\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stForm"] {\n position:relative!important;\n z-index:2!important;\n}\n\n/* Align Remember Me and Forgot Password with the 93%-width inputs and button. */\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stHorizontalBlock"]:has(.login-forgot-wrap) {\n width:93%!important;\n max-width:93%!important;\n margin-left:auto!important;\n margin-right:auto!important;\n}\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stHorizontalBlock"]:has(.login-forgot-wrap) [data-testid="stColumn"]:first-child {\n padding-left:0!important;\n}\n.stApp:has(.login-spacer) .st-key-tesph_login_card [data-testid="stHorizontalBlock"]:has(.login-forgot-wrap) [data-testid="stColumn"]:last-child {\n padding-right:0!important;\n}\n/* Enlarge only the chart illustration by 4%; retain full-bleed wave layer. */\n.stApp:has(.login-spacer) .st-key-tesph_login_card .login-note {\n background-size:104% 104%!important;\n background-position:center bottom!important;\n}\n</style>\n'
def render_login_screen() -> None:
    """Render the local authorized-user login screen."""
    from utils.account_store import reset_password_with_token
    reset_token = st.query_params.get("reset_token")
    forgot_requested = st.query_params.get("forgot_password") == "1"
    if forgot_requested:
        st.query_params.pop("forgot_password", None)
    _cancel_session_timeout_reload()
    st.markdown("""<style>
        .stApp:has(.login-spacer), [data-testid="stAppViewContainer"]:has(.login-spacer) {
            background-image:none !important; background-color:#F8F6F1 !important;
            --tesph-text:#252525; --tesph-text-muted:#706B63;
        }
        </style>""", unsafe_allow_html=True)
    st.markdown(_TESPH_LUXURY_LOGIN_CSS, unsafe_allow_html=True)
    st.markdown('<div class="login-spacer"></div>', unsafe_allow_html=True)
    with st.container(key="tesph_login_card"):
        business_name = get_business_name()
        st.markdown(
            f'<div class="login-brand"><img src="{_logo_data_uri()}" alt="TheEverythingShopPH logo">'
                        '<div class="login-eyebrow">Decision Support System</div>'
            '<h1 class="login-title">Welcome Back</h1>'
            f'<p class="login-subtitle">Sign in to access {html.escape(business_name)}<br>Decision Support System.</p></div>',
            unsafe_allow_html=True,
        )
        if reset_token:
            with st.container(border=False):
                st.markdown('<span class="login-form-anchor" aria-hidden="true"></span>', unsafe_allow_html=True)
                st.subheader("Reset password")
                new_password = st.text_input("New Password", type="password", placeholder="Enter a new password")
                confirm_password = st.text_input("Confirm New Password", type="password", placeholder="Confirm your new password")
                if st.button("Reset Password", type="primary", width="stretch"):
                    if new_password != confirm_password:
                        st.error("Passwords do not match.")
                    else:
                        ok, message = reset_password_with_token(str(reset_token), new_password)
                        if ok:
                            st.success(message)
                            st.query_params.clear()
                        else:
                            st.error(message)
            return
        with st.container(border=False):
            st.markdown('<span class="login-form-anchor" aria-hidden="true"></span>', unsafe_allow_html=True)
            pending_2fa_user = st.session_state.get("pending_2fa_username")
            if pending_2fa_user:
                st.markdown('<span class="two-factor-verification-anchor" aria-hidden="true"></span>', unsafe_allow_html=True)
                st.subheader("Two-factor verification")
                st.caption("Enter the 6-digit code from Google Authenticator.")
                two_factor_code = st.text_input("Authentication Code", max_chars=6, placeholder="000000")
                verify_col, cancel_col = st.columns((1, 1), gap="small")
                with verify_col:
                    if st.button("Verify", type="primary", width="stretch"):
                        if verify_user_two_factor(str(pending_2fa_user), two_factor_code):
                            st.session_state.pop("pending_2fa_username", None)
                            start_authenticated_session(str(pending_2fa_user), remember=bool(st.session_state.pop("pending_2fa_remember", False)))
                            st.rerun()
                        st.error("Invalid authentication code.")
                with cancel_col:
                    if st.button("Cancel", width="stretch"):
                        st.session_state.pop("pending_2fa_username", None)
                        st.rerun()
                return
            with st.form("prototype_login_form"):
                login_error_slot = st.empty()
                username = st.text_input("Username", placeholder="Enter your username")
                password = st.text_input("Password", type="password", placeholder="Enter your password")
                st.markdown(
                    '<span class="login-options-anchor" aria-hidden="true"></span>',
                    unsafe_allow_html=True,
                )
                option_left, option_right = st.columns((1, 1), vertical_alignment="center")
                with option_left:
                    remember_me = st.checkbox("Remember Me")
                with option_right:
                    st.markdown(
                        '<div class="login-forgot-wrap"><a class="login-forgot-link" href="?forgot_password=1" target="_self">Forgot Password?</a></div>',
                        unsafe_allow_html=True,
                    )
                submitted = st.form_submit_button("Sign In  →", type="primary", width="stretch")
            if submitted:
                if not is_authentication_configured():
                    st.error("Local authorized-user access is not configured. Add the local auth configuration and restart the app.")
                elif authenticate(username.strip(), password):
                    if is_two_factor_enabled(username.strip()):
                        st.session_state["pending_2fa_remember"] = remember_me
                        st.session_state["pending_2fa_username"] = username.strip()
                        st.rerun()
                    start_authenticated_session(username.strip(), remember=remember_me)
                    st.rerun()
                else:
                    login_error_slot.error("Invalid username or password.")
        if forgot_requested:
            _forgot_password_dialog()
        st.markdown(
            '<p class="login-note">Smarter insights for sales, demand, inventory, and replenishment decisions.</p>',
            unsafe_allow_html=True,
        )


def guard_protected_page() -> None:
    """Show the login screen when a page is opened outside the main router."""
    initialize_app_state()
    if not is_authenticated():
        inject_global_styles()
        hide_sidebar_for_logged_out_user()
        render_login_screen()
        st.stop()


def _render_timeout_script(script: str) -> None:
    if hasattr(st, "html"):
        st.html(script, unsafe_allow_javascript=True)
    else:
        st_components.html(script, height=0, width=0)


def _cancel_session_timeout_reload() -> None:
    """Cancel any pending timeout reload when the login screen is shown."""
    script = """
    <script>
    (() => {
        const browser = window.parent;
        const timerKey = "__tesphSessionTimeoutTimer";
        const guardKey = "__tesphSessionTimeoutGuardKey";
        const storageKey = "tesph.session_timeout.active_session";
        const storage = browser.sessionStorage;
        const timer = browser[timerKey];
        if (timer !== undefined && timer !== null) browser.clearTimeout(timer);
        browser[timerKey] = null;
        const currentGuard = browser[guardKey];
        if (currentGuard) storage.removeItem(currentGuard);
        const currentSession = storage.getItem(storageKey);
        if (currentSession) storage.removeItem(`tesph.session_timeout.reloaded:${currentSession}`);
        storage.removeItem(storageKey);
        browser[guardKey] = null;
        browser.__tesphSessionTimeoutStorage = null;
    })();
    </script>
    """
    _render_timeout_script(script)


def _session_timeout_reload_timer() -> None:
    """Schedule one guarded reload to let authentication evaluate inactivity."""
    last_activity = st.session_state.get("_last_activity_time")
    if last_activity is None:
        return
    session_id = st.session_state.get("_authenticated_session_id")
    if not session_id:
        # Preserve timeout behavior for sessions that predate this guard.
        session_id = uuid4().hex
        st.session_state["_authenticated_session_id"] = session_id
    timeout_seconds = get_session_timeout_minutes() * 60
    remaining_seconds = float(last_activity) + timeout_seconds - time.time()
    delay_ms = max(1_000, int(remaining_seconds * 1_000) + 1_000)
    session_id_json = json.dumps(str(session_id))
    script = f"""
    <script>
    (() => {{
        const browser = window.parent;
        const storage = browser.sessionStorage;
        const sessionId = {session_id_json};
        const activeSessionKey = "tesph.session_timeout.active_session";
        const reloadKeyPrefix = "tesph.session_timeout.reloaded:";
        const priorSession = storage.getItem(activeSessionKey);
        if (priorSession !== sessionId) {{
            if (priorSession) storage.removeItem(reloadKeyPrefix + priorSession);
            storage.setItem(activeSessionKey, sessionId);
        }}

        const reloadKey = reloadKeyPrefix + sessionId;
        const timerKey = "__tesphSessionTimeoutTimer";
        const guardKey = "__tesphSessionTimeoutGuardKey";
        const currentTimer = browser[timerKey];
        if (currentTimer !== undefined && currentTimer !== null) {{
            browser.clearTimeout(currentTimer);
        }}
        browser[timerKey] = null;
        browser[guardKey] = reloadKey;
        browser.__tesphSessionTimeoutStorage = storage;

        if (!browser.__tesphSessionTimeoutActivityListener) {{
            const rearmTimeout = () => {{
                const activeGuardKey = browser[guardKey];
                const activeStorage = browser.__tesphSessionTimeoutStorage;
                if (activeGuardKey && activeStorage) activeStorage.removeItem(activeGuardKey);
            }};
            ["pointerdown", "keydown", "wheel", "touchstart"].forEach((eventName) => {{
                browser.addEventListener(eventName, rearmTimeout, {{ passive: true, capture: true }});
            }});
            browser.__tesphSessionTimeoutActivityListener = true;
        }}

        if (storage.getItem(reloadKey) === "1") return;
        browser[timerKey] = browser.setTimeout(() => {{
            if (storage.getItem(reloadKey) === "1") return;
            storage.setItem(reloadKey, "1");
            browser[timerKey] = null;
            browser.location.reload();
        }}, {delay_ms});
    }})();
    </script>
    """
    _render_timeout_script(script)


def render_product_pagination(
    page: int,
    pages: int,
    total: int,
    *,
    key: str,
    previous_key: str,
    next_key: str,
    number_key_prefix: str,
    move_page: Callable[[int], None],
    compact: bool = False,
) -> None:
    """Render numbered product navigation with page-specific widget keys."""
    numbers: Sequence[int] = range(1, pages + 1)
    if compact and pages > 6:
        start = max(2, min(page - 1, pages - 3))
        numbers = (1, *range(start, start + 3), pages)

    with st.container(key=key, border=True):
        left, center, right = st.columns(3, vertical_alignment="center")
        left.button("Previous", icon=":material/chevron_left:", key=previous_key,
                    disabled=page <= 1, on_click=move_page, args=(-1,))
        with center, st.container(key=f"{key}_numbers", horizontal=True, wrap=True,
                                  horizontal_alignment="center", vertical_alignment="center", gap="xsmall"):
            st.html(
                '<div class="tesph-product-page-summary">'
                '<span class="tesph-product-page-package" aria-hidden="true"></span>'
                f'<strong aria-current="page">Page {page} of {pages}</strong>'
                '<span aria-hidden="true">·</span>'
                f'<span>{total:,} products</span></div>',
                width="content",
            )
            previous_number = 0
            for number in numbers:
                if number > previous_number + 1:
                    st.html('<span class="tesph-product-page-ellipsis" aria-label="Skipped pages">…</span>',
                            width="content")
                st.button(str(number), key=f"{number_key_prefix}{number}",
                          type="primary" if number == page else "secondary",
                          on_click=move_page, args=(number - page,))
                previous_number = number
        right.button("Next", icon=":material/chevron_right:", icon_position="right",
                     key=next_key, disabled=page >= pages, on_click=move_page, args=(1,))


def render_page_intro(title: str, description: str, icon: str, *, page_file: str) -> None:
    """Render the shared heading for a main application page."""
    illustration = base64.b64encode(icon_svg(icon, size=36, color="#fff").encode()).decode("ascii")
    st.html(
        '<header class="tesph-page-intro"><span class="tesph-page-intro-icon" aria-hidden="true">'
        + f'<img src="data:image/svg+xml;base64,{illustration}" width="36" height="36" alt="">'
        + f'</span><div>{page_eyebrow(page_file)}<h1>{html.escape(title)}</h1>'
        + f'<p>{html.escape(description)}</p></div></header>'
    )


@st.fragment
def render_page_shell(title: str, breadcrumb: str) -> None:
    """Render the Figma-inspired topbar consistently on every approved page."""
    if not is_authenticated():
        st.rerun(scope="app")
    _session_timeout_reload_timer()
    st.session_state.pop("show_logout_dialog", None)
    current_page = f"{breadcrumb}:{title}"
    page_changed = st.session_state.get("_topbar_active_page") != current_page
    if page_changed:
        st.session_state["show_notifications_panel"] = False
        st.session_state["show_profile_menu"] = False
        if title != "Settings":
            for key in (
                "show_edit_profile_dialog",
                "show_change_password_dialog",
                "show_two_factor_dialog",
                "open_profile_from_topbar",
                "profile_full_name",
            ):
                st.session_state.pop(key, None)
        st.session_state["_topbar_active_page"] = current_page
    if page_changed:
        st.html(
            '<style>@media (prefers-reduced-motion: no-preference) {'
            ':is(.pf-hero,.db-hero,.sp-hero,.tesph-sf-hero,.ir-hero,.rr-hero,.du-hero,.tesph-page-intro) '
            '{animation:tesph-enter var(--tesph-motion) var(--tesph-motion-ease)}'
            '}</style>'
        )
    generate_system_notifications()
    topbar_state_class = "tesph-topbar-collapsed" if st.session_state.get(SIDEBAR_COLLAPSED_KEY, False) else "tesph-topbar-expanded"
    business_name = html.escape(get_business_name())
    username = str(st.session_state.get("authenticated_username") or "")
    profile = get_account_profile(username) if username else None
    raw_name = profile.full_name if profile is not None else username or "Administrator"
    display_name = html.escape(raw_name)
    initials = "".join(part[0] for part in raw_name.replace("_", " ").replace("-", " ").split()[:2]).upper()
    initials = "".join(character for character in (initials or raw_name[:2] or "AD") if character.isalnum())[:2].upper() or "AD"
    count = unread_count()
    st.markdown(
        f'<div class="tesph-topbar-spacer" aria-hidden="true"></div>'
        f'<style>div.st-key-topbar_notifications button::after {{ content:"{count}"; display:{"block" if count else "none"}; position:absolute; top:.12rem; right:.05rem; min-width:1rem; height:1rem; padding:0 .25rem; box-sizing:border-box; border:1px solid rgba(255,255,255,.75); border-radius:999px; background:#B84F3F; color:#FFFFFF; font-size:.64rem; font-weight:800; line-height:.9rem; text-align:center; }} div.st-key-topbar_profile button::before {{ content:"{initials}"; }}</style>'
        f'<header class="tesph-topbar {topbar_state_class}">'
        f'<div class="topbar-brand"><img src="{_logo_data_uri()}" alt="{business_name} logo"><div><div class="topbar-brand-name">{business_name}</div><div class="topbar-brand-subtitle">Decision Support</div></div></div>'
        f'<div class="topbar-page"><div class="topbar-breadcrumb">{breadcrumb}</div><div class="topbar-title">{title}</div></div>'
        f'<div class="topbar-right">{data_status_indicator()}<div class="topbar-divider"></div><div class="topbar-control-reservation" aria-hidden="true"></div></div>'
        f'</header>',
        unsafe_allow_html=True,
    )
    if st.button("", key="topbar_notifications", help="Notifications", icon=":material/notifications:"):
        st.session_state["show_notifications_panel"] = not st.session_state.get("show_notifications_panel", False)
        st.session_state["show_profile_menu"] = False
    if st.button(f"**{display_name}**\n\nAdministrator", key="topbar_profile", help=f"Profile menu for {raw_name}"):
        st.session_state["show_profile_menu"] = not st.session_state.get("show_profile_menu", False)
        st.session_state["show_notifications_panel"] = False
    if st.session_state.get("show_notifications_panel"):
        notifications = get_all_notifications()
        if notifications:
            items = []
            for item in notifications[:5]:
                title_html = html.escape(str(item.get("title") or "Notification"))
                message_html = html.escape(str(item.get("message") or ""))
                time_html = html.escape(format_notification_time(str(item.get("timestamp") or "")))
                items.append(
                    '<div class="topbar-notification-item">'
                    f'<div class="topbar-notification-head"><span>{title_html}</span><span class="topbar-notification-time">{time_html}</span></div>'
                    f'<div class="topbar-notification-copy" style="font-size:.68rem;line-height:1.35;">{message_html}</div></div>'
                )
            st.markdown(
                '<div class="topbar-panel topbar-panel-notifications"><div class="topbar-panel-title">Notifications</div>'
                + "".join(items)
                + "</div>",
                unsafe_allow_html=True,
            )
            mark_all_read()
        else:
            st.markdown(
                '<div class="topbar-panel topbar-panel-notifications"><div class="topbar-panel-title">Notifications</div>'
                '<div class="topbar-empty">No ETL processing, data freshness, or stock-out risk notifications are available.</div></div>',
                unsafe_allow_html=True,
            )
    if st.session_state.get("show_profile_menu"):
        st.markdown(
            '<div class="topbar-panel topbar-panel-profile">'
            '<div class="topbar-profile-head">'
            f'<div class="topbar-profile-avatar">{initials}</div>'
            '<div>'
            f'<div class="topbar-profile-name">{display_name}</div>'
            '<div class="topbar-profile-role">Administrator</div>'
            '</div>'
            '</div>'
            '</div>',
            unsafe_allow_html=True,
        )
        if st.button("Edit Profile", key="profile_action", width="stretch"):
            st.session_state["show_profile_menu"] = False
            st.session_state["show_notifications_panel"] = False
            st.session_state["open_profile_from_topbar"] = True
            st.switch_page("pages/settings.py")
        if st.button("Log Out", key="logout_action", width="stretch"):
            st.session_state["show_profile_menu"] = False
            st.session_state["show_notifications_panel"] = False
            _logout_dialog()


@st.dialog("Log Out")
def _logout_dialog() -> None:
    st.markdown(
        """
        <style>
        [data-testid="stDialog"]:has(.logout-dialog-anchor) {
            display:flex !important;
            align-items:center !important;
            justify-content:center !important;
        }
        section[role="dialog"]:has(.logout-dialog-anchor) {
            margin:auto !important;
            width:25rem !important;
            max-width:calc(100vw - 2rem) !important;
            border-radius:8px !important;
            overflow:hidden !important;
        }
        section[role="dialog"]:has(.logout-dialog-anchor) > h2[slot="title"] {
            height:0 !important;
            min-height:0 !important;
            margin:0 !important;
            padding:0 !important;
            overflow:hidden !important;
        }
        section[role="dialog"]:has(.logout-dialog-anchor) > h2[slot="title"] [data-testid="stMarkdownContainer"] {
            display:none !important;
        }
        section[role="dialog"]:has(.logout-dialog-anchor) > h2[slot="title"] + div {
            padding:1.05rem 1.25rem 1.15rem !important;
        }
        section[role="dialog"]:has(.logout-dialog-anchor) [data-testid="stVerticalBlock"] {
            gap:0 !important;
        }
        section[role="dialog"]:has(.logout-dialog-anchor) [data-testid="stElementContainer"]:has(.logout-dialog-anchor) {
            display:none !important;
            height:0 !important;
            margin:0 !important;
            padding:0 !important;
            overflow:hidden !important;
        }
        section[role="dialog"]:has(.logout-dialog-anchor) [data-testid="stElementContainer"]:has(.logout-dialog-body) {
            margin:0 !important;
            padding:0 !important;
        }
        .logout-dialog-body {
            display:flex;
            flex-direction:column;
            align-items:center;
            margin:0 !important;
            padding:0 !important;
            text-align:center;
        }
        .logout-dialog-icon {
            display:grid;
            place-items:center;
            width:3.125rem;
            height:3.125rem;
            align-self:center;
            margin:0 0 .75rem;
            border-radius:999px;
            background:#FEF7E7;
            color:#D9980F;
        }
        .logout-dialog-title {
            margin:0 0 .62rem !important;
            color:#252525 !important;
            font-size:1.05rem !important;
            font-weight:850 !important;
            line-height:1.25 !important;
            text-align:center !important;
        }
        .logout-dialog-copy {
            max-width:18rem;
            margin:0 auto .18rem !important;
            color:#625C54 !important;
            font-size:.72rem !important;
            line-height:1.35 !important;
            text-align:center !important;
        }
        .logout-dialog-copy:last-child { margin-bottom:.75rem !important; }
        section[role="dialog"]:has(.logout-dialog-anchor) [data-testid="stHorizontalBlock"] {
            gap:.75rem !important;
            margin-top:1.05rem !important;
        }
        div.st-key-cancel_logout button,
        div.st-key-confirm_logout button {
            min-height:2.35rem !important;
            border-radius:6px !important;
            font-size:.78rem !important;
            font-weight:600 !important;
            box-shadow:none !important;
        }
        div.st-key-cancel_logout button {
            border-color:#D8D2C9 !important;
            background:#FFFFFF !important;
            color:#252525 !important;
        }
        div.st-key-confirm_logout button {
            border-color:#D9980F !important;
            background:#D9980F !important;
            color:#1F1A12 !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.markdown('<span class="logout-dialog-anchor" aria-hidden="true"></span>', unsafe_allow_html=True)
    st.markdown(
        f"""
        <div class="logout-dialog-body">
            <div class="logout-dialog-icon">{icon_svg("log_out", size=22, color="#D9980F")}</div>
            <p class="logout-dialog-title">Log Out</p>
            <p class="logout-dialog-copy">Are you sure you want to log out?</p>
            <p class="logout-dialog-copy">You will need to sign in again to access<br>TheEverythingShopPH.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    cancel_col, logout_col = st.columns(2)
    with cancel_col:
        if st.button("Cancel", key="cancel_logout", width="stretch"):
            st.rerun()
    with logout_col:
        if st.button("Log Out", key="confirm_logout", type="primary", width="stretch"):
            logout()
            st.rerun()


def page_hero_header(
    title: str,
    subtitle: str | None = None,
    icon: str = "bar_chart",
    right_content: str | None = None,
    tag: str | None = None,
) -> None:
    """Render the standard hero header matching the reference designs."""
    tag_html = f'<div class="hero-header-tag">{html.escape(tag)}</div>' if tag else ""
    sub_html = f'<p class="hero-header-subtitle">{html.escape(subtitle)}</p>' if subtitle else ""
    right_html = f'<div class="hero-header-right">{right_content}</div>' if right_content else ""
    if icon:
        if icon.strip().startswith("<svg") or icon.strip().startswith("<span"):
            icon_rendered = icon
        else:
            icon_rendered = icon_svg(icon, size=24, color="#D99500")
        icon_html = f'<div class="hero-header-icon">{icon_rendered}</div>'
    else:
        icon_html = ""
    st.markdown(
        f'<div class="hero-header-container">'
        f'  <div class="hero-header-left">'
        f'    {icon_html}'
        f'    <div>'
        f'      {tag_html}'
        f'      <h1 class="hero-header-title">{html.escape(title)}</h1>'
        f'      {sub_html}'
        f'    </div>'
        f'  </div>'
        f'  {right_html}'
        f'</div>',
        unsafe_allow_html=True,
    )


def card_header(
    title: str,
    subtitle: str | None = None,
    right_text: str | None = None,
    class_name: str | None = None,
    subtitle_class: str = "card-subtitle",
) -> None:
    """Render a shared card heading and divider."""
    subtitle_html = f'<p class="{subtitle_class}">{subtitle}</p>' if subtitle else ""
    right = f'<span class="card-subtitle">{right_text}</span>' if right_text else ""
    header_class = f"card-header {class_name}" if class_name else "card-header"
    st.markdown(f'<div class="{header_class}"><div><h3 class="card-title">{title}</h3>{subtitle_html}</div>{right}</div>', unsafe_allow_html=True)


def section_header(title: str, description: str | None = None) -> None:
    """Render a page section without unnecessarily boxing the content."""
    description_html = f'<p class="section-description">{description}</p>' if description else ""
    st.markdown(f'<h2 class="section-title">{title}</h2>{description_html}', unsafe_allow_html=True)


def kpi_card(
    label: str,
    value: str | None = None,
    accent: bool = False,
    icon: str = "",
    subtext: str = "",
    info: str = "",
    badge_text: str = "",
    badge_tone: str = "",
) -> None:
    """Render a KPI or a no-data skeleton matching the warm cream & gold reference design."""
    marker = '<span style="display:inline-block;width:4px;height:14px;margin-right:8px;border-radius:3px;background:var(--tesph-brand);vertical-align:-2px"></span>' if accent else ""
    if icon:
        if icon.strip().startswith("<svg") or icon.strip().startswith("<span"):
            icon_rendered = icon
        else:
            icon_rendered = icon_svg(icon, size=20, color="#D99500")
        icon_html = f'<div class="kpi-icon-badge">{icon_rendered}</div>'
    else:
        icon_html = ""
    info_html = f'<span class="kpi-info-icon" title="{html.escape(info)}">{icon_svg("info", size=13, color="#858B94")}</span>' if info else ""
    subtext_html = f'<div class="kpi-subtext">{html.escape(subtext)} {info_html}</div>' if (subtext or info) else ""
    badge_html = f'<span class="status-badge {badge_tone}">{html.escape(badge_text)}</span>' if badge_text else ""

    val_escaped = value if (value is not None and ("<span" in value or "<div" in value or "<p" in value)) else (html.escape(value) if value is not None else "")
    val_display = f'<div class="kpi-value">{val_escaped}</div>' if value is not None else '<div class="kpi-skeleton"></div>'

    card_html = (
        f'<div class="kpi-card">'
        f'  <div style="display:flex; justify-content:space-between; align-items:flex-start; margin-bottom:0.35rem;">'
        f'    <div class="kpi-label">{marker}{html.escape(label)}</div>'
        f'    {icon_html}{badge_html}'
        f'  </div>'
        f'  {val_display}'
        f'  {subtext_html}'
        f'</div>'
    )
    st.markdown(card_html, unsafe_allow_html=True)


def primary_button(label: str, *, key: str | None = None, disabled: bool = False) -> bool:
    return st.button(label, key=key, type="primary", disabled=disabled, width="stretch")


def secondary_button(label: str, *, key: str | None = None, disabled: bool = False) -> bool:
    return st.button(label, key=key, type="secondary", disabled=disabled, width="stretch")


def badge(label: str, tone: str = "neutral") -> str:
    class_name = {"high": "badge-high", "medium": "badge-medium", "low": "badge-low"}.get(tone, "badge-neutral")
    return f'<span class="status-badge {class_name}">{label}</span>'


def empty_state(title: str, message: str, icon: str = "database") -> None:
    if icon and not icon.strip().startswith("<"):
        icon_display = icon_svg(icon, size=28, color="#858B94")
    else:
        icon_display = icon or icon_svg("database", size=28, color="#858B94")
    st.markdown(f'<section class="empty-panel"><div class="empty-icon">{icon_display}</div><h2 class="empty-title">{title}</h2><p class="empty-copy">{message}</p></section>', unsafe_allow_html=True)


def data_required_state(module_name: str) -> None:
    """Render a shared no-data gate while preserving access to each approved page."""
    if get_data_status() is DataStatus.DATA_READY:
        empty_state(f"{module_name} integration pending", "A processed dataset is available. This module will display approved results once its analytics integration is connected.", icon="database")
    else:
        empty_state("No dataset available", "Upload and process Shopee transaction data to begin analysis.", icon="database")


def render_upload_summary(filename: str) -> None:
    st.markdown(
        f"""
        <div class="upload-summary">
            <div class="upload-summary-name">{filename}</div>
            <div class="upload-summary-meta">
                XLSX selected · Pending ETL validation · No rows have been read
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

def schema_placeholder(prepared_transactions: Any | None = None, star_schema: dict[str, Any] | None = None):
    def schema_rows(table_name: str, table: Any) -> list[dict[str, str]]:
        rows = []

        for column in getattr(table, "columns", []):
            rows.append(
                {
                    "Column": str(column),
                    "Type": str(table[column].dtype),
                }
            )

        return rows

    if prepared_transactions is None or getattr(prepared_transactions, "empty", True):
        st.markdown(
            """
            <span class="schema-card-marker" aria-hidden="true"></span>
            <div class="schema-placeholder" style="margin: 1rem;">
                <div class="schema-copy">
                    The ETL module will validate source columns and report an explicit mapping after processing.
                    No source fields are assumed here.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    prepared_rows = schema_rows("prepared_transactions", prepared_transactions)
    st.markdown(
        f"""
        <span class="schema-card-marker" aria-hidden="true"></span>
        <div class="schema-placeholder" style="margin: 1rem;">
            <div class="schema-copy">
                Prepared transactions: {len(prepared_rows):,} validated columns.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.dataframe(
        prepared_rows,
        width="stretch",
        hide_index=True,
        height=298,
    )

def etl_stepper(message: str | None = None) -> None:
    """Render ETL stages as reported by the real orchestrator."""
    status, active_step = get_data_status(), get_etl_active_step()
    if status is DataStatus.PROCESSING and active_step is None:
        active_step = 0
    step_html: list[str] = []
    for index, (name, description) in enumerate(ETL_STEPS):
        done = status is DataStatus.DATA_READY or (active_step is not None and index < active_step)
        active = status is DataStatus.PROCESSING and index == active_step
        modifier = " etl-step-done" if done else " etl-step-active" if active else ""
        marker = icon_svg("check", size=12, color="#FFFFFF") if done else str(index + 1)
        step_html.append(f'<div class="etl-step{modifier}"><div class="etl-number">{marker}</div><div class="etl-name">{name}</div><p class="etl-copy">{description}</p></div>')
    st.markdown(f'<div class="etl-grid">{"".join(step_html)}</div>', unsafe_allow_html=True)
    if status is DataStatus.PROCESSING:
        st.markdown(
            f'<div class="processing-panel"><p class="state-title">Processing data</p>'
            f'<p class="state-copy">{message or "The ETL pipeline is working on the current stage."}</p></div>',
            unsafe_allow_html=True,
        )
    if status is DataStatus.DATA_READY:
        st.markdown(f'<div class="etl-ready"><div><div class="etl-ready-title">Data ready</div><div class="etl-ready-copy">A validated canonical dataset is available for connected modules.</div></div>{data_status_indicator(status)}</div>', unsafe_allow_html=True)


def data_table_container(data: Any, column_order: Sequence[str] | None = None) -> None:
    with st.container(border=True):
        st.dataframe(data, column_order=column_order, width="stretch", hide_index=True)


def info_message(message: str) -> None:
    st.markdown(f'<div class="info-message">{message}</div>', unsafe_allow_html=True)


def success_state(message: str, metrics: Sequence[str] = ()) -> None:
    """Show a concise successful-processing confirmation."""
    metric_html = "".join(f'<span class="success-metric">{metric}</span><br>' for metric in metrics)
    st.markdown(
        f'<div class="success-panel"><p class="state-title">Data processed successfully</p>'
        f'<p class="state-copy">{message}</p>{metric_html}</div>',
        unsafe_allow_html=True,
    )


def validation_error_state(issues: Sequence[str]) -> None:
    """Present ETL-provided validation failures in user-facing language."""
    count = len(issues)
    issue_html = "".join(f'<li>{html.escape(str(issue))}</li>' for issue in issues)
    st.markdown(
        f'<div class="validation-panel"><p class="state-title">Data validation needs attention</p>'
        f'<p class="state-copy">We found {count} issue{"s" if count != 1 else ""} in the uploaded file. Fix the items below and upload it again.</p>'
        f'<ul class="validation-list">{issue_html}</ul></div>',
        unsafe_allow_html=True,
    )


def persistence_error_state(detail: str | None = None) -> None:
    """Explain that validated data could not be saved without blaming the file."""
    st.markdown(
        '<div class="validation-panel"><p class="state-title">Data validated, but not saved</p>'
        '<p class="state-copy">The uploaded data passed validation, but the system could not save the processed data because the database is temporarily unavailable. The active dataset was not changed. Please retry shortly.</p></div>',
        unsafe_allow_html=True,
    )
    if detail:
        with st.expander("Technical error details", expanded=False):
            st.caption(html.escape(detail))
