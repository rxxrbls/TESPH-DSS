"""TESPH DSS Streamlit application entry point."""

import os

import streamlit as st

from utils.account_store import verify_account_email
from utils.components import (
    hide_sidebar_for_logged_out_user,
    inject_global_styles,
    render_login_screen,
    render_sidebar,
)
from utils.auth import is_authenticated, sync_browser_session
from utils.state import initialize_app_state, restore_runtime_authority, initialize_authenticated_results, get_inventory_snapshot_metadata


NAVIGATION_LAYOUT_CSS = r"""
/* App-level navigation overrides, loaded after the shared global styles. */
:root {
  --tesph-topbar-height:3.55rem;
  --tesph-sidebar-expanded-width:16rem;
  --tesph-topbar-control-height:2.4rem;
  --tesph-topbar-notification-width:2.8rem;
  --tesph-topbar-profile-width:11.2rem;
  --tesph-topbar-control-gap:.65rem;
  --tesph-topbar-control-inset:1.1rem;
}
.tesph-topbar{background:#fff!important;border-bottom:1px solid #ece7df!important;box-shadow:0 1px 5px #38250d0a!important}
.tesph-topbar .topbar-page{display:flex!important;flex-direction:row!important;align-items:center!important;justify-content:flex-start!important;gap:12px!important;padding:0 1.1rem!important}
.tesph-topbar .topbar-breadcrumb{display:flex!important;align-items:center!important;gap:12px!important;margin:0!important;color:#27334a!important;font-size:12px!important;font-weight:500!important;letter-spacing:0!important;line-height:1.25!important;text-transform:none!important;white-space:nowrap}
.tesph-topbar .topbar-breadcrumb::after{content:'›';font-size:21px;color:#c18a28;line-height:1}
.tesph-topbar .topbar-title{color:#111b30!important;font-size:13px!important;font-weight:800!important;line-height:1.25!important;white-space:nowrap}
.tesph-topbar .topbar-right{align-items:center!important;gap:10px!important}
.tesph-topbar .topbar-divider{height:22px!important;background:#e9e4de!important}
.tesph-topbar .data-status.status-ready{position:static!important;left:auto!important;display:inline-flex!important;align-items:center!important;gap:7px!important;min-height:34px!important;height:34px!important;padding:0 13px!important;border:1px solid #d3ebdc!important;border-radius:999px!important;background:#e7f7ec!important;color:#086239!important;font-size:12px!important;font-weight:750!important}
.tesph-topbar .status-ready .data-dot{width:19px!important;height:19px!important;background:#08a05c!important}
div.st-key-topbar_notifications,div.st-key-topbar_profile{top:calc((var(--tesph-topbar-height) - var(--tesph-topbar-control-height))/2)!important}
div.st-key-topbar_notifications button{background:transparent!important;color:#17243d!important}
div.st-key-topbar_notifications button svg{fill:none!important;stroke:currentColor!important}
div.st-key-topbar_profile button{background:#fff!important;border:1px solid #eee6db!important;border-radius:999px!important;box-shadow:none!important}
div.st-key-topbar_profile button::before{background:#fff2de!important;color:#67420d!important}

/* Navbar reference: compact 54px white header with a single horizontal breadcrumb */
:root{
 --tesph-topbar-height:3.4rem;
 --tesph-topbar-control-height:2.25rem;
 --tesph-topbar-notification-width:2.5rem;
 --tesph-topbar-profile-width:10.2rem;
 --tesph-topbar-control-gap:.7rem;
 --tesph-topbar-control-inset:1.05rem;
}
.tesph-topbar{
 height:var(--tesph-topbar-height)!important;
 min-height:var(--tesph-topbar-height)!important;
 background:#fff!important;
 border-bottom:1px solid #e9e6e2!important;
 box-shadow:0 1px 3px rgba(22,28,42,.045)!important;
}
.tesph-topbar .topbar-brand{
 border-right:0!important;
 background:#fff!important;
}
.tesph-topbar .topbar-page{
 flex-direction:row!important;
 align-items:center!important;
 gap:12px!important;
 padding:0 1rem!important;
}
.tesph-topbar .topbar-breadcrumb{
 display:flex!important;
 flex-direction:row!important;
 align-items:center!important;
 justify-content:flex-start!important;
 margin:0!important;
 gap:0!important;
 font-size:12px!important;
 font-weight:550!important;
 line-height:1.2!important;
 color:#253249!important;
 letter-spacing:0!important;
 text-transform:none!important;
}
.tesph-topbar .topbar-breadcrumb::after{
 content:"›"!important;
 margin-left:12px!important;
 color:#7b8592!important;
 font-size:20px!important;
 font-weight:400!important;
 line-height:1!important;
}
.tesph-topbar .topbar-title{
 color:#152139!important;
 font-size:13px!important;
 font-weight:750!important;
 line-height:1.2!important;
}
.tesph-topbar .topbar-right{
 height:100%!important;
 gap:11px!important;
 padding:0 1.05rem 0 .5rem!important;
}
.tesph-topbar .topbar-divider{
 background:#e8e4df!important;
 height:22px!important;
}
.tesph-topbar .topbar-right .data-status.status-ready{
 display:inline-flex!important;
 align-items:center!important;
 justify-content:center!important;
 position:static!important;
 left:auto!important;
 gap:7px!important;
 height:32px!important;
 min-height:32px!important;
 padding:0 12px!important;
 border:1px solid #d5eddb!important;
 border-radius:999px!important;
 background:#e5f7ea!important;
 color:#0d663b!important;
 box-shadow:none!important;
 font-size:12px!important;
 font-weight:750!important;
}
.tesph-topbar .topbar-right .status-ready .data-dot{
 width:18px!important;
 height:18px!important;
 background:#079f58!important;
}
div.st-key-topbar_notifications,
div.st-key-topbar_profile{
 top:calc((var(--tesph-topbar-height) - var(--tesph-topbar-control-height))/2)!important;
}
div.st-key-topbar_notifications button{
 background:transparent!important;
 border:0!important;
 color:#18243a!important;
}
div.st-key-topbar_notifications button svg{
 width:21px!important;
 height:21px!important;
 fill:none!important;
 stroke:currentColor!important;
}
div.st-key-topbar_profile button{
 border:1px solid transparent!important;
 border-radius:999px!important;
 background:#fff!important;
 box-shadow:none!important;
 padding:3px 8px 3px 5px!important;
 gap:9px!important;
}
div.st-key-topbar_profile button::before{
 width:31px!important;
 height:31px!important;
 flex:0 0 31px!important;
 background:#fff2da!important;
 color:#614012!important;
 font-size:12px!important;
}
div.st-key-topbar_profile button p:first-child{
 color:#152139!important;
 font-size:11px!important;
 line-height:1.1!important;
 font-weight:800!important;
}
div.st-key-topbar_profile button p:last-child{
 color:#364257!important;
 font-size:9px!important;
 line-height:1.1!important;
 font-weight:500!important;
}
div.st-key-topbar_profile button::after{
 border-color:#18233a!important;
 width:6px!important;
 height:6px!important;
}
@media(max-width:850px){
 .tesph-topbar .topbar-page{padding:0 .7rem!important;gap:8px!important}
 .tesph-topbar .topbar-breadcrumb{font-size:11px!important}
 .tesph-topbar .topbar-title{font-size:11px!important}
}
@media(max-width:620px){
 .stApp:has([data-testid="stSidebar"] .tesph-sidebar-collapsed) [data-testid="stMainBlockContainer"]{
   padding-left:calc(var(--tesph-sidebar-collapsed-width) + .65rem)!important;
 }
 .tesph-topbar .topbar-page{padding-left:calc(var(--tesph-sidebar-collapsed-width) + .65rem)!important}
 .tesph-topbar .topbar-breadcrumb{display:none!important}
}


/* SIDEBAR — reference design, single consolidated style block */
:root{
  --tesph-sidebar-expanded-width:15.65rem;
  --tesph-sidebar-toggle-size:30px;
  --tesph-sidebar-toggle-expanded-left:calc(var(--tesph-sidebar-expanded-width) - 37px);
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded){
  background:#fff!important;
  border-right:1px solid #eee9e1!important;
  overflow:hidden!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stSidebarContent"]{
  background:#fff!important;
  overflow:hidden!important;
  display:flex!important;
  flex-direction:column!important;
  padding-inline:0!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stSidebarUserContent"]{
  background:#fff!important;
  overflow-y:auto!important;
  overflow-x:hidden!important;
  scrollbar-width:none!important;
  box-sizing:border-box!important;
  width:100%!important;
  padding:0 10px 112px!important;
  margin:0!important;
  height:calc(100vh - var(--tesph-topbar-height))!important;
  max-height:calc(100vh - var(--tesph-topbar-height))!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stSidebarUserContent"]::-webkit-scrollbar{
  display:none!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"]{
  gap:0!important;
  padding-top:0!important;
  margin-top:0!important;
  min-height:0!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stSidebarUserContent"] [data-testid="stElementContainer"]{
  margin-top:0!important;
  margin-bottom:0!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) .nav-section{
  margin:15px 5px 6px!important;
  padding:0!important;
  color:#101b32!important;
  font-size:11px!important;
  font-weight:850!important;
  letter-spacing:.015em!important;
  line-height:1.2!important;
  text-transform:uppercase!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) .nav-section-first{
  margin-top:11px!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stPageLink-NavLink"]{
  display:flex!important;
  flex-direction:row!important;
  align-items:center!important;
  justify-content:flex-start!important;
  box-sizing:border-box!important;
  width:calc(100% - 2px)!important;
  max-width:calc(100% - 2px)!important;
  min-height:34px!important;
  margin:1px 1px!important;
  padding:7px 8px!important;
  gap:8px!important;
  border:1px solid transparent!important;
  border-radius:9px!important;
  background:transparent!important;
  box-shadow:none!important;
  color:#192741!important;
  font-size:11.5px!important;
  font-weight:500!important;
  line-height:1.25!important;
  text-decoration:none!important;
  transform:none!important;
  white-space:normal!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stPageLink-NavLink"]
:is([data-testid="stMarkdownContainer"], [data-testid="stMarkdownContainer"] p){
  min-width:0!important;
  white-space:normal!important;
  overflow:visible!important;
  overflow-wrap:anywhere!important;
  text-overflow:clip!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stPageLink-NavLink"]
[data-testid="stIconMaterial"]{
  flex-shrink:0!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stPageLink-NavLink"] svg{
  width:17px!important;height:17px!important;
  min-width:17px!important;flex:0 0 17px!important;
  color:#263957!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stPageLink-NavLink"]:hover{
  background:#fff8ed!important;border-color:#f7ebd8!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stPageLink-NavLink"][aria-current="page"],
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stPageLink-NavLink"][aria-current="true"],
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stPageLink-NavLink"].active{
  background:#fff1d9!important;
  border-color:#fff1d9!important;
  border-left:2px solid #df930d!important;
  color:#4b300d!important;
  font-weight:750!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stPageLink-NavLink"][aria-current="page"] svg,
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stPageLink-NavLink"][aria-current="true"] svg{
  color:#b7790d!important;
}
/* The reference has no top logo and no legacy footer. */
[data-testid="stSidebar"] .sidebar-footer,
[data-testid="stSidebar"] .sidebar-tagline,
[data-testid="stSidebar"] .sidebar-slogan,
[data-testid="stSidebar"] .tesph-sidebar-footer,
[data-testid="stSidebar"] .nav-footer,
[data-testid="stSidebar"] .sidebar-bottom-message,
[data-testid="stSidebar"] .sidebar-motto,
[data-testid="stSidebar"] .sidebar-brand-footer,
[data-testid="stSidebar"] [class*="sidebar-footer"],
[data-testid="stSidebar"] [class*="sidebar-tagline"]{
  display:none!important;
}
/* Small, tidy collapse button, retained from the working version. */
div.st-key-tesph_sidebar_toggle_expanded,
div.st-key-tesph_sidebar_toggle_collapsed{
  position:fixed!important;
  z-index:110!important;
  top:11px!important;
  width:30px!important;
  min-width:30px!important;
  height:30px!important;
  margin:0!important;padding:0!important;
}
div.st-key-tesph_sidebar_toggle_expanded{
  left:var(--tesph-sidebar-toggle-expanded-left)!important;
}
div.st-key-tesph_sidebar_toggle_collapsed{
  left:calc(var(--tesph-sidebar-collapsed-width) - 38px)!important;
}
div.st-key-tesph_sidebar_toggle_expanded button,
div.st-key-tesph_sidebar_toggle_collapsed button{
  display:flex!important;align-items:center!important;justify-content:center!important;
  width:30px!important;min-width:30px!important;height:30px!important;min-height:30px!important;
  margin:0!important;padding:0!important;
  background:#fff6e7!important;
  border:1px solid #f1e2c9!important;
  border-radius:9px!important;
  color:#b7790b!important;
  box-shadow:none!important;
}
div.st-key-tesph_sidebar_toggle_expanded button svg,
div.st-key-tesph_sidebar_toggle_collapsed button svg{
  width:17px!important;height:17px!important;
  color:#b7790b!important;stroke:currentColor!important;
}
div.st-key-tesph_sidebar_toggle_expanded button p,
div.st-key-tesph_sidebar_toggle_collapsed button p{display:none!important}

/* Section headings need space on their Streamlit wrapper, not only on the child. */
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded)
[data-testid="stElementContainer"]:has(.nav-section){
  display:block!important;
  position:relative!important;
  height:auto!important;
  min-height:31px!important;
  margin:0!important;
  padding:12px 0 7px!important;
  overflow:visible!important;
  flex-shrink:0!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded)
[data-testid="stElementContainer"]:has(.nav-section-first){
  min-height:23px!important;
  padding-top:5px!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) .nav-section,
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) .nav-section-first{
  display:block!important;
  position:static!important;
  margin:0 5px!important;
  padding:0!important;
  line-height:14px!important;
  height:auto!important;
  min-height:14px!important;
  font-size:10.5px!important;
  font-weight:850!important;
  color:#142039!important;
  white-space:nowrap!important;
  transform:none!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded)
[data-testid="stPageLink-NavLink"]{
  position:relative!important;
  min-height:35px!important;
  height:auto!important;
  margin:2px 1px!important;
  transform:none!important;
  transition:background-color .15s ease,border-color .15s ease!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded)
[data-testid="stPageLink-NavLink"]:hover{
  transform:none!important;
  box-shadow:none!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded)
[data-testid="stPageLink-NavLink"]::before{pointer-events:none!important}

/* Footer art and copy: CSS newline escape is one backslash, not two. */
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded)::before{
 content:""!important;
 position:absolute!important;
 bottom:0!important;left:0!important;right:0!important;
 height:66px!important;
 pointer-events:none!important;
 z-index:1!important;
 background:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 250 66'%3E%3Cpath d='M0 34 Q62 65 125 42 T250 29 L250 66 L0 66 Z' fill='%23fff0d5'/%3E%3Cpath d='M0 54 Q60 72 125 54 T250 45 L250 66 L0 66 Z' fill='%23f6d79a' fill-opacity='.6'/%3E%3C/svg%3E") center bottom/100% 66px no-repeat!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded)::after{
 content:"Right stock.\A Right products.\A Better sales."!important;
 display:block!important;
 white-space:pre!important;
 position:absolute!important;
 bottom:22px!important;
 left:27px!important;
 width:140px!important;
 padding-top:29px!important;
 pointer-events:none!important;
 z-index:2!important;
 font-size:12px!important;
 line-height:1.28!important;
 font-weight:600!important;
 letter-spacing:0!important;
 color:#bb7b0b!important;
 text-align:left!important;
 background:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 40 30'%3E%3Cpath d='M3 26L15 13L23 19L36 4M27 4H36V13' stroke='%23d18b0b' stroke-width='3' fill='none' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") left top/38px 28px no-repeat!important;
}
@media(max-height:620px){
 [data-testid="stSidebar"]:has(.tesph-sidebar-expanded)::after,
 [data-testid="stSidebar"]:has(.tesph-sidebar-expanded)::before{display:none!important}
}

/* SIDEBAR WAVE BACKGROUND — warm ivory with subtle amber layered waves. */
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded),
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stSidebarContent"]{
  background-color:#fffaf2!important;
  background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%20280%20190%22%20preserveAspectRatio%3D%22none%22%3E%3Cpath%20d%3D%22M0%200H280V58C224%2025%20180%2030%20127%2064S36%20115%200%2091Z%22%20fill%3D%22%23fff0cb%22%20opacity%3D%22.65%22%2F%3E%3Cpath%20d%3D%22M0%200H280V30C230%209%20175%2020%20126%2048S40%2086%200%2068Z%22%20fill%3D%22%23ffe5a8%22%20opacity%3D%22.45%22%2F%3E%3Cpath%20d%3D%22M0%200H280V12C210%200%20156%2013%20106%2030S32%2051%200%2040Z%22%20fill%3D%22%23fff8e7%22%20opacity%3D%22.92%22%2F%3E%3C%2Fsvg%3E"),url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%20280%20190%22%20preserveAspectRatio%3D%22none%22%3E%3Cpath%20d%3D%22M0%2095C67%20146%20132%2049%20205%2065S267%2080%20280%2063V190H0Z%22%20fill%3D%22%23fff0cc%22%20opacity%3D%22.65%22%2F%3E%3Cpath%20d%3D%22M0%20137C62%20169%20119%20104%20190%20118S253%20139%20280%20112V190H0Z%22%20fill%3D%22%23ffdf9b%22%20opacity%3D%22.5%22%2F%3E%3Cpath%20d%3D%22M0%20169C86%20183%20134%20144%20203%20157S266%20175%20280%20160V190H0Z%22%20fill%3D%22%23f6c96f%22%20opacity%3D%22.28%22%2F%3E%3C%2Fsvg%3E")!important;
  background-position:center top,center bottom!important;
  background-repeat:no-repeat,no-repeat!important;
  background-size:100% 180px,100% 180px!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stSidebarUserContent"]{
  background:transparent!important;
}
/* Keep links and the existing footer readable above the decoration. */

/* TOP NAVBAR final alignment: override the legacy offset from components.py. */
.tesph-topbar .topbar-right .data-status.status-ready .data-dot{
  display:flex!important;
  position:relative!important;
  flex:0 0 19px!important;
  width:19px!important;
  height:19px!important;
  align-items:center!important;
  justify-content:center!important;
  border-radius:50%!important;
  background:#079f58!important;
  color:#fff!important;
  font-size:0!important;
  line-height:1!important;
}
.tesph-topbar .topbar-right .data-status.status-ready .data-dot::after{
  content:"✓"!important;
  display:block!important;
  position:static!important;
  width:auto!important;
  height:auto!important;
  margin:0!important;
  padding:0!important;
  color:#fff!important;
  font-family:Arial,sans-serif!important;
  font-size:13px!important;
  font-weight:800!important;
  line-height:1!important;
  transform:none!important;
}
.tesph-topbar .topbar-right .data-status.status-ready .data-dot::before{
  content:none!important;
  display:none!important;
}
/* Fixed controls share the exact center line of the 54px header. */
div.st-key-topbar_notifications{
  position:fixed!important;
  top:calc(var(--tesph-topbar-height) / 2)!important;
  transform:translateY(-50%)!important;
  height:36px!important;
  min-height:36px!important;
  margin:0!important;
  padding:0!important;
  display:flex!important;
  align-items:center!important;
  justify-content:center!important;
  z-index:110!important;
}
div.st-key-topbar_notifications > div,
div.st-key-topbar_notifications [data-testid="stButton"]{
  display:flex!important;
  width:100%!important;
  height:100%!important;
  align-items:center!important;
  justify-content:center!important;
  margin:0!important;
  padding:0!important;
}
div.st-key-topbar_notifications button{
  display:flex!important;
  align-items:center!important;
  justify-content:center!important;
  width:100%!important;
  height:36px!important;
  min-height:36px!important;
  padding:0!important;
  margin:0!important;
  line-height:1!important;
  background:transparent!important;
  border:0!important;
  box-shadow:none!important;
}
div.st-key-topbar_notifications button svg{
  display:block!important;
  position:relative!important;
  width:20px!important;
  height:20px!important;
  margin:0!important;
  transform:none!important;
  fill:none!important;
  stroke:#17243d!important;
}

/* SIDEBAR ROOT SPACING: remove wrapper padding without clipping first link. */
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stSidebarContent"],
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stSidebarUserContent"]{
 padding-top:0!important;margin-top:0!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stSidebarUserContent"]{
 display:block!important;overflow-y:auto!important;overflow-x:hidden!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stSidebarUserContent"] > div,
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stSidebarUserContent"] > div > div,
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"]{
 margin-top:0!important;padding-top:0!important;justify-content:flex-start!important;
 align-content:start!important;min-height:0!important;transform:none!important;top:auto!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) [data-testid="stElementContainer"]:has(.nav-section-first){
 min-height:24px!important;height:auto!important;margin:0!important;
 padding:5px 0 4px!important;transform:none!important;top:auto!important;
}
[data-testid="stSidebar"]:has(.tesph-sidebar-expanded) .nav-section-first{
 margin:0 5px!important;padding:0!important;line-height:15px!important;
}
"""


