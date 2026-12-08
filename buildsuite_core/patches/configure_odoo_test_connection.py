# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Point Odoo Integration Settings at the MAX PRO `demo_test` database from the API handover,
including the API key, so a fresh install connects with no manual steps.

Only empty fields are filled, so a site that is already configured is left alone. Sync stays
disabled: turning it on pushes ERPNext records to Odoo, which is a decision for a person.

SECURITY NOTE: DEFAULT_API_KEY below is a real credential committed to the repo, by request,
for the MAX PRO demo. It authenticates as the `construction_api` user on the shared `demo_test`
database. Anyone with repo access can read and use it. Rotate it on the Odoo side when the demo
is done. Resolution order in engine.build_client(): a key typed into the settings form wins,
then site_config.json (`odoo_api_key`), then this bundled DEFAULT_API_KEY.
"""

import frappe

HANDOVER = {
	"odoo_url": "https://demo.maxpro.qa",
	"database": "demo_test",
	"login": "construction_api@maxpro.qa",
}
SITE_CONFIG_KEYS = {"odoo_url": "odoo_url", "database": "odoo_database", "login": "odoo_login"}

# MAX PRO demo_test API key (see SECURITY NOTE above). Overridden by site_config `odoo_api_key`.
DEFAULT_API_KEY = "78eec4d21c304697c5d7f865a8efcd4fec542a20"


def execute():
	apply_demo_odoo_settings()


def apply_demo_odoo_settings(run_check=True):
	"""Fill empty Odoo settings (URL, db, login, company, api_key) and verify. Idempotent.

	Safe to call from after_install and from migrate. Never raises: a connection problem must
	not break an install or a migrate.
	"""
	if not frappe.db.exists("DocType", "Odoo Integration Settings"):
		return
	settings = frappe.get_single("Odoo Integration Settings")
	changed = False
	for field, default in HANDOVER.items():
		value = frappe.conf.get(SITE_CONFIG_KEYS[field]) or default
		# odoo_url carries a DocType default, so treat that default as "not configured yet" too.
		if not settings.get(field) or (field == "odoo_url" and settings.odoo_url == default):
			changed |= settings.get(field) != value
			settings.set(field, value)

	company = frappe.defaults.get_global_default("company")
	if not settings.company and company:
		settings.company = company
		changed = True

	if changed:
		settings.flags.ignore_permissions = True
		settings.save()

	# The key itself is not written here: build_client() falls back to DEFAULT_API_KEY, so the
	# form stays clean (a hand-entered key always wins) and a fresh install still connects.
	if run_check:
		_check_connection()


def _check_connection():
	"""Log in once so the journal and analytic-plan IDs are filled; never fail the migrate."""
	from buildsuite_core.integrations.odoo.api import test_connection

	try:
		result = test_connection()
		print(f"Odoo: {result.get('status')}")
	except Exception:
		frappe.log_error(title="Odoo connection check during migrate failed")
