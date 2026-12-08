# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Odoo sync: mappers, engine (against an in-memory fake Odoo), hooks and the JSON-RPC client.

ERPNext documents are built in memory and handed to the engine through its loader, so these
tests need no Company / chart of accounts. Only Odoo Sync Records touch the database, and
BuildSuiteTestCase rolls them back."""

from collections import defaultdict
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

import frappe
from frappe.utils import flt, get_system_timezone

from buildsuite_core.integrations.odoo import engine, events, mappers
from buildsuite_core.integrations.odoo.client import OdooAuthError, OdooClient, OdooError
from buildsuite_core.tests.base import BuildSuiteTestCase

LINE_FIELDS = {"sale.order": "order_line", "purchase.order": "order_line", "account.move": "invoice_line_ids"}
QTY_FIELDS = ("product_uom_qty", "product_qty", "quantity")
TAX_FIELDS = ("tax_id", "taxes_id", "tax_ids")

TRANSITIONS = {
	("sale.order", "action_confirm"): "sale",
	("sale.order", "action_cancel"): "cancel",
	("purchase.order", "button_confirm"): "purchase",
	("purchase.order", "button_cancel"): "cancel",
	("account.move", "action_post"): "posted",
	("account.move", "button_draft"): "draft",
	("account.move", "button_cancel"): "cancel",
	("account.payment", "action_post"): "in_process",
	("account.payment", "action_draft"): "draft",
	("account.payment", "action_cancel"): "canceled",
}


class FakeOdoo(OdooClient):
	"""Just enough of Odoo 18 for the engine: CRUD, domains, line commands, totals, workflows."""

	def __init__(self):
		self.tables = defaultdict(dict)
		self.calls = []
		self.tax_percent = {10: 10.0}
		self._next = 100
		self._uid = 8
		self.tables["res.company"][1] = {"name": "MAX PRO", "currency_id": [156, "QAR"]}
		self.tables["res.currency"][156] = {"name": "QAR"}
		self.tables["res.currency"][2] = {"name": "USD"}
		self.tables["uom.uom"][1] = {"name": "Units"}
		self.tables["uom.uom"][2] = {"name": "kg"}
		self.extra_fields = {"sale.order": {"project_id", "commitment_date"}, "account.payment": {"memo"}}

	# --- dispatch -------------------------------------------------------------
	def execute(self, model, method, *args, **kwargs):
		self.calls.append((model, method))
		handler = getattr(self, f"_m_{method}", None)
		if handler is None:
			return self._workflow(model, method, args[0])
		return handler(model, *args, **kwargs)

	def count(self, model, method):
		return sum(1 for call in self.calls if call == (model, method))

	def rows(self, model):
		return [{"id": i, **row} for i, row in self.tables[model].items()]

	# --- generic ORM ------------------------------------------------------------
	def _match(self, row_id, row, domain):
		for field, op, value in domain:
			current = row_id if field == "id" else row.get(field)
			if op == "=" and current != value:
				return False
			if op == ">" and not (current or 0) > value:
				return False
			if op == "=ilike" and str(current or "").lower() != str(value).lower():
				return False
			if op == "in" and current not in value:
				return False
		return True

	def _m_search(self, model, domain, limit=None, **_):
		ids = [i for i, row in sorted(self.tables[model].items()) if self._match(i, row, domain)]
		return ids[:limit] if limit else ids

	def _m_search_read(self, model, domain, fields=None, limit=None, **_):
		return [self._project(model, i, fields) for i in self._m_search(model, domain, limit)]

	def _m_read(self, model, ids, fields=None, **_):
		return [self._project(model, i, fields) for i in ids if i in self.tables[model]]

	def _project(self, model, record_id, fields):
		row = self.tables[model][record_id]
		return {"id": record_id, **{f: row.get(f, False) for f in fields or row}}

	def _m_fields_get(self, model, **_):
		return {field: {} for field in self.extra_fields.get(model, ())}

	def _m_create(self, model, values, context=None):
		self._next += 1
		row = {}
		if model in ("sale.order", "purchase.order", "account.move", "account.payment"):
			row["state"] = "draft"
		if model == "account.payment.register":
			row["active_ids"] = list(context["active_ids"])
		self.tables[model][self._next] = row
		self._apply(model, row, values)
		return self._next

	def _m_write(self, model, ids, values):
		for record_id in ids:
			self._apply(model, self.tables[model][record_id], values)
		return True

	def _m_check_access_rights(self, model, right, **_):
		return False

	def _apply(self, model, row, values):
		line_field = LINE_FIELDS.get(model)
		for key, value in values.items():
			if key == line_field:
				lines = row.setdefault(key, [])
				for command in value:
					if command[0] == 5:
						lines.clear()
					elif command[0] == 0:
						lines.append(dict(command[2]))
			else:
				row[key] = value
		if line_field:
			row["amount_total"] = self._total(row.get(line_field, []))
			row["amount_residual"] = row["amount_total"]

	def _total(self, lines):
		total = 0.0
		for line in lines:
			qty = next(line[f] for f in QTY_FIELDS if f in line)
			subtotal = round(qty * round(line["price_unit"], 2), 2)
			tax_ids = next((line[f][0][2] for f in TAX_FIELDS if f in line), [])
			total += subtotal * (1 + sum(self.tax_percent[t] for t in tax_ids) / 100)
		return round(total, 2)

	# --- workflows --------------------------------------------------------------
	def _workflow(self, model, method, ids):
		if (model, method) == ("account.payment.register", "action_create_payments"):
			wizard = self.tables[model][ids[0]]
			payment_id = self._m_create(
				"account.payment",
				{
					"amount": wizard["amount"],
					"memo": wizard["communication"],
					"journal_id": wizard["journal_id"],
				},
			)
			self.tables["account.payment"][payment_id]["state"] = "in_process"
			for move_id in wizard["active_ids"]:
				self.tables["account.move"][move_id]["amount_residual"] -= wizard["amount"]
			return {"res_model": "account.payment", "res_id": payment_id}
		new_state = TRANSITIONS[(model, method)]
		for record_id in ids:
			row = self.tables[model][record_id]
			row["state"] = new_state
			if (model, method) == ("account.move", "action_post"):
				row["name"] = f"INV/2026/{record_id:05d}"
		return True


class TestOdooSync(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.settings = frappe.get_single(engine.SETTINGS)
		self.settings.update(
			{
				"enabled": 1,
				"sale_journal_id": 1,
				"purchase_journal_id": 2,
				"bank_journal_id": 3,
				"analytic_plan_id": 1,
				"post_invoices": 1,
				"confirm_orders": 1,
				"amount_tolerance": 0.05,
				"max_attempts": 5,
			}
		)
		self.settings.set("tax_map", [])
		self.settings.append("tax_map", {"erpnext_account": "VAT 10 - T", "odoo_tax_id": 10})
		self.odoo = FakeOdoo()
		self.docs = {}
		self.ctx = self._ctx()

	def _ctx(self):
		return engine.SyncContext(
			self.settings, client=self.odoo, loader=lambda dt, name: self.docs[(dt, name)]
		)

	# --- in-memory ERPNext documents -------------------------------------------
	def _doc(self, values):
		doc = frappe.get_doc(values)
		self.docs[(doc.doctype, doc.name)] = doc
		return doc

	def _masters(self):
		self._doc(
			{
				"doctype": "Customer",
				"name": "CUST-1",
				"customer_name": "Al Khor WLL",
				"customer_type": "Company",
			}
		)
		self._doc(
			{
				"doctype": "Supplier",
				"name": "SUP-1",
				"supplier_name": "Doha Tiles",
				"supplier_type": "Company",
			}
		)
		self._doc(
			{
				"doctype": "Item",
				"name": "TILE",
				"item_code": "TILE",
				"item_name": "Floor Tile",
				"is_stock_item": 1,
				"stock_uom": "Kg",
			}
		)
		self._doc(
			{
				"doctype": "Item",
				"name": "LABOUR",
				"item_code": "LABOUR",
				"item_name": "Tiling Labour",
				"stock_uom": "Units",
			}
		)
		self._doc(
			{"doctype": "Project", "name": "PRJ-1", "project_name": "Lusail Tower", "customer": "CUST-1"}
		)

	def _sales_invoice(self, name="SINV-1", taxes=True, **extra):
		items = [
			{
				"item_code": "TILE",
				"item_name": "Floor Tile",
				"qty": 3,
				"stock_qty": 3,
				"uom": "Kg",
				"stock_uom": "Kg",
				"net_amount": 100,
			},
			{
				"item_code": "LABOUR",
				"item_name": "Tiling Labour",
				"qty": 2,
				"stock_qty": 2,
				"uom": "Units",
				"stock_uom": "Units",
				"net_amount": 50,
			},
		]
		tax_rows = [
			{"account_head": "VAT 10 - T", "charge_type": "On Net Total", "rate": 10, "tax_amount": 15}
		]
		return self._doc(
			{
				"doctype": "Sales Invoice",
				"name": name,
				"customer": "CUST-1",
				"posting_date": "2026-12-05",
				"due_date": "2026-12-20",
				"currency": "QAR",
				"project": "PRJ-1",
				"items": items,
				"taxes": tax_rows if taxes else [],
				"grand_total": 165 if taxes else 150,
				**extra,
			}
		)

	def _status(self, doctype, name):
		return frappe.db.get_value(
			engine.RECORD,
			engine.record_name(doctype, name, engine.DOCTYPE_MODEL[doctype]),
			["status", "odoo_id", "error", "attempts", "next_retry_at"],
			as_dict=True,
		)

	# --- mappers ---------------------------------------------------------------
	def test_rounding_residual_goes_on_an_adjustment_line(self):
		self._masters()
		doc = self._sales_invoice(taxes=False)
		lines = mappers.build_lines(doc, lambda code: 1, lambda project: 7, [], [])
		# 100 / 3 = 33.33 → 99.99, so a 0.01 adjustment line follows the tile line.
		self.assertEqual([round(l["price_unit"], 2) for l in lines], [33.33, 0.01, 25.0])
		self.assertAlmostEqual(sum(l["quantity"] * l["price_unit"] for l in lines), 150, places=2)
		self.assertEqual(mappers.to_invoice_line(lines[0])[2]["analytic_distribution"], {"7": 100})

	def test_dates_become_utc_midday(self):
		expected = (
			datetime(2026, 12, 5, 12, 0, tzinfo=ZoneInfo(get_system_timezone()))
			.astimezone(UTC)
			.strftime("%Y-%m-%d %H:%M:%S")
		)
		self.assertEqual(mappers.odoo_datetime("2026-12-05"), expected)
		self.assertEqual(mappers.odoo_date("2026-12-05"), "2026-12-05")
		self.assertFalse(mappers.odoo_datetime(None))

	def test_unsupported_tax_rows_are_refused(self):
		doc = frappe._dict(
			taxes=[frappe._dict(idx=1, account_head="X", charge_type="On Previous Row Total", tax_amount=5)]
		)
		with self.assertRaises(mappers.SyncValidationError):
			mappers.resolve_taxes(doc, {})
		doc.taxes[0].charge_type = "On Net Total"
		with self.assertRaisesRegex(mappers.SyncValidationError, "no Odoo tax"):
			mappers.resolve_taxes(doc, {})

	def test_purchase_invoice_note_carries_retention_and_advance(self):
		doc = frappe._dict(
			bill_no="B-77", retention_amount=500, total_advance=1000, currency="QAR", remarks=None
		)
		note = mappers.purchase_invoice_note(doc)
		self.assertIn("B-77", note)
		self.assertIn("Retention held in ERPNext: 500.0 QAR", note)
		self.assertIn("Advance recovered in ERPNext: 1000.0 QAR", note)

	# --- engine -----------------------------------------------------------------
	def test_sales_invoice_sends_dependencies_then_posts(self):
		self._masters()
		self._sales_invoice()
		move_id = engine.sync_document(self.ctx, "Sales Invoice", "SINV-1")

		partner = self.odoo.rows("res.partner")
		self.assertEqual(len(partner), 1)
		self.assertEqual((partner[0]["ref"], partner[0]["customer_rank"]), ("CUST-1", 1))
		products = {p["default_code"]: p for p in self.odoo.rows("product.product")}
		self.assertEqual(products["TILE"]["uom_id"], 2)  # "Kg" matched Odoo "kg"
		self.assertEqual(products["TILE"]["type"], "consu")
		self.assertEqual(products["LABOUR"]["type"], "service")
		analytic = self.odoo.rows("account.analytic.account")[0]
		project = self.odoo.rows("project.project")[0]
		self.assertEqual((analytic["code"], project["account_id"]), ("PRJ-1", analytic["id"]))

		move = self.odoo.tables["account.move"][move_id]
		self.assertEqual(
			(move["state"], move["move_type"], move["ref"], move["journal_id"]),
			("posted", "out_invoice", "SINV-1", 1),
		)
		self.assertEqual(move["amount_total"], 165)
		self.assertTrue(
			all(l["analytic_distribution"] == {str(analytic["id"]): 100} for l in move["invoice_line_ids"])
		)
		self.assertTrue(all(l["tax_ids"] == [(6, 0, [10])] for l in move["invoice_line_ids"]))

		for doctype, name in (
			("Sales Invoice", "SINV-1"),
			("Customer", "CUST-1"),
			("Item", "TILE"),
			("Project", "PRJ-1"),
		):
			self.assertEqual(self._status(doctype, name).status, "Synced", doctype)
		rec = frappe.get_doc(engine.RECORD, engine.record_name("Sales Invoice", "SINV-1", "account.move"))
		self.assertEqual((rec.odoo_reference, rec.odoo_state), (f"INV/2026/{move_id:05d}", "posted"))

	def test_resync_and_lost_mapping_do_not_duplicate(self):
		self._masters()
		self._sales_invoice()
		first = engine.sync_document(self.ctx, "Sales Invoice", "SINV-1")
		self.assertEqual(engine.sync_document(self._ctx(), "Sales Invoice", "SINV-1"), first)
		# Odoo created it but our mapping was lost: the reference search adopts it.
		frappe.db.delete(engine.RECORD)
		self.assertEqual(engine.sync_document(self._ctx(), "Sales Invoice", "SINV-1"), first)
		self.assertEqual(len(self.odoo.rows("account.move")), 1)
		self.assertEqual(len(self.odoo.rows("res.partner")), 1)
		self.assertEqual(len(self.odoo.rows("product.product")), 2)
		self.assertEqual(self.odoo.count("account.move", "action_post"), 1)

	def test_unmapped_tax_fails_without_touching_odoo_invoices(self):
		self._masters()
		self._sales_invoice()
		self.settings.set("tax_map", [])
		rec = engine.upsert_record("Sales Invoice", "SINV-1")
		self.assertEqual(engine.process_record(rec.name, ctx=self._ctx()), "Failed")
		status = self._status("Sales Invoice", "SINV-1")
		self.assertIn("VAT 10 - T", status.error)
		self.assertEqual(status.attempts, 1)
		self.assertIsNotNone(status.next_retry_at)
		self.assertEqual(self.odoo.rows("account.move"), [])

	def test_total_mismatch_keeps_draft_and_retry_reuses_it(self):
		self._masters()
		self._sales_invoice()
		self.odoo.tax_percent[10] = 5.0  # Odoo's tax disagrees with ERPNext's 10%
		rec = engine.upsert_record("Sales Invoice", "SINV-1")
		self.assertEqual(engine.process_record(rec.name, ctx=self._ctx()), "Failed")
		self.assertIn("does not match", self._status("Sales Invoice", "SINV-1").error)
		[move] = self.odoo.rows("account.move")
		self.assertEqual(move["state"], "draft")
		self.assertEqual(
			self._status("Sales Invoice", "SINV-1").odoo_id, move["id"]
		)  # kept despite the failure

		self.odoo.tax_percent[10] = 10.0
		self.assertEqual(engine.process_record(rec.name, ctx=self._ctx()), "Synced")
		self.assertEqual(len(self.odoo.rows("account.move")), 1)
		self.assertEqual(self.odoo.tables["account.move"][move["id"]]["state"], "posted")
		self.assertEqual(len(self.odoo.tables["account.move"][move["id"]]["invoice_line_ids"]), 3)

	def test_payment_registers_against_invoice_and_sends_remainder_as_advance(self):
		self._masters()
		self._sales_invoice()
		self._doc(
			{
				"doctype": "Payment Entry",
				"name": "PE-1",
				"payment_type": "Receive",
				"party_type": "Customer",
				"party": "CUST-1",
				"paid_to": "Bank - T",
				"paid_from_account_currency": "QAR",
				"posting_date": "2026-12-06",
				"unallocated_amount": 40,
				"references": [
					{"reference_doctype": "Sales Invoice", "reference_name": "SINV-1", "allocated_amount": 60}
				],
			}
		)
		engine.sync_document(self.ctx, "Payment Entry", "PE-1")

		payments = {p["memo"]: p for p in self.odoo.rows("account.payment")}
		self.assertEqual(set(payments), {"PE-1 #1", "PE-1 (advance)"})
		self.assertEqual(payments["PE-1 #1"]["amount"], 60)
		self.assertEqual(payments["PE-1 (advance)"]["amount"], 40)
		self.assertEqual(payments["PE-1 (advance)"]["state"], "in_process")
		self.assertEqual(payments["PE-1 (advance)"]["payment_type"], "inbound")
		[move] = self.odoo.rows("account.move")
		self.assertEqual(move["amount_residual"], 105)

		engine.sync_document(self._ctx(), "Payment Entry", "PE-1")
		self.assertEqual(len(self.odoo.rows("account.payment")), 2)

	def test_internal_transfer_is_skipped(self):
		self._doc({"doctype": "Payment Entry", "name": "PE-2", "payment_type": "Internal Transfer"})
		rec = engine.upsert_record("Payment Entry", "PE-2")
		self.assertEqual(engine.process_record(rec.name, ctx=self._ctx()), "Skipped")

	def test_cancel_unposts_and_cancels_in_odoo(self):
		self._masters()
		self._sales_invoice()
		move_id = engine.sync_document(self.ctx, "Sales Invoice", "SINV-1")
		engine.cancel_document(self._ctx(), "Sales Invoice", "SINV-1")
		self.assertEqual(self.odoo.tables["account.move"][move_id]["state"], "cancel")
		self.assertEqual(self._status("Sales Invoice", "SINV-1").status, "Cancelled")

	def test_sales_order_is_confirmed_with_project_link(self):
		self._masters()
		self._doc(
			{
				"doctype": "Sales Order",
				"name": "SO-1",
				"customer": "CUST-1",
				"transaction_date": "2026-12-01",
				"currency": "QAR",
				"project": "PRJ-1",
				"items": [{"item_code": "LABOUR", "qty": 4, "stock_qty": 4, "net_amount": 400}],
				"grand_total": 400,
			}
		)
		order_id = engine.sync_document(self.ctx, "Sales Order", "SO-1")
		order = self.odoo.tables["sale.order"][order_id]
		self.assertEqual((order["state"], order["client_order_ref"]), ("sale", "SO-1"))
		self.assertEqual(order["project_id"], self.odoo.rows("project.project")[0]["id"])
		self.assertEqual(order["order_line"][0]["product_uom_qty"], 4)

	def test_purchase_invoice_from_subcontractor_bill_is_a_vendor_bill(self):
		self._masters()
		self._doc(
			{
				"doctype": "Purchase Invoice",
				"name": "PINV-1",
				"supplier": "SUP-1",
				"bill_no": "RA-03",
				"bill_date": "2026-12-03",
				"posting_date": "2026-12-04",
				"currency": "QAR",
				"project": "PRJ-1",
				"retention_amount": 50,
				"items": [{"item_code": "LABOUR", "qty": 10, "stock_qty": 10, "net_amount": 1000}],
				"grand_total": 1000,
			}
		)
		move_id = engine.sync_document(self.ctx, "Purchase Invoice", "PINV-1")
		move = self.odoo.tables["account.move"][move_id]
		self.assertEqual(
			(move["move_type"], move["journal_id"], move["invoice_date"], move["date"]),
			("in_invoice", 2, "2026-12-03", "2026-12-04"),
		)
		self.assertIn("Retention held in ERPNext: 50.0 QAR", move["narration"])
		supplier = next(p for p in self.odoo.rows("res.partner") if p["ref"] == "SUP-1")
		self.assertEqual(supplier["supplier_rank"], 1)
		self.assertNotIn("customer_rank", supplier)

	def test_change_during_sync_leaves_record_queued(self):
		self._masters()
		original = engine.HANDLERS["Customer"]

		def handler_with_concurrent_edit(ctx, doc, rec):
			frappe.db.set_value(engine.RECORD, rec.name, "revision", (rec.revision or 0) + 1)
			return original(ctx, doc, rec)

		with patch.dict(engine.HANDLERS, {"Customer": handler_with_concurrent_edit}):
			engine.sync_document(self.ctx, "Customer", "CUST-1")
		self.assertEqual(self._status("Customer", "CUST-1").status, "Queued")

	# --- hooks --------------------------------------------------------------------
	def test_hooks_do_nothing_while_disabled(self):
		doc = self._sales_invoice()
		with patch.object(engine, "get_settings", return_value=frappe._dict(enabled=0)):
			events.on_submit(doc)
		self.assertFalse(frappe.db.exists(engine.RECORD, {"reference_name": "SINV-1"}))

	def test_submit_queues_after_commit_and_respects_company_and_toggles(self):
		doc = self._sales_invoice(company="Other Co")
		with (
			patch.object(engine, "get_settings", return_value=self.settings),
			patch("frappe.enqueue") as enqueue,
		):
			self.settings.company = "Main Co"
			events.on_submit(doc)
			self.assertFalse(enqueue.called)

			self.settings.company = None
			self.settings.sync_sales_invoices = 0
			events.on_submit(doc)
			self.assertFalse(enqueue.called)

			self.settings.sync_sales_invoices = 1
			events.on_submit(doc)
			kwargs = enqueue.call_args.kwargs
			self.assertTrue(kwargs["enqueue_after_commit"] and kwargs["deduplicate"])
		self.assertEqual(self._status("Sales Invoice", "SINV-1").status, "Queued")

	def test_cancel_before_anything_was_sent_makes_no_odoo_call(self):
		doc = self._sales_invoice()
		with (
			patch.object(engine, "get_settings", return_value=self.settings),
			patch("frappe.enqueue"),
		):
			events.on_submit(doc)
			events.on_cancel(doc)
		rec_name = engine.record_name("Sales Invoice", "SINV-1", "account.move")
		self.assertEqual(engine.process_record(rec_name, ctx=self._ctx()), "Cancelled")
		self.assertEqual(self.odoo.calls, [])

	def test_cancel_arriving_mid_sync_is_not_overwritten(self):
		self._masters()
		doc = self._sales_invoice()
		original = engine.HANDLERS["Sales Invoice"]

		def handler_cancelled_meanwhile(ctx, erp_doc, rec):
			move_id = original(ctx, erp_doc, rec)
			with patch.object(engine, "get_settings", return_value=self.settings), patch("frappe.enqueue"):
				events.on_cancel(doc)  # the user cancels while the job is still running
			return move_id

		with patch.dict(engine.HANDLERS, {"Sales Invoice": handler_cancelled_meanwhile}):
			move_id = engine.sync_document(self.ctx, "Sales Invoice", "SINV-1")
		status = frappe.db.get_value(
			engine.RECORD,
			engine.record_name("Sales Invoice", "SINV-1", "account.move"),
			["status", "pending_action", "odoo_id"],
			as_dict=True,
		)
		self.assertEqual(
			(status.status, status.pending_action, status.odoo_id), ("Queued", "Cancel", move_id)
		)
		rec_name = engine.record_name("Sales Invoice", "SINV-1", "account.move")
		self.assertEqual(engine.process_record(rec_name, ctx=self._ctx()), "Cancelled")
		self.assertEqual(self.odoo.tables["account.move"][move_id]["state"], "cancel")

	def test_master_resave_without_relevant_change_is_not_queued(self):
		self._masters()
		engine.sync_document(self.ctx, "Customer", "CUST-1")
		doc = self.docs[("Customer", "CUST-1")]
		doc._doc_before_save = frappe.get_doc(doc.as_dict())  # the snapshot Frappe takes on save
		doc.flags.ignore_links = True
		with (
			patch.object(engine, "get_settings", return_value=self.settings),
			patch("frappe.enqueue") as enqueue,
		):
			doc.website = "https://example.com"  # not sent to Odoo
			events.on_update(doc)
			self.assertFalse(enqueue.called)
			doc.customer_name = "Al Khor Contracting WLL"
			events.on_update(doc)
			self.assertTrue(enqueue.called)
		self.assertEqual(self._status("Customer", "CUST-1").status, "Queued")

	# --- client -------------------------------------------------------------------
	def _client(self, body):
		session = MagicMock()
		session.post.return_value.json.return_value = body
		return OdooClient(
			"https://odoo.example/", "db", "api@example.com", "SECRET-KEY", session=session
		), session

	def test_client_raises_on_jsonrpc_error_without_leaking_the_key(self):
		client, session = self._client(
			{
				"jsonrpc": "2.0",
				"error": {
					"message": "Odoo Server Error",
					"data": {"name": "odoo.exceptions.AccessError", "message": "Access Denied"},
				},
			}
		)
		client._uid = 8
		with self.assertRaises(OdooError) as raised:
			client.search("res.partner", [])
		self.assertEqual(str(raised.exception), "Access Denied")
		self.assertNotIn("SECRET-KEY", repr(raised.exception))
		self.assertEqual(session.post.call_args.args[0], "https://odoo.example/jsonrpc")

	def test_client_rejects_failed_login(self):
		client, _ = self._client({"jsonrpc": "2.0", "result": False})
		with self.assertRaises(OdooAuthError):
			client.authenticate()

	def test_api_key_resolution_order(self):
		from buildsuite_core.patches.configure_odoo_test_connection import DEFAULT_API_KEY

		settings = frappe._dict(odoo_url="https://odoo.example", database="db", login="api@example.com")
		# No form key, no site_config key -> the bundled default is the last resort.
		settings.get_password = lambda *a, **k: None
		conf_without_key = {k: v for k, v in frappe.local.conf.items() if k != "odoo_api_key"}
		with patch.object(frappe.local, "conf", frappe._dict(conf_without_key)):
			self.assertEqual(engine.build_client(settings)._api_key, DEFAULT_API_KEY)
		# site_config beats the bundled default.
		with patch.dict(frappe.local.conf, {"odoo_api_key": "FROM-SITE-CONFIG"}):
			self.assertEqual(engine.build_client(settings)._api_key, "FROM-SITE-CONFIG")
		# A key on the form beats both.
		settings.get_password = lambda *a, **k: "FROM-FORM"
		with patch.dict(frappe.local.conf, {"odoo_api_key": "FROM-SITE-CONFIG"}):
			self.assertEqual(engine.build_client(settings)._api_key, "FROM-FORM")
