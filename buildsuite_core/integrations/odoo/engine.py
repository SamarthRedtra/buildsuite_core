# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Sync engine: pushes one ERPNext document (and whatever it depends on) to Odoo.

Durability model
- Every tracked document has one primary "Odoo Sync Record" (the outbox row and the ID
  mapping). Document hooks mark it Queued inside the user's transaction; a background job
  runs after commit, and `process_queue` (cron, every 5 minutes) picks up anything missed.
- An Odoo ID is committed the moment Odoo returns it, before any follow-up call (confirm,
  post). If a later step fails, the retry continues from that ID instead of creating again.
- Before any create, Odoo is searched by the ERPNext reference (ref / client_order_ref /
  partner_ref / default_code / analytic code / payment memo). This catches the case where
  Odoo created the record but the response was lost.
- `revision` is bumped by every hook. A job only marks a record Synced if no newer change
  arrived while it ran; otherwise the record stays Queued for the next pass.
"""

import hashlib
import traceback

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, flt, now_datetime

from buildsuite_core.integrations.odoo import mappers
from buildsuite_core.integrations.odoo.client import OdooClient, OdooError
from buildsuite_core.integrations.odoo.mappers import SkipSync, SyncValidationError

SETTINGS = "Odoo Integration Settings"
RECORD = "Odoo Sync Record"
SAVEPOINT = "odoo_sync"
PROCESS_METHOD = "buildsuite_core.integrations.odoo.engine.process_record"

DOCTYPE_MODEL = {
	"Customer": "res.partner",
	"Supplier": "res.partner",
	"Item": "product.product",
	"Project": "project.project",
	"Task": "project.task",
	"Sales Order": "sale.order",
	"Purchase Order": "purchase.order",
	"Sales Invoice": "account.move",
	"Purchase Invoice": "account.move",
	"Payment Entry": "account.payment",
}
MASTER_DOCTYPES = ("Customer", "Supplier", "Item", "Project", "Task")
TRANSACTION_DOCTYPES = ("Sales Order", "Purchase Order", "Sales Invoice", "Purchase Invoice", "Payment Entry")
TOGGLE_FIELD = {
	"Customer": "sync_customers",
	"Supplier": "sync_suppliers",
	"Item": "sync_items",
	"Project": "sync_projects",
	"Task": "sync_tasks",
	"Sales Order": "sync_sales_orders",
	"Purchase Order": "sync_purchase_orders",
	"Sales Invoice": "sync_sales_invoices",
	"Purchase Invoice": "sync_purchase_invoices",
	"Payment Entry": "sync_payments",
}
STATEFUL_MODELS = ("sale.order", "purchase.order", "account.move", "account.payment")
CANCELLED_STATES = ("cancel", "canceled", "cancelled")
INVOICE_DOCTYPES = ("Sales Invoice", "Purchase Invoice")


# --- settings / client ----------------------------------------------------------------


def get_settings():
	return frappe.get_cached_doc(SETTINGS)


def is_enabled():
	try:
		return bool(cint(get_settings().enabled))
	except Exception:
		# The DocType may not exist yet (mid-install / mid-migrate). Disabled is the safe answer.
		return False


def build_client(settings):
	# Key resolution: a key saved on the settings form wins, then site_config.json (`odoo_api_key`),
	# then the bundled MAX PRO demo key so a fresh install connects with no manual steps.
	api_key = settings.get_password("api_key", raise_exception=False) or frappe.conf.get("odoo_api_key")
	if not api_key:
		from buildsuite_core.patches.configure_odoo_test_connection import DEFAULT_API_KEY

		api_key = DEFAULT_API_KEY
	return OdooClient(settings.odoo_url, settings.database, settings.login, api_key)


# --- sync records -------------------------------------------------------------------


def record_name(doctype, name, model, sub_key=""):
	key = "\x1f".join((doctype, name, model, sub_key or ""))
	return hashlib.sha1(key.encode()).hexdigest()[:20]


def get_record(doctype, name, model=None, sub_key=""):
	model = model or DOCTYPE_MODEL[doctype]
	rec_name = record_name(doctype, name, model, sub_key)
	return frappe.get_doc(RECORD, rec_name) if frappe.db.exists(RECORD, rec_name) else None


def upsert_record(doctype, name, model=None, sub_key=""):
	model = model or DOCTYPE_MODEL[doctype]
	rec = get_record(doctype, name, model, sub_key)
	if rec:
		return rec
	rec = frappe.get_doc(
		{
			"doctype": RECORD,
			"reference_doctype": doctype,
			"reference_name": name,
			"odoo_model": model,
			"sub_key": sub_key or "",
			"status": "Queued",
			"pending_action": "Sync",
		}
	)
	# An outbox row must never block the user's save; the reference is checked when the job loads it.
	rec.insert(ignore_permissions=True, ignore_links=True)
	return rec


def mapped_id(doctype, name, model=None, sub_key=""):
	rec = get_record(doctype, name, model, sub_key)
	return cint(rec.odoo_id) if rec else 0


# --- context --------------------------------------------------------------------------


class SyncContext:
	"""Per-job state: settings, a lazily-authenticated client, lookups cached for the job."""

	def __init__(self, settings=None, client=None, loader=None):
		self.settings = settings or frappe.get_single(SETTINGS)
		self._client = client
		self.loader = loader or frappe.get_doc
		self.in_progress = set()
		self.warnings = []
		self._fields, self._currency, self._uom, self._analytic = {}, {}, {}, {}
		self._company_currency = None
		self.tax_map = {
			row.erpnext_account: {"tax_id": cint(row.odoo_tax_id), "product_id": cint(row.odoo_product_id)}
			for row in self.settings.get("tax_map") or []
		}
		self.journal_map = {
			row.erpnext_account: cint(row.odoo_journal_id) for row in self.settings.get("journal_map") or []
		}
		self.uom_map = {row.erpnext_uom: cint(row.odoo_uom_id) for row in self.settings.get("uom_map") or []}

	@property
	def client(self):
		if self._client is None:
			self._client = build_client(self.settings)
		return self._client

	def persist(self):
		"""Make Odoo IDs durable now, so a later failure in this job cannot orphan them."""
		if not frappe.in_test:
			frappe.db.commit()
		frappe.db.savepoint(SAVEPOINT)

	def has_field(self, model, field):
		if model not in self._fields:
			self._fields[model] = set(self.client.fields(model))
		return field in self._fields[model]

	def currency_id(self, code):
		if not code:
			return False
		if code not in self._currency:
			ids = self.client.search("res.currency", [["name", "=", code]], limit=1)
			if not ids:
				raise SyncValidationError(_("Currency {0} is not active in Odoo").format(code))
			self._currency[code] = ids[0]
		return self._currency[code]

	def company_currency(self):
		if self._company_currency is None:
			company = self.client.search_read("res.company", [], ["currency_id"], limit=1)
			self._company_currency = company[0]["currency_id"][1] if company else ""
		return self._company_currency

	def uom_id(self, uom):
		if not uom:
			return None
		if uom in self.uom_map:
			return self.uom_map[uom]
		if uom not in self._uom:
			ids = self.client.search("uom.uom", [["name", "=ilike", uom]], limit=1)
			self._uom[uom] = ids[0] if ids else None
		return self._uom[uom]

	def analytic_id(self, project):
		if not project:
			return False
		if project not in self._analytic:
			ensure(self, "Project", project)
			self._analytic[project] = mapped_id("Project", project, "account.analytic.account")
		return self._analytic[project]

	def tolerance(self):
		return flt(self.settings.get("amount_tolerance")) or 0.05


def remember(ctx, rec, odoo_id, **values):
	"""Store an Odoo ID on a sync record and commit it immediately."""
	rec.db_set({"odoo_id": odoo_id, **values})
	ctx.persist()


# --- entry points ---------------------------------------------------------------------


def ensure(ctx, doctype, name):
	"""Odoo ID for an ERPNext document, syncing it first if it is not up to date."""
	if not name:
		return False
	rec = get_record(doctype, name)
	if rec and cint(rec.odoo_id) and rec.status == "Synced":
		return cint(rec.odoo_id)
	try:
		return sync_document(ctx, doctype, name)
	except SkipSync:
		raise
	except Exception as e:
		raise SyncValidationError(_("{0} {1} could not be synced: {2}").format(doctype, name, e)) from e


def sync_document(ctx, doctype, name):
	key = (doctype, name)
	if key in ctx.in_progress:
		raise SyncValidationError(_("Circular dependency while syncing {0} {1}").format(doctype, name))
	ctx.in_progress.add(key)
	outer_warnings, ctx.warnings = ctx.warnings, []
	try:
		rec = upsert_record(doctype, name)
		revision = cint(rec.revision)
		try:
			doc = ctx.loader(doctype, name)
		except frappe.DoesNotExistError:
			raise SkipSync(_("{0} {1} no longer exists in ERPNext").format(doctype, name))
		odoo_id = HANDLERS[doctype](ctx, doc, rec)
		values = {
			"odoo_id": odoo_id,
			"last_attempt_on": now_datetime(),
			"warnings": "\n".join(ctx.warnings) or None,
			**_odoo_label(ctx, rec.odoo_model, odoo_id),
		}
		# If a hook re-queued this record while we worked (an edit, or a cancel), keep the
		# status and action it set: the next pass picks it up with the newer state.
		if cint(frappe.db.get_value(RECORD, rec.name, "revision")) == revision:
			values.update(status="Synced", pending_action="Sync", synced_on=now_datetime(), error=None)
		rec.db_set(values)
		ctx.persist()
		return odoo_id
	finally:
		ctx.in_progress.discard(key)
		ctx.warnings = outer_warnings + ctx.warnings


def cancel_document(ctx, doctype, name):
	rows = frappe.get_all(
		RECORD,
		filters={"reference_doctype": doctype, "reference_name": name, "odoo_id": [">", 0]},
		fields=["name", "odoo_model", "odoo_id"],
	)
	done = set()
	for row in rows:
		key = (row.odoo_model, cint(row.odoo_id))
		if key in done or row.odoo_model not in CANCEL_STEPS:
			continue
		done.add(key)
		state = _state(ctx, *key)
		if state not in CANCELLED_STATES:
			for method, context in CANCEL_STEPS[row.odoo_model](state):
				ctx.client.call(row.odoo_model, method, [key[1]], context=context)
			state = _state(ctx, *key)
		if state not in CANCELLED_STATES:
			raise SyncValidationError(
				_("Odoo did not cancel {0} {1}; it is still '{2}'").format(row.odoo_model, key[1], state)
			)
	frappe.db.set_value(
		RECORD,
		{"reference_doctype": doctype, "reference_name": name},
		{"status": "Cancelled", "odoo_state": "cancel" if done else None, "error": None},
	)
	ctx.persist()


def process_record(record_name, ctx=None):
	"""Run one queued/failed sync record. Never raises: the outcome is stored on the record."""
	if not frappe.db.exists(RECORD, record_name):
		return None
	if ctx is None and not is_enabled():
		return None
	rec = frappe.get_doc(RECORD, record_name)
	if rec.status not in ("Queued", "Failed"):
		return rec.status
	if not _acquire(record_name):
		return "Locked"
	try:
		ctx = ctx or SyncContext()
		frappe.db.savepoint(SAVEPOINT)
		try:
			if rec.pending_action == "Cancel":
				cancel_document(ctx, rec.reference_doctype, rec.reference_name)
			else:
				sync_document(ctx, rec.reference_doctype, rec.reference_name)
		except SkipSync as e:
			frappe.db.rollback(save_point=SAVEPOINT)
			frappe.db.set_value(
				RECORD, record_name, {"status": "Skipped", "error": str(e), "next_retry_at": None}
			)
		except Exception as e:
			frappe.db.rollback(save_point=SAVEPOINT)
			_record_failure(ctx, record_name, e)
		if not frappe.in_test:
			frappe.db.commit()
		return frappe.db.get_value(RECORD, record_name, "status")
	finally:
		_release(record_name)


def process_queue(immediate=False, limit=200):
	"""Cron entry point: queued records the enqueued job missed, and failed ones due for retry."""
	if not is_enabled():
		return 0
	now = now_datetime()
	queued_before = now if immediate else add_to_date(now, minutes=-5)
	names = frappe.db.sql(
		f"""select name from `tab{RECORD}`
		where ifnull(sub_key, '') = '' and (
			(status = 'Queued' and modified <= %(queued_before)s)
			or (status = 'Failed' and next_retry_at is not null and next_retry_at <= %(now)s)
		)
		order by creation asc limit %(limit)s""",
		{"queued_before": queued_before, "now": now, "limit": limit},
		pluck=True,
	)
	ctx = SyncContext() if names else None
	for name in names:
		ctx.warnings = []
		process_record(name, ctx=ctx)
	return len(names)


def queue(doctype, name, action="Sync"):
	"""Mark a document for sync (or cancel) and schedule a job after the current commit.

	A cancel always goes through the job, even when nothing has reached Odoo yet: a sync
	job may be mid-flight, and the revision bump makes it hand over to the cancel."""
	rec = upsert_record(doctype, name)
	rec.db_set(
		{
			"status": "Queued",
			"pending_action": action,
			"attempts": 0,
			"next_retry_at": None,
			"error": None,
			"revision": cint(rec.revision) + 1,
		}
	)
	frappe.enqueue(
		PROCESS_METHOD,
		queue="default",
		job_id=f"odoo-sync-{rec.name}",
		deduplicate=True,
		enqueue_after_commit=True,
		record_name=rec.name,
	)
	return rec


# --- handlers: master data ---------------------------------------------------------------


def _find_one(ctx, model, domain):
	ids = ctx.client.search(model, domain, limit=1, include_archived=True)
	return ids[0] if ids else None


def _still_exists(ctx, model, odoo_id):
	return bool(odoo_id) and bool(ctx.client.search(model, [["id", "=", odoo_id]], include_archived=True))


def _existing(ctx, rec, model, domain):
	odoo_id = cint(rec.odoo_id)
	if odoo_id and _still_exists(ctx, model, odoo_id):
		return odoo_id
	return _find_one(ctx, model, domain)


def sync_partner(ctx, doc, rec):
	is_customer = doc.doctype == "Customer"
	rank = "customer_rank" if is_customer else "supplier_rank"
	values = mappers.partner_values(doc, is_customer)
	odoo_id = _existing(ctx, rec, "res.partner", [["ref", "=", doc.name], [rank, ">", 0]])
	if odoo_id:
		ctx.client.write("res.partner", odoo_id, values)
		return odoo_id
	odoo_id = ctx.client.create("res.partner", {**values, rank: 1})
	remember(ctx, rec, odoo_id)
	return odoo_id


def sync_product(ctx, doc, rec):
	values = mappers.product_values(doc)
	odoo_id = _existing(ctx, rec, "product.product", [["default_code", "=", doc.item_code]])
	if odoo_id:
		# Odoo forbids changing a product's UOM once it has moves, so UOM is set on create only.
		ctx.client.write("product.product", odoo_id, values)
		return odoo_id
	uom = ctx.uom_id(doc.get("stock_uom"))
	if uom:
		values.update(uom_id=uom, uom_po_id=uom)
	elif doc.get("stock_uom"):
		ctx.warnings.append(
			_("UOM {0} has no Odoo match; the product uses Odoo's default unit").format(doc.stock_uom)
		)
	odoo_id = ctx.client.create("product.product", values)
	remember(ctx, rec, odoo_id)
	return odoo_id


def sync_project(ctx, doc, rec):
	plan_id = cint(ctx.settings.get("analytic_plan_id"))
	if not plan_id:
		raise SyncValidationError(_("Set the Analytic Plan ID in Odoo Integration Settings"))
	partner_id = ensure(ctx, "Customer", doc.get("customer")) if doc.get("customer") else None

	analytic_rec = upsert_record("Project", doc.name, "account.analytic.account")
	analytic_values = mappers.analytic_values(doc, plan_id, partner_id)
	analytic_id = _existing(ctx, analytic_rec, "account.analytic.account", [["code", "=", doc.name]])
	if analytic_id:
		ctx.client.write("account.analytic.account", analytic_id, analytic_values)
	else:
		analytic_id = ctx.client.create("account.analytic.account", analytic_values)
	remember(ctx, analytic_rec, analytic_id, status="Synced", synced_on=now_datetime())

	values = mappers.project_values(doc, analytic_id, partner_id)
	odoo_id = _existing(ctx, rec, "project.project", [["account_id", "=", analytic_id]])
	if odoo_id:
		ctx.client.write("project.project", odoo_id, values)
		return odoo_id
	odoo_id = ctx.client.create("project.project", values)
	remember(ctx, rec, odoo_id)
	return odoo_id


def sync_task(ctx, doc, rec):
	if not doc.get("project"):
		raise SkipSync(_("Tasks without a project are not sent to Odoo"))
	values = mappers.task_values(doc, ensure(ctx, "Project", doc.project))
	odoo_id = cint(rec.odoo_id)
	if odoo_id and _still_exists(ctx, "project.task", odoo_id):
		ctx.client.write("project.task", odoo_id, values)
		return odoo_id
	odoo_id = ctx.client.create("project.task", values)
	remember(ctx, rec, odoo_id)
	return odoo_id


# --- handlers: orders and invoices -------------------------------------------------------


def _lines(ctx, doc):
	tax_ids, charges = mappers.resolve_taxes(doc, ctx.tax_map)
	return mappers.build_lines(doc, lambda code: ensure(ctx, "Item", code), ctx.analytic_id, tax_ids, charges)


def _state(ctx, model, odoo_id):
	row = ctx.client.read(model, odoo_id, ["state"])
	if not row:
		raise SyncValidationError(_("Odoo {0} {1} no longer exists").format(model, odoo_id))
	return row["state"]


def _check_total(ctx, model, odoo_id, doc):
	expected = abs(flt(doc.grand_total))
	actual = flt(ctx.client.read(model, odoo_id, ["amount_total"])["amount_total"])
	if abs(actual - expected) > ctx.tolerance():
		raise SyncValidationError(
			_(
				"Odoo total {0} does not match ERPNext grand total {1}. The Odoo record (id {2}) was left in draft; "
				"check the tax mapping, then retry."
			).format(actual, expected, odoo_id)
		)


def _upsert_draft(ctx, rec, model, domain, values, line_field, lines, done_states):
	"""Create the Odoo document, or refresh it while it is still a draft.

	Returns (odoo_id, already_final)."""
	odoo_id = _existing(ctx, rec, model, domain)
	if odoo_id:
		state = _state(ctx, model, odoo_id)
		if state in done_states:
			return odoo_id, True
		if state in CANCELLED_STATES:
			raise SyncValidationError(
				_("Odoo {0} {1} is cancelled; it cannot be updated from ERPNext").format(model, odoo_id)
			)
		ctx.client.write(model, odoo_id, {**values, line_field: [(5, 0, 0), *lines]})
		if not cint(rec.odoo_id):
			remember(ctx, rec, odoo_id)
		return odoo_id, False
	odoo_id = ctx.client.create(model, {**values, line_field: lines})
	remember(ctx, rec, odoo_id)
	return odoo_id, False


def sync_sale_order(ctx, doc, rec):
	partner_id = ensure(ctx, "Customer", doc.customer)
	lines = [mappers.to_sale_line(line) for line in _lines(ctx, doc)]
	values = {
		"partner_id": partner_id,
		"client_order_ref": doc.name,
		"date_order": mappers.odoo_datetime(doc.transaction_date),
	}
	if doc.get("delivery_date") and ctx.has_field("sale.order", "commitment_date"):
		values["commitment_date"] = mappers.odoo_datetime(doc.delivery_date)
	if doc.get("project") and ctx.has_field("sale.order", "project_id"):
		values["project_id"] = ensure(ctx, "Project", doc.project)
	if doc.get("currency") and doc.currency != ctx.company_currency():
		# A sale order's currency comes from its pricelist in Odoo.
		pricelist = _find_one(ctx, "product.pricelist", [["currency_id", "=", ctx.currency_id(doc.currency)]])
		if not pricelist:
			raise SyncValidationError(
				_("Odoo has no pricelist in {0} for this sales order").format(doc.currency)
			)
		values["pricelist_id"] = pricelist

	odoo_id, final = _upsert_draft(
		ctx,
		rec,
		"sale.order",
		[["client_order_ref", "=", doc.name], ["partner_id", "=", partner_id]],
		values,
		"order_line",
		lines,
		done_states=("sale", "done"),
	)
	if not final:
		_check_total(ctx, "sale.order", odoo_id, doc)
		if cint(ctx.settings.get("confirm_orders")):
			ctx.client.call("sale.order", "action_confirm", [odoo_id])
	return odoo_id


def sync_purchase_order(ctx, doc, rec):
	partner_id = ensure(ctx, "Supplier", doc.supplier)
	fallback_date = doc.get("schedule_date") or doc.transaction_date
	lines = [mappers.to_purchase_line(line, fallback_date) for line in _lines(ctx, doc)]
	values = {
		"partner_id": partner_id,
		"partner_ref": doc.name,
		"date_order": mappers.odoo_datetime(doc.transaction_date),
		"currency_id": ctx.currency_id(doc.get("currency")),
	}
	odoo_id, final = _upsert_draft(
		ctx,
		rec,
		"purchase.order",
		[["partner_ref", "=", doc.name], ["partner_id", "=", partner_id]],
		values,
		"order_line",
		lines,
		done_states=("purchase", "done", "to approve"),
	)
	if not final:
		_check_total(ctx, "purchase.order", odoo_id, doc)
		if cint(ctx.settings.get("confirm_orders")):
			ctx.client.call("purchase.order", "button_confirm", [odoo_id])
	return odoo_id


def sync_invoice(ctx, doc, rec):
	is_sale = doc.doctype == "Sales Invoice"
	is_return = cint(doc.get("is_return"))
	move_type = ("out_" if is_sale else "in_") + ("refund" if is_return else "invoice")
	partner_id = ensure(ctx, "Customer" if is_sale else "Supplier", doc.customer if is_sale else doc.supplier)
	lines = [mappers.to_invoice_line(line) for line in _lines(ctx, doc)]

	values = {
		"move_type": move_type,
		"partner_id": partner_id,
		"ref": doc.name,
		"invoice_date": mappers.odoo_date(
			doc.posting_date if is_sale else doc.get("bill_date") or doc.posting_date
		),
		"invoice_date_due": mappers.odoo_date(doc.get("due_date") or doc.posting_date),
		"invoice_origin": mappers.source_orders(doc, "sales_order" if is_sale else "purchase_order"),
		"currency_id": ctx.currency_id(doc.get("currency")),
		"narration": (doc.get("remarks") if is_sale else mappers.purchase_invoice_note(doc)) or False,
	}
	if not is_sale:
		values["date"] = mappers.odoo_date(doc.posting_date)
	journal_id = cint(ctx.settings.get("sale_journal_id" if is_sale else "purchase_journal_id"))
	if journal_id:
		values["journal_id"] = journal_id
	if is_return and doc.get("return_against"):
		values["reversed_entry_id"] = ensure(ctx, doc.doctype, doc.return_against)

	odoo_id, final = _upsert_draft(
		ctx,
		rec,
		"account.move",
		[["ref", "=", doc.name], ["move_type", "=", move_type], ["partner_id", "=", partner_id]],
		values,
		"invoice_line_ids",
		lines,
		done_states=("posted",),
	)
	if not final:
		_check_total(ctx, "account.move", odoo_id, doc)
		if cint(ctx.settings.get("post_invoices")):
			ctx.client.call("account.move", "action_post", [odoo_id])
	return odoo_id


# --- handlers: payments ------------------------------------------------------------------


def sync_payment(ctx, doc, rec):
	if doc.payment_type not in ("Receive", "Pay"):
		raise SkipSync(_("Internal transfers are not sent to Odoo"))
	if doc.party_type not in ("Customer", "Supplier"):
		raise SkipSync(_("Only customer and supplier payments are sent to Odoo"))

	partner_id = ensure(ctx, doc.party_type, doc.party)
	bank_account = doc.paid_to if doc.payment_type == "Receive" else doc.paid_from
	journal_id = ctx.journal_map.get(bank_account) or cint(ctx.settings.get("bank_journal_id"))
	if not journal_id:
		raise SyncValidationError(
			_("Map bank account {0} to an Odoo journal, or set a default Bank Journal ID").format(
				bank_account
			)
		)
	memo_field = "memo" if ctx.has_field("account.payment", "memo") else "ref"
	payment_ids = []

	# 1. Amounts allocated to invoices: Odoo's register-payment wizard reconciles them.
	advance = flt(doc.get("unallocated_amount"))
	for ref in doc.get("references") or []:
		allocated = abs(flt(ref.allocated_amount))
		if not allocated:
			continue
		if ref.reference_doctype not in INVOICE_DOCTYPES:
			advance += allocated  # against an order / journal entry: an advance in Odoo
			continue
		sub_rec = upsert_record(doc.doctype, doc.name, "account.payment", f"row-{ref.idx}")
		if cint(sub_rec.odoo_id):
			payment_ids.append(cint(sub_rec.odoo_id))
			continue
		move_id = ensure(ctx, ref.reference_doctype, ref.reference_name)
		if _state(ctx, "account.move", move_id) != "posted":
			raise SyncValidationError(
				_("{0} is not posted in Odoo, so the payment cannot be registered against it").format(
					ref.reference_name
				)
			)
		memo = f"{doc.name} #{ref.idx}"
		payment_id = _find_one(ctx, "account.payment", [[memo_field, "=", memo]]) or _register_payment(
			ctx, move_id, journal_id, allocated, doc.posting_date, memo, memo_field
		)
		remember(ctx, sub_rec, payment_id, status="Synced", synced_on=now_datetime())
		payment_ids.append(payment_id)

	# 2. Anything not settling an invoice becomes a standalone posted payment.
	if advance > 0.005:
		sub_rec = upsert_record(doc.doctype, doc.name, "account.payment", "advance")
		payment_id = cint(sub_rec.odoo_id)
		if not payment_id:
			memo = f"{doc.name} (advance)"
			payment_id = _find_one(ctx, "account.payment", [[memo_field, "=", memo]])
			if not payment_id:
				party_currency = (
					doc.paid_from_account_currency
					if doc.payment_type == "Receive"
					else doc.paid_to_account_currency
				)
				payment_id = ctx.client.create(
					"account.payment",
					{
						"payment_type": "inbound" if doc.payment_type == "Receive" else "outbound",
						"partner_type": "customer" if doc.party_type == "Customer" else "supplier",
						"partner_id": partner_id,
						"amount": flt(advance, 2),
						"date": mappers.odoo_date(doc.posting_date),
						"journal_id": journal_id,
						"currency_id": ctx.currency_id(party_currency),
						memo_field: memo,
					},
				)
				remember(ctx, sub_rec, payment_id)
			if _state(ctx, "account.payment", payment_id) == "draft":
				ctx.client.call("account.payment", "action_post", [payment_id])
			remember(ctx, sub_rec, payment_id, status="Synced", synced_on=now_datetime())
		payment_ids.append(payment_id)

	if not payment_ids:
		raise SkipSync(_("Nothing on this payment entry maps to an Odoo payment"))
	return payment_ids[0]


def _register_payment(ctx, move_id, journal_id, amount, date, memo, memo_field):
	context = {"active_model": "account.move", "active_ids": [move_id]}
	wizard_id = ctx.client.create(
		"account.payment.register",
		{
			"journal_id": journal_id,
			"amount": flt(amount, 2),
			"payment_date": mappers.odoo_date(date),
			"communication": memo,
		},
		context=context,
	)
	result = ctx.client.call(
		"account.payment.register", "action_create_payments", [wizard_id], context=context
	)
	payment_id = result.get("res_id") if isinstance(result, dict) else None
	payment_id = payment_id or _find_one(ctx, "account.payment", [[memo_field, "=", memo]])
	if not payment_id:
		raise SyncValidationError(_("Odoo registered the payment but its ID could not be found"))
	return payment_id


HANDLERS = {
	"Customer": sync_partner,
	"Supplier": sync_partner,
	"Item": sync_product,
	"Project": sync_project,
	"Task": sync_task,
	"Sales Order": sync_sale_order,
	"Purchase Order": sync_purchase_order,
	"Sales Invoice": sync_invoice,
	"Purchase Invoice": sync_invoice,
	"Payment Entry": sync_payment,
}

# Model → steps (method, context) needed to cancel a record in the given state.
CANCEL_STEPS = {
	"account.move": lambda state: ([("button_draft", None)] if state == "posted" else [])
	+ [("button_cancel", None)],
	"account.payment": lambda state: ([("action_draft", None)] if state != "draft" else [])
	+ [("action_cancel", None)],
	"sale.order": lambda state: [("action_cancel", {"disable_cancel_warning": True})],
	"purchase.order": lambda state: [("button_cancel", None)],
}


# --- helpers ---------------------------------------------------------------------------


def _odoo_label(ctx, model, odoo_id):
	fields = ["name", "state"] if model in STATEFUL_MODELS else ["name"]
	try:
		row = ctx.client.read(model, odoo_id, fields) or {}
	except OdooError:
		return {}
	return {"odoo_reference": str(row.get("name") or "")[:140], "odoo_state": row.get("state")}


def _record_failure(ctx, record_name, error):
	attempts = cint(frappe.db.get_value(RECORD, record_name, "attempts")) + 1
	max_attempts = cint(ctx.settings.get("max_attempts")) if ctx else 5
	expected = isinstance(error, SyncValidationError | OdooError | frappe.ValidationError)
	message = str(error) if expected else f"{error}\n\n{traceback.format_exc()}"
	retry_at = None
	if attempts < (max_attempts or 5):
		retry_at = add_to_date(now_datetime(), minutes=min(5 * 2 ** (attempts - 1), 360))
	frappe.db.set_value(
		RECORD,
		record_name,
		{
			"status": "Failed",
			"attempts": attempts,
			"last_attempt_on": now_datetime(),
			"next_retry_at": retry_at,
			"error": message[:10000],
		},
	)


def _lock_key(record_name):
	return frappe.cache.make_key(f"odoo-sync-lock:{record_name}")


def _acquire(record_name):
	try:
		return bool(frappe.cache.set(_lock_key(record_name), 1, ex=900, nx=True))
	except Exception:
		return True  # no Redis lock available: job de-duplication still applies


def _release(record_name):
	try:
		frappe.cache.delete(_lock_key(record_name))
	except Exception:
		pass
