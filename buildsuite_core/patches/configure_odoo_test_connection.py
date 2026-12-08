# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""Point Odoo Integration Settings at the MAX PRO `demo_test` database from the API handover.

Only empty fields are filled, so a site that is already configured is left alone. Sync stays
disabled: turning it on pushes ERPNext records to Odoo, which is a decision for a person.

The API key is never stored here. It is read from site_config.json (`odoo_api_key`), set with
`bench --site <site> set-config odoo_api_key <key>`. Each value below can also be overridden
there (`odoo_url`, `odoo_database`, `odoo_login`).
"""

import frappe

HANDOVER = {
	"odoo_url": "https://demo.maxpro.qa",
	"database": "demo_test",
	"login": "construction_api@maxpro.qa",
}
SITE_CONFIG_KEYS = {"odoo_url": "odoo_url", "database": "odoo_database", "login": "odoo_login"}


def execute():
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

	if frappe.conf.get("odoo_api_key") or settings.get_password("api_key", raise_exception=False):
		_check_connection()


def _check_connection():
	"""Log in once so the journal and analytic-plan IDs are filled; never fail the migrate."""
	from buildsuite_core.integrations.odoo.api import test_connection

	try:
		result = test_connection()
		print(f"Odoo: {result.get('status')}")
	except Exception:
		frappe.log_error(title="Odoo connection check during migrate failed")
