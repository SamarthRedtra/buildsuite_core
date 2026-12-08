# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Whitelisted actions behind the Odoo Integration Settings and Odoo Sync Record forms."""

import frappe
from frappe import _
from frappe.utils import cint, getdate, now_datetime

from buildsuite_core.integrations.odoo import engine
from buildsuite_core.integrations.odoo.client import OdooError

DATE_FIELD = {
	"Sales Order": "transaction_date",
	"Purchase Order": "transaction_date",
	"Sales Invoice": "posting_date",
	"Purchase Invoice": "posting_date",
	"Payment Entry": "posting_date",
}


@frappe.whitelist(methods=["POST"])
def test_connection():
	"""Log in, list the IDs the settings need, and fill any empty defaults."""
	frappe.only_for("System Manager")
	settings = frappe.get_single(engine.SETTINGS)
	try:
		client = engine.build_client(settings)
		version = client.version().get("server_version")
		uid = client.authenticate()
		journals = client.search_read("account.journal", [], ["id", "name", "code", "type"])
		plans = client.search_read("account.analytic.plan", [], ["id", "name"])
		taxes = client.search_read("account.tax", [], ["id", "name", "type_tax_use", "amount_type", "amount"])
		company = client.search_read("res.company", [], ["name", "currency_id"], limit=1)
	except OdooError as e:
		status = _("Failed: {0}").format(e)
		settings.db_set({"connection_status": status, "last_checked_on": now_datetime()})
		return {"ok": False, "status": status}

	warnings = []
	for model, right in (("res.users", "write"), ("ir.config_parameter", "create")):
		try:
			if client.execute(model, "check_access_rights", right, raise_exception=False):
				warnings.append(
					_("The integration user can {0} {1}; ask for a restricted user.").format(right, model)
				)
		except OdooError:
			pass

	def first(kind):
		return next((j["id"] for j in journals if j["type"] == kind), 0)

	defaults = {
		"sale_journal_id": first("sale"),
		"purchase_journal_id": first("purchase"),
		"bank_journal_id": first("bank"),
		"analytic_plan_id": next(
			(p["id"] for p in plans if p["name"] == "Project"), plans[0]["id"] if plans else 0
		),
	}
	filled = {field: value for field, value in defaults.items() if value and not cint(settings.get(field))}
	status = _("Connected to Odoo {0} as user {1}").format(version, uid)
	if company:
		status += f" — {company[0]['name']} ({company[0]['currency_id'][1]})"
	settings.db_set({**filled, "connection_status": status, "last_checked_on": now_datetime()})
	return {
		"ok": True,
		"status": status,
		"filled": filled,
		"warnings": warnings,
		"journals": journals,
		"plans": plans,
		"taxes": taxes,
	}


@frappe.whitelist(methods=["POST"])
def retry(record_name):
	"""Run one sync record now, resetting its attempt counter."""
	frappe.only_for(("System Manager", "Accounts Manager"))
	rec = frappe.get_doc(engine.RECORD, record_name)
	if rec.sub_key:
		frappe.throw(_("Retry the main record for {0} {1}").format(rec.reference_doctype, rec.reference_name))
	if not engine.is_enabled():
		frappe.throw(_("Odoo sync is disabled in Odoo Integration Settings"))
	if rec.status == "Cancelled":
		frappe.throw(_("This record is already cancelled in Odoo"))
	rec.db_set({"status": "Queued", "attempts": 0, "next_retry_at": None})
	status = engine.process_record(record_name, ctx=engine.SyncContext())
	return frappe.db.get_value(engine.RECORD, record_name, ["status", "error", "odoo_id"], as_dict=True) | {
		"result": status
	}


@frappe.whitelist(methods=["POST"])
def queue_existing(from_date=None):
	"""Queue documents that exist from before the integration was switched on."""
	frappe.only_for("System Manager")
	if not engine.is_enabled():
		frappe.throw(_("Enable Odoo sync first"))
	settings = engine.get_settings()
	from_date = getdate(from_date) if from_date else None
	counts = {}
	for doctype, toggle in engine.TOGGLE_FIELD.items():
		if not cint(settings.get(toggle)):
			continue
		filters = {}
		meta = frappe.get_meta(doctype)
		if doctype in engine.TRANSACTION_DOCTYPES:
			filters["docstatus"] = 1
			if from_date:
				filters[DATE_FIELD[doctype]] = [">=", from_date]
		if meta.has_field("disabled"):
			filters["disabled"] = 0
		if doctype == "Task":
			filters["project"] = ["is", "set"]
		if settings.company and meta.has_field("company"):
			filters["company"] = settings.company
		names = frappe.get_all(doctype, filters=filters, pluck="name", order_by="creation asc")
		queued = 0
		for name in names:
			rec = engine.upsert_record(doctype, name)
			if rec.status in ("Synced", "Cancelled", "Skipped"):
				continue
			rec.db_set({"status": "Queued", "pending_action": "Sync", "attempts": 0, "next_retry_at": None})
			queued += 1
		counts[doctype] = queued
	frappe.enqueue(
		"buildsuite_core.integrations.odoo.engine.process_queue",
		queue="long",
		timeout=3600,
		enqueue_after_commit=True,
		immediate=True,
		limit=100000,
	)
	return counts