def _apply_navigation_layout() -> None:
    """Apply navigation-only layout overrides after legacy global CSS."""
    st.markdown("<style>" + NAVIGATION_LAYOUT_CSS + "</style>", unsafe_allow_html=True)

st.set_page_config(
    page_title="TESPH Decision Support System",
    page_icon="â˜€ï¸",
    layout="wide",
)

initialize_app_state()
# Register routes before the login gate so a restored session retains its deep link.
# Page execution and sidebar rendering remain behind authentication.

pages = {
    "Overview": [
        st.Page("pages/dashboard.py", title="Dashboard", icon=":material/dashboard:", default=True),
    ],
    "Data": [
        st.Page("pages/data_upload.py", title="Upload & Manage Data", icon=":material/upload_file:"),
    ],
    "Analyze": [
        st.Page("pages/sales_product_analytics.py", title="Sales Performance", icon=":material/analytics:"),
        st.Page("pages/demand_forecast.py", title="Sales Forecast", icon=":material/trending_up:"),
        st.Page("pages/stock_out_risk.py", title="Inventory Risk", icon=":material/warning:"),
    ],
    "Decide": [
        st.Page("pages/replenishment_recommendations.py", title="Restock Recommendations", icon=":material/refresh:"),
        st.Page("pages/product_prioritization.py", title="Product Priorities", icon=":material/format_list_numbered:"),
    ],
    "Support": [
        st.Page("pages/settings.py", title="Settings", icon=":material/settings:"),
        st.Page("pages/help_user_guide.py", title="Help & Guide", icon=":material/help:"),
    ],
}

