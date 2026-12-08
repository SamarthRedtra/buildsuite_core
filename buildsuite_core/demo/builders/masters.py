# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Masters: people, the QAR price book, assemblies, templates, parties, items and plant."""

import frappe
from frappe.utils import add_days, now_datetime

from buildsuite_core.demo import data
from buildsuite_core.demo.builders.common import day, ensure, stamp, user

FEMALE = {"Farah", "Sana", "Lina", "Maryam"}
DESIGNATIONS = {
	"Director / Owner": "Managing Director",
	"Project Manager": "Project Manager",
	"Estimator": "Engineer",
	"Quantity Surveyor": "Engineer",
	"Site Engineer": "Engineer",
	"Foreman / Supervisor": "Manager",
	"Procurement Officer": "Administrative Officer",
	"Store Keeper": "Associate",
	"Accountant": "Accountant",
	"HR Manager": "HR Manager",
	"BuildSuite Administrator": "Administrative Officer",
}


def users():
	for key, (first, last, persona) in data.USERS.items():
		email = user(key)
		if frappe.db.exists("User", email):
			doc = frappe.get_doc("User", email)
			if doc.persona != persona or not doc.enabled:
				doc.persona, doc.enabled = persona, 1
				doc.save(ignore_permissions=True)
		else:
			doc = frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": first,
					"last_name": last,
					"user_type": "System User",
					"send_welcome_email": 0,
					"persona": persona,
					"time_zone": "Asia/Qatar",
					"new_password": data.PASSWORD,
				}
			)
			doc.flags.ignore_password_policy = True
			doc.insert(ignore_permissions=True)
		if not frappe.db.exists("Employee", {"user_id": email}):
			emp = frappe.get_doc(
				{
					"doctype": "Employee",
					"first_name": first,
					"last_name": last,
					"gender": "Female" if first in FEMALE else "Male",
					"date_of_birth": f"{1975 + len(first + last) % 18}-0{1 + len(last) % 9}-1{len(first) % 9}",
					"date_of_joining": f"{2014 + len(first) % 9}-0{1 + len(first) % 9}-01",
					"status": "Active",
					"company": data.COMPANY,
					"user_id": email,
					"designation": DESIGNATIONS.get(persona),
					"prefered_contact_email": "User ID",
				}
			)
			emp.insert(ignore_permissions=True)


def price_book():
	for name, category in data.EXTRA_RATE_CATEGORIES:
		if not frappe.db.exists("Rate Master Category", name):
			doc = frappe.new_doc("Rate Master Category")
			doc.category = name
			if doc.meta.has_field("rate_type"):
				doc.rate_type = category
			doc.insert(ignore_permissions=True)
	item_by_rate = {v[2]: k for k, v in data.ITEMS.items()}
	for code, (desc, category, rm_cat, uom, rate, previous) in data.RATES.items():
		if frappe.db.exists("Construction Rate Master", code):
			continue
		history = []
		if previous:
			history.append(
				{
					"rate": previous,
					"effective_from": day(150),
					"effective_to": day(46),
					"reason": "Initial",
					"changed_by": user("estimator"),
					"changed_on": now_datetime(),
				}
			)
			history.append(
				{
					"rate": rate,
					"effective_from": day(45),
					"reason": "Manual revision",
					"remarks": "Supplier price revision",
					"changed_by": user("estimator"),
					"changed_on": now_datetime(),
				}
			)
		doc = frappe.get_doc(
			{
				"doctype": "Construction Rate Master",
				"rate_code": code,
				"rate_name": desc,
				"category": category,
				"rate_master_category": rm_cat,
				"uom": uom,
				"current_rate": rate,
				"previous_rate": previous,
				"effective_date": day(45) if previous else day(150),
				"item_code": item_by_rate.get(code),
				"supply_method": "Purchase" if code in item_by_rate else None,
				"rate_history": history,
			}
		)
		doc.insert(ignore_permissions=True)
		_backdate_history(doc.name, bool(previous))
		stamp("Construction Rate Master", doc.name, "estimator", day(150))


def _backdate_history(code, has_history):
	"""The controller logs an 'Initial' row dated today; the demo price book started months ago."""
	auto = frappe.get_all(
		"Construction Rate History",
		filters={"parent": code, "effective_from": frappe.utils.today(), "reason": "Initial"},
		pluck="name",
	)
	for name in auto:
		if has_history:
			frappe.db.delete("Construction Rate History", name)
		else:
			frappe.db.set_value("Construction Rate History", name, "effective_from", day(150))


def assemblies():
	for code, (name, category, uom, comps) in data.ASSEMBLIES.items():
		if frappe.db.exists("Assembly", code):
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Assembly",
				"assembly_code": code,
				"assembly_name": name,
				"category": category,
				"uom": uom,
				"components": [
					{
						"resource": rc,
						"resource_name": data.RATES[rc][0],
						"coefficient": coeff,
						"uom": data.RATES[rc][3],
					}
					for rc, coeff in comps
				],
			}
		)
		doc.insert(ignore_permissions=True)
		stamp("Assembly", doc.name, "estimator", day(140))


