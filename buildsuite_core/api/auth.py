"""Session-based authentication for external API consumers.

Frappe already resolves a session from a `sid` passed in the URL/query string
(see frappe/sessions.py: `frappe.form_dict.pop("sid", ...)` is tried before the
cookie). The standard `/api/method/login` only returns the sid in a Set-Cookie
header, which is awkward for server-to-server clients. These endpoints return
the sid in the JSON body so a caller can log in once and then append
`?sid=<sid>` to subsequent requests to stay authenticated without logging in
again.
"""

import frappe
from frappe import _


@frappe.whitelist(allow_guest=True, methods=["POST"])
def login(usr: str, pwd: str) -> dict:
	"""Authenticate with username/password and return the session id (sid).

	The returned `sid` can be passed as a query parameter on any later request,
	e.g. `GET /api/resource/Customer?sid=<sid>`, to be logged in automatically
	for the life of the session — no cookie handling required.
	"""
	if not usr or not pwd:
		frappe.throw(_("Both 'usr' and 'pwd' are required."), frappe.AuthenticationError)

	login_manager = frappe.local.login_manager
	login_manager.authenticate(user=usr, pwd=pwd)
	login_manager.post_login()

	user = frappe.session.user
	return {
		"success": True,
		"sid": frappe.session.sid,
		"user": user,
		"full_name": frappe.db.get_value("User", user, "full_name"),
		"usage": "Append ?sid=<sid> to any subsequent API URL to stay logged in.",
	}


@frappe.whitelist()
def whoami() -> dict:
	"""Return the user the current sid resolves to. A quick way to confirm a
	sid is still valid before making real calls."""
	user = frappe.session.user
	return {
		"sid": frappe.session.sid,
		"user": user,
		"full_name": frappe.db.get_value("User", user, "full_name"),
		"roles": frappe.get_roles(),
	}


@frappe.whitelist()
def logout() -> dict:
	"""Invalidate the current session. After this the sid no longer works."""
	frappe.local.login_manager.logout()
	frappe.db.commit()
	return {"success": True, "message": _("Logged out. The sid is now invalid.")}