navigation = st.navigation(pages, position="hidden")

sync_browser_session()
inject_global_styles()
_apply_navigation_layout()

verification_token = st.query_params.get("verify_email_token")
if verification_token:
    verification_result = verify_account_email(str(verification_token))
    st.query_params.pop("verify_email_token", None)
    st.session_state["account_email_verification_notice"] = verification_result

verification_notice = st.session_state.pop("account_email_verification_notice", None)
if verification_notice:
    verified, message = verification_notice
    if verified:
        st.success(message)
    else:
        st.error(message)


if not is_authenticated():
    hide_sidebar_for_logged_out_user()
    render_login_screen()
    st.stop()

if not st.session_state.get("_runtime_authority_loaded") or not st.session_state.get("_login_outputs_initialized"):
    with st.spinner("Signed in. Loading datasets and available analytical results..."):
        initialize_authenticated_results()
else:
    restore_runtime_authority()

render_sidebar()
if st.session_state.get("_baseline_stock_error"):
    st.warning(st.session_state["_baseline_stock_error"])
if (get_inventory_snapshot_metadata() or {}).get("stock_definition_status") == "pending_client_confirmation":
    st.warning("Stock inventory is ready for historical analysis (September 9, 2026 snapshot). Actual sellability remains subject to client confirmation; historical results are not current purchasing advice.")
if st.session_state.get("_runtime_restore_error"):
    st.error(st.session_state["_runtime_restore_error"])
    if st.button("Retry saved datasets", key="retry_runtime_restore"):
        st.session_state.pop("_runtime_authority_loaded", None)
        st.session_state.pop("_login_outputs_initialized", None)
        st.rerun()
local_review_mode = os.getenv("TESPH_LOCAL_REVIEW_MODE")
if local_review_mode == "synthetic":
    scenario_id = os.getenv("TESPH_LOCAL_SCENARIO_ID")
    if st.session_state.get("active_dataset_id") == f"synthetic-{scenario_id}":
        st.warning("SYNTHETIC DATA — TA-Directed Demonstration. Historical prefix plus simulated gap sales.")
    else:
        st.warning("ISOLATED QA DATA — the active dataset differs from the saved synthetic demonstration.")
elif local_review_mode == "real":
    st.info("REAL CLIENT DATA — Historical Client Records. Isolated local review.")
navigation.run()