def templates():
	for code, (name, rows) in data.TEMPLATES.items():
		if frappe.db.exists("Estimate Template", code):
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Estimate Template",
				"template_code": code,
				"template_name": name,
				"enabled": 1,
				"rows": [
					{
						"group_name": group,
						"line_type": line_type,
						"assembly": ref if line_type == "Assembly" else None,
						"resource": ref if line_type == "Resource" else None,
						"description": desc,
						"placeholder_qty": qty,
						"uom": uom,
						"cost_head": head,
					}
					for group, line_type, ref, desc, qty, uom, head in rows
				],
			}
		)
		doc.insert(ignore_permissions=True)
		stamp("Estimate Template", doc.name, "estimator", day(130))


def parties():
	for name, _kind in data.CUSTOMERS:
		if not frappe.db.exists("Customer", name):
			doc = frappe.get_doc(
				{
					"doctype": "Customer",
					"customer_name": name,
					"customer_type": "Company",
					"customer_group": "Commercial",
					"territory": "Qatar",
					"default_currency": "QAR",
				}
			).insert(ignore_permissions=True)
			stamp("Customer", doc.name, "accountant", day(220))
	for name, (group, _trade) in data.SUPPLIERS.items():
		if not frappe.db.exists("Supplier", name):
			doc = frappe.get_doc(
				{
					"doctype": "Supplier",
					"supplier_name": name,
					"supplier_group": group,
					"supplier_type": "Company",
					"country": "Qatar",
					"default_currency": "QAR",
				}
			).insert(ignore_permissions=True)
			stamp("Supplier", doc.name, "procurement", day(215))
	for name, trade in data.SUBCONTRACTORS.items():
		if not frappe.db.exists("Supplier", name):
			doc = frappe.get_doc(
				{
					"doctype": "Supplier",
					"supplier_name": name,
					"supplier_group": "Subcontractor",
					"supplier_type": "Subcontractor",
					"custom_trade": trade,
					"country": "Qatar",
					"default_currency": "QAR",
				}
			).insert(ignore_permissions=True)
			stamp("Supplier", doc.name, "qs", day(200))


def items():
	for code, (name, uom, rate_code, supplier) in data.ITEMS.items():
		if not frappe.db.exists("Item", code):
			doc = frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": code,
					"item_name": name,
					"item_group": "Materials",
					"stock_uom": uom,
					"is_stock_item": 1,
					"is_purchase_item": 1,
					"is_sales_item": 0,
					"valuation_rate": data.RATES[rate_code][4],
					"item_defaults": [{"company": data.COMPANY, "default_supplier": supplier}],
				}
			).insert(ignore_permissions=True)
			stamp("Item", doc.name, "procurement", day(210))


def workforce_masters():
	for trade in data.LABOUR_TRADES:
		ensure("Labour Trade", {"trade": trade})
	for name, (mtype, ownership, vendor, rate, unit) in data.MACHINES.items():
		ensure("Machinery Type", {"type_name": mtype})
		if not frappe.db.exists("Machinery", {"machinery_name": name}):
			doc = frappe.get_doc(
				{
					"doctype": "Machinery",
					"machinery_name": name,
					"machinery_type": frappe.db.get_value("Machinery Type", {"type_name": mtype}),
					"company": data.COMPANY,
					"ownership": ownership,
					"owner_vendor": vendor or data.COMPANY,
					"rate": rate,
					"rate_unit": "Hour" if unit == "Hours" else "Day",
					"status": "Active",
				}
			).insert(ignore_permissions=True)
			stamp("Machinery", doc.name, "pm", day(205))
	for i, (first, last, trade, wage, ot) in enumerate(data.WORKERS):
		if frappe.db.exists("Employee", {"first_name": first, "last_name": last, "is_labour": 1}):
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Employee",
				"first_name": first,
				"last_name": last,
				"gender": "Male",
				"date_of_birth": f"{1982 + i % 16}-{1 + i % 12:02d}-{1 + i % 27:02d}",
				"date_of_joining": add_days("2025-01-05", i * 9),
				"status": "Active",
				"company": data.COMPANY,
				"is_labour": 1,
				"custom_trade": trade,
				"custom_wage": wage,
				"custom_wage_for_overtime": ot,
			}
		).insert(ignore_permissions=True)
		stamp("Employee", doc.name, "hr", day(200))


def load():
	users()
	parties()
	items()
	price_book()
	assemblies()
	templates()
	workforce_masters()
	frappe.db.commit()  # nosemgrep - CLI demo loader
	print("  + masters")
