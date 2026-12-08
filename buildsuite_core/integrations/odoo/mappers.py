# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Pure ERPNext → Odoo value builders. No network and no database writes.

Line strategy: quantities are sent in the item's stock UOM (`stock_qty`), so an Odoo
product never needs a UOM conversion. The unit price is the line's net amount divided by
that quantity, rounded to Odoo's 2-decimal price precision. Any rounding difference goes on
an extra adjustment line, so the untaxed total in Odoo always equals ERPNext's net total.
"""

from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

import frappe
from frappe import _
from frappe.utils import cstr, flt, get_datetime, get_system_timezone, getdate, strip_html

PRICE_PRECISION = 2


class SyncValidationError(frappe.ValidationError):
	"""The ERPNext document cannot be represented in Odoo until something is configured."""


class SkipSync(Exception):
	"""This document is intentionally not sent to Odoo (e.g. an internal transfer)."""


# --- dates -------------------------------------------------------------------


def odoo_date(value):
	return getdate(value).isoformat() if value else False


def odoo_datetime(value, at=time(12, 0)):
	"""Odoo stores naive UTC datetimes; ERPNext stores naive system-timezone ones. A bare
	date becomes midday local time, so the calendar day survives the shift either way."""
	if not value:
		return False
	is_date_only = (isinstance(value, str) and len(value.strip()) <= 10) or (
		not isinstance(value, (str, datetime))
	)
	local = datetime.combine(getdate(value), at) if is_date_only else get_datetime(value)
	aware = local.replace(tzinfo=ZoneInfo(get_system_timezone()))
	return aware.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")


# --- master data ---------------------------------------------------------------


def partner_values(doc, is_customer):
	values = {
		"name": doc.get("customer_name" if is_customer else "supplier_name") or doc.name,
		"ref": doc.name,
		"company_type": "person"
		if doc.get(f"{'customer' if is_customer else 'supplier'}_type") == "Individual"
		else "company",
		"active": not doc.get("disabled"),
	}
	for erp_field, odoo_field in (("tax_id", "vat"), ("email_id", "email"), ("mobile_no", "phone")):
		if doc.get(erp_field):
			values[odoo_field] = doc.get(erp_field)
	return values


def product_values(doc):
	return {
		"name": doc.get("item_name") or doc.item_code,
		"default_code": doc.item_code,
		# Odoo 18: "consu" is Goods, "service" is a service. Stock tracking (is_storable)
		# is deliberately left off: Odoo would expect stock moves that ERPNext owns.
		"type": "consu" if doc.get("is_stock_item") else "service",
		"sale_ok": bool(doc.get("is_sales_item", 1)),
		"purchase_ok": bool(doc.get("is_purchase_item", 1)),
		"list_price": flt(doc.get("standard_rate")),
		"active": not doc.get("disabled"),
	}


def analytic_values(project, plan_id, partner_id=None):
	values = {
		"name": f"{project.name} - {project.project_name}"
		if project.project_name != project.name
		else project.name,
		"code": project.name,
		"plan_id": plan_id,
	}
	if partner_id:
		values["partner_id"] = partner_id
	return values


def project_values(project, analytic_id, partner_id=None):
	values = {"name": project.project_name or project.name, "account_id": analytic_id}
	if partner_id:
		values["partner_id"] = partner_id
	# Odoo enforces end >= start and treats the pair together; send both or neither.
	if project.get("expected_start_date") and project.get("expected_end_date"):
		values["date_start"] = odoo_date(project.expected_start_date)
		values["date"] = odoo_date(project.expected_end_date)
	return values


def task_values(task, project_id):
	values = {"name": task.subject, "project_id": project_id}
	if task.get("exp_end_date"):
		values["date_deadline"] = odoo_datetime(task.exp_end_date)
	if task.get("description"):
		values["description"] = task.description
	return values


# --- taxes -------------------------------------------------------------------


def resolve_taxes(doc, tax_map):
	"""Turn ERPNext tax rows into (Odoo tax ids applied to every line, extra charge lines).

	`tax_map` maps an ERPNext tax account to {"tax_id": int, "product_id": int}. Percentage
	rows ("On Net Total") need a mapped Odoo tax. Fixed rows ("Actual") become separate
	lines. Anything else cannot be represented faithfully and stops the sync."""
	tax_ids, charges = [], []
	for row in doc.get("taxes") or []:
		amount = flt(row.get("tax_amount"))
		if not amount:
			continue
		mapping = tax_map.get(row.account_head) or {}
		sign = -1 if row.get("add_deduct_tax") == "Deduct" else 1
		if row.charge_type == "On Net Total":
			if not mapping.get("tax_id"):
				raise SyncValidationError(
					_("Tax account {0} has no Odoo tax in Odoo Integration Settings → Tax Mapping").format(
						row.account_head
					)
				)
			if mapping["tax_id"] not in tax_ids:
				tax_ids.append(mapping["tax_id"])
		elif row.charge_type == "Actual":
			charges.append(
				{
					"name": cstr(row.get("description")) or row.account_head,
					"amount": sign * abs(amount),
					"product_id": mapping.get("product_id") or None,
				}
			)
		else:
			raise SyncValidationError(
				_(
					"Tax row {0} ({1}) uses charge type {2}; only On Net Total and Actual can be sent to Odoo"
				).format(row.idx, row.account_head, row.charge_type)
			)
	return tax_ids, charges


# --- lines -------------------------------------------------------------------


def line_label(item):
	label = cstr(item.get("item_name")) or item.item_code
	description = strip_html(cstr(item.get("description"))).strip()
	if description and description != label:
		label = f"{label}\n{description}"
	if item.get("uom") and item.get("stock_uom") and item.uom != item.stock_uom:
		label = f"{label}\n({flt(item.qty)} {item.uom})"
	return label


def build_lines(doc, product_id_for, analytic_id_for, tax_ids, charges):
	"""Neutral line dicts: product_id, name, quantity, price_unit, tax_ids, analytic_id,
	schedule_date. Order/invoice specific field names are applied by `to_*_line`."""
	lines = []
	for item in doc.get("items") or []:
		qty = abs(
			flt(item.get("stock_qty")) or flt(item.get("qty")) * flt(item.get("conversion_factor") or 1)
		)
		amount = abs(flt(item.get("net_amount")))
		if not qty:
			qty, price = 1, amount
		else:
			price = flt(amount / qty, PRICE_PRECISION)
		common = {
			"product_id": product_id_for(item.item_code),
			"tax_ids": tax_ids,
			"analytic_id": analytic_id_for(item.get("project") or doc.get("project")),
			"schedule_date": item.get("schedule_date") or doc.get("schedule_date"),
		}
		lines.append({**common, "name": line_label(item), "quantity": qty, "price_unit": price})
		residual = flt(amount - flt(price * qty, PRICE_PRECISION), PRICE_PRECISION)
		if abs(residual) >= 0.01:
			lines.append(
				{
					**common,
					"name": _("Rounding adjustment for {0}").format(item.item_code),
					"quantity": 1,
					"price_unit": residual,
				}
			)
	project_analytic = analytic_id_for(doc.get("project"))
	for charge in charges:
		lines.append(
			{
				"product_id": charge["product_id"],
				"name": charge["name"],
				"quantity": 1,
				"price_unit": charge["amount"],
				"tax_ids": [],
				"analytic_id": project_analytic,
				"schedule_date": doc.get("schedule_date"),
			}
		)
	return lines


def _analytic(line):
	return {str(line["analytic_id"]): 100} if line.get("analytic_id") else False


def to_invoice_line(line):
	values = {
		"name": line["name"],
		"quantity": line["quantity"],
		"price_unit": line["price_unit"],
		"tax_ids": [(6, 0, line["tax_ids"])],
		"analytic_distribution": _analytic(line),
	}
	if line.get("product_id"):
		values["product_id"] = line["product_id"]
	return (0, 0, values)


def to_sale_line(line):
	if not line.get("product_id"):
		raise SyncValidationError(
			_("Line '{0}' needs an Odoo product; set one on its Tax Mapping row").format(line["name"])
		)
	return (
		0,
		0,
		{
			"product_id": line["product_id"],
			"name": line["name"],
			"product_uom_qty": line["quantity"],
			"price_unit": line["price_unit"],
			"tax_id": [(6, 0, line["tax_ids"])],
			"analytic_distribution": _analytic(line),
		},
	)


def to_purchase_line(line, fallback_date):
	if not line.get("product_id"):
		raise SyncValidationError(
			_("Line '{0}' needs an Odoo product; set one on its Tax Mapping row").format(line["name"])
		)
	return (
		0,
		0,
		{
			"product_id": line["product_id"],
			"name": line["name"],
			"product_qty": line["quantity"],
			"price_unit": line["price_unit"],
			"taxes_id": [(6, 0, line["tax_ids"])],
			"analytic_distribution": _analytic(line),
			"date_planned": odoo_datetime(line.get("schedule_date") or fallback_date),
		},
	)


def source_orders(doc, field):
	names = []
	for item in doc.get("items") or []:
		if item.get(field) and item.get(field) not in names:
			names.append(item.get(field))
	return ", ".join(names) or False


def purchase_invoice_note(doc):
	"""Odoo has no retention or advance-recovery concept; carry them as a readable note so
	the Odoo user can see why the payable will not be paid in full."""
	parts = []
	if doc.get("bill_no"):
		parts.append(_("Supplier bill no: {0}").format(doc.bill_no))
	if flt(doc.get("retention_amount")):
		parts.append(
			_("Retention held in ERPNext: {0} {1}").format(flt(doc.retention_amount, 2), doc.currency)
		)
	if flt(doc.get("total_advance")):
		parts.append(
			_("Advance recovered in ERPNext: {0} {1}").format(flt(doc.total_advance, 2), doc.currency)
		)
	if doc.get("remarks") and doc.remarks != "No Remarks":
		parts.append(cstr(doc.remarks))
	return "\n".join(parts) or False
