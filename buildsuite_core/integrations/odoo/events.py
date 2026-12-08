# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Document hooks (registered under doc_events["*"]). They only write an outbox row and
schedule a job after commit; no network call happens inside the user's request."""

import frappe
from frappe.utils import cint, cstr

from buildsuite_core.integrations.odoo import engine


def _wanted(doc):
	if frappe.flags.in_install or frappe.flags.in_migrate or frappe.flags.in_patch:
		return False
	if not engine.is_enabled():
		return False
	settings = engine.get_settings()
	if not cint(settings.get(engine.TOGGLE_FIELD[doc.doctype])):
		return False
	if settings.company and doc.get("company") and doc.company != settings.company:
		return False
	return True


# Fields whose change matters to Odoo. BuildSuite re-saves Projects and Tasks for progress
# roll-ups; without this filter each of those saves would cost an Odoo write.
MASTER_FIELDS = {
	"Customer": ("customer_name", "customer_type", "tax_id", "email_id", "mobile_no", "disabled"),
	"Supplier": ("supplier_name", "supplier_type", "tax_id", "email_id", "mobile_no", "disabled"),
	"Item": ("item_name", "is_stock_item", "is_sales_item", "is_purchase_item", "standard_rate", "disabled"),
	"Project": ("project_name", "customer", "expected_start_date", "expected_end_date"),
	"Task": ("subject", "project", "exp_end_date", "description"),
}


def on_update(doc, method=None):
	if doc.doctype not in engine.MASTER_DOCTYPES or not _wanted(doc):
		return
	if doc.doctype == "Task" and not doc.get("project"):
		return
	never_queued = not frappe.db.exists(
		engine.RECORD, engine.record_name(doc.doctype, doc.name, engine.DOCTYPE_MODEL[doc.doctype])
	)
	if never_queued or _relevant_change(doc):
		engine.queue(doc.doctype, doc.name)


def _relevant_change(doc):
	before = doc.get_doc_before_save()
	if not before:
		return True

	# None / "" / 0 are the same "empty", and a date posted as a string equals the stored date.
	def norm(value):
		return "" if value in (None, "", 0) else cstr(value)

	return any(norm(before.get(field)) != norm(doc.get(field)) for field in MASTER_FIELDS[doc.doctype])


def on_submit(doc, method=None):
	if doc.doctype in engine.TRANSACTION_DOCTYPES and _wanted(doc):
		engine.queue(doc.doctype, doc.name)


def on_cancel(doc, method=None):
	# Cancel follows whatever was already sent, even if that doctype's toggle was later turned off.
	if doc.doctype in engine.TRANSACTION_DOCTYPES and engine.is_enabled():
		if frappe.db.exists(
			engine.RECORD, engine.record_name(doc.doctype, doc.name, engine.DOCTYPE_MODEL[doc.doctype])
		):
			engine.queue(doc.doctype, doc.name, action="Cancel")
