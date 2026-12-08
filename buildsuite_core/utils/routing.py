# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Keep BuildSuite users inside the SPA (/core) instead of the ERPNext desk.

Controlled by BuildSuite Core Settings → "Hide ERPNext Desk". Administrator always keeps
desk access, so there is a way back in to change settings. Guests are left to Frappe's
login flow; after login the home-page hook lands them on /core.
"""

import re

import frappe
from frappe.utils import cint

DESK_PATH = re.compile(r"^/(app|desk|apps)(/|$)")
DESK_USERS = ("Administrator",)


def desk_hidden() -> bool:
	try:
		return bool(cint(frappe.db.get_single_value("BuildSuite Core Settings", "hide_desk", cache=True)))
	except Exception:
		return False  # settings table missing mid-install: behave like stock Frappe


def has_desk_access(user=None) -> bool:
	user = user or frappe.session.user
	return user in DESK_USERS or not desk_hidden()


def home_page(user=None):
	"""`get_website_user_home_page` hook: signed-in BuildSuite users start on /core."""
	from buildsuite_core.api.permission import _has_app_permission
	from buildsuite_core.hooks import APP_ROUTE

	user = user or frappe.session.user
	if user == "Guest" or user in DESK_USERS:
		return None
	if not desk_hidden() or not _has_app_permission(log_denial=False):
		return None
	return APP_ROUTE


def redirect_desk():
	"""`before_request` hook: bounce desk URLs to /core while the desk is hidden.

	A werkzeug HTTPException is used because Frappe's application() returns its response
	directly; raising frappe.Redirect here would render an error page instead."""
	request = getattr(frappe.local, "request", None)
	if not request or request.method not in ("GET", "HEAD") or not DESK_PATH.match(request.path):
		return
	user = frappe.session.user if getattr(frappe.local, "session", None) else "Guest"
	if user == "Guest" or has_desk_access(user):
		return

	from werkzeug.exceptions import HTTPException
	from werkzeug.utils import redirect

	from buildsuite_core.hooks import APP_ROUTE

	raise HTTPException(response=redirect(f"/{APP_ROUTE}", 302))


def clear_home_page_cache():
	frappe.cache.delete_key("home_page")
