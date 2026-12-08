# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Stage 1 of the demo: ERPNext company setup and the BuildSuite bootstrap a fresh site lacks.

Frappe marks every patch as done on install-app without running it, so a fresh site has
no BuildSuite roles, personas or rate categories. This module runs those steps directly.
"""

import frappe
from frappe.utils import cint

from buildsuite_core.demo import data


def setup_erpnext():
	"""Run the setup wizard non-interactively (Qatar / QAR). No-op once setup is complete."""
	if frappe.is_setup_complete() and frappe.db.exists("Company", data.COMPANY):
		return False
	from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

	setup_complete(
		{
			"language": "English",
			"country": "Qatar",
			"timezone": "Asia/Qatar",
			"currency": "QAR",
			"company_name": data.COMPANY,
			"company_abbr": data.ABBR,
			"chart_of_accounts": "Standard",
			"fy_start_date": data.FY_START,
			"fy_end_date": data.FY_END,
			"bank_account": "Commercial Bank Current",
			"domain": "Manufacturing",
			"enable_telemetry": 0,
		}
	)
	# The wizard enqueues the timezone change; apply it now so dates line up immediately.
	frappe.db.set_single_value("System Settings", "time_zone", "Asia/Qatar")
	frappe.db.set_default("time_zone", "Asia/Qatar")
	frappe.db.commit()  # nosemgrep - CLI setup step
	return True


def bootstrap_buildsuite():
	from buildsuite_core import install
	from buildsuite_core.patches import seed_estimation_catalog as catalog
	from buildsuite_core.permissions.setup import setup_record_permissions

	setup_record_permissions()
	# Categories and UOMs only: the catalog's own rates are INR-scale; demo/data.py has QAR ones.
	catalog._seed_uoms()
	catalog._seed_rate_master_categories()
	catalog._seed_assembly_categories()
	install.seed_master_data()
	_qatar_invoice_terms()
	_company_defaults()
	_navigation()
	frappe.db.commit()  # nosemgrep - CLI setup step


def _qatar_invoice_terms():
	for title, terms in data.INVOICE_TERMS:
		if frappe.db.exists("Terms and Conditions", title):
			frappe.db.set_value("Terms and Conditions", title, "terms", terms)
		else:
			frappe.get_doc(
				{"doctype": "Terms and Conditions", "title": title, "selling": 1, "buying": 1, "terms": terms}
			).insert(ignore_permissions=True)
	# The stock seed's GST/TDS wording does not apply in Qatar.
	from buildsuite_core.install import INVOICE_TERMS

	for title, _terms in INVOICE_TERMS:
		if frappe.db.exists("Terms and Conditions", title):
			frappe.db.set_value("Terms and Conditions", title, "disabled", 1)


def _company_defaults():
	company = frappe.get_doc("Company", data.COMPANY)
	retention = frappe.db.get_value("Account", {"company": data.COMPANY, "account_name": "Retention Payable"})
	receivable_parent = frappe.db.get_value(
		"Account", {"company": data.COMPANY, "account_type": "Receivable", "is_group": 0}
	)
	retention_receivable = _ensure_account(
		"Retention Receivable", parent_like="Accounts Receivable", root_type="Asset"
	)
	changed = False
	for field, value in (
		("default_retention_payable_account", retention),
		("default_retention_receivable_account", retention_receivable or receivable_parent),
	):
		if value and company.meta.has_field(field) and not company.get(field):
			company.set(field, value)
			changed = True
	if changed:
		company.save(ignore_permissions=True)
	frappe.db.set_single_value("Global Defaults", "default_company", data.COMPANY)
	frappe.db.set_default("company", data.COMPANY)
	frappe.db.set_single_value("Stock Settings", "allow_negative_stock", 0)


def _ensure_account(account_name, parent_like, root_type):
	existing = frappe.db.get_value("Account", {"company": data.COMPANY, "account_name": account_name})
	if existing:
		return existing
	parent = frappe.db.get_value(
		"Account", {"company": data.COMPANY, "account_name": parent_like, "is_group": 1}
	) or frappe.db.get_value(
		"Account",
		{"company": data.COMPANY, "root_type": root_type, "is_group": 1, "parent_account": ["is", "set"]},
	)
	if not parent:
		return None
	return (
		frappe.get_doc(
			{
				"doctype": "Account",
				"company": data.COMPANY,
				"account_name": account_name,
				"parent_account": parent,
				"root_type": root_type,
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def _navigation():
	"""Hide the ERPNext desk and make MaxPro Suite the default app."""
	settings = frappe.get_single("BuildSuite Core Settings")
	if not cint(settings.get("hide_desk")):
		settings.hide_desk = 1
		settings.save(ignore_permissions=True)
	if frappe.get_meta("System Settings").has_field("default_app"):
		frappe.db.set_single_value("System Settings", "default_app", "buildsuite_core")
	from buildsuite_core.utils.routing import clear_home_page_cache

	clear_home_page_cache()
