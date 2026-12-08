# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Project finance: client advance, monthly progress invoices with retention, receipts,
a retention release on the finished fit-out, petty cash and site expenses."""

import frappe
from frappe.utils import add_days, flt, getdate

from buildsuite_core.demo import data
from buildsuite_core.demo.builders.common import (
	BANK,
	CASH,
	day,
	employee_for,
	project,
	stage,
	stamp,
	user,
	workday,
)

# project -> [(billing % of contract, invoice days ago, receipt: "full" / "half" / None)]
INVOICES = {
	"tower": [
		(4, 175, "full"),
		(6, 145, "full"),
		(8, 115, "full"),
		(10, 85, "full"),
		(10, 55, "full"),
		(9, 24, None),
	],
	"villas": [(8, 85, "full"), (10, 55, "full"), (9, 24, "half")],
	"fitout": [(30, 125, "full"), (30, 95, "full"), (30, 62, "full"), (10, 32, "full")],
}


def _receive(si, amount, date, ref):
	from buildsuite_core.api.invoice import record_receipt

	if getdate(date) >= getdate(day(0)):
		date = day(1)
	result = record_receipt(si, amount, date, "Wire Transfer", BANK, ref)
	stamp("Payment Entry", result["payment_entry"], "accountant", date)


@stage("billing")
def billing():
	from buildsuite_core.api.contract import sales_order_to_progress_invoice
	from buildsuite_core.api.invoice import record_advance

	tower = project("tower")
	customer = data.PROJECTS["tower"]["customer"]
	advance_date = add_days(frappe.db.get_value("Project", tower, "expected_start_date"), 7)
	advance = record_advance(
		customer,
		data.PROJECTS["tower"]["contract_value"] * 0.10,
		advance_date,
		BANK,
		"Wire Transfer",
		"ADV-LMR-001",
	)
	stamp("Payment Entry", advance["payment_entry"], "accountant", advance_date)

	for key, rows in INVOICES.items():
		proj = project(key)
		so = frappe.db.get_value("Sales Order", {"project": proj, "docstatus": 1})
		for n, (pct, ago, receipt) in enumerate(rows, start=1):
			posting = workday(ago)
			result = sales_order_to_progress_invoice(so, pct, posting)
			si = frappe.get_doc("Sales Invoice", result["sales_invoice"])
			si.due_date = add_days(posting, 30)
			si.set("payment_schedule", [])
			si.remarks = f"Interim payment certificate IPC-{n:02d}, {data.PROJECTS[key]['name']}"
			si.po_no = f"IPC-{n:02d}"
			si.po_date = posting
			si.save(ignore_permissions=True)
			si.submit()
			stamp("Sales Invoice", si.name, "accountant", posting)
			si.reload()
			due = flt(si.outstanding_amount)
			if receipt and due > 0.01:
				amount = due if receipt == "full" else round(due / 2, -2)
				_receive(si.name, amount, add_days(posting, 28), f"{data.PROJECTS[key]['id']}-IPC{n:02d}")


@stage("retention-release")
def retention_release():
	"""Half the fit-out retention is released on handover; the rest after the defects period."""
	from buildsuite_core.api.retention import create_retention_release

	proj = project("fitout")
	invoices = frappe.get_all(
		"Sales Invoice",
		{"project": proj, "docstatus": 1},
		["name", "retention_outstanding_amount"],
		order_by="posting_date",
	)
	if not invoices:
		frappe.throw("Load billing before the retention release: the fit-out has no invoices yet.")
	for i, inv in enumerate(invoices[:2], start=1):
		amount = round(flt(inv.retention_outstanding_amount) / 2, 2)
		if amount <= 0:
			continue
		release_date = day(20)
		result = create_retention_release(
			"Sales Invoice",
			inv.name,
			amount,
			release_date,
			"50% retention released on handover of Level 5 fit-out",
			1,
		)
		release = result["release"]["name"]
		stamp("Retention Release Entry", release, "accountant", release_date)
		outstanding = flt(frappe.db.get_value("Sales Invoice", inv.name, "outstanding_amount"))
		if i == 1 and outstanding > 0.01:
			_receive(inv.name, outstanding, day(8), "HVH-RET-01")


# (requested by, project, amount, purpose, days ago, disbursed)
PETTY_CASH = [
	("site", "tower", 3000, "Site float: drinking water, ice and small tools", 60, True),
	("site", "tower", 2500, "Site float: PPE replacement and first-aid stock", 30, True),
	("site2", "villas", 2000, "Site float: diesel top-up for generator and consumables", 45, True),
	("foreman", "villas", 1500, "Site float: binding wire and spare cutting discs", 20, True),
	("site", "tower", 1800, "Urgent hire of a plate compactor for one day", 3, False),
	("site2", "villas", 1200, "Labour transport for Friday concrete pour", 1, False),
]

# (holder, project, [(description, amount)], days ago)
EXPENSES = [
	("site", "tower", [("Drinking water and ice, 2 weeks", 640), ("Grinder discs and drill bits", 385)], 52),
	("site", "tower", [("Safety boots and gloves, 20 sets", 1150), ("First-aid kit refill", 210)], 24),
	("site2", "villas", [("Diesel for generator, 400 L", 820), ("Hand tools", 260)], 38),
	("foreman", "villas", [("Binding wire, 5 coils", 225), ("Cutting discs", 180)], 14),
	("site", "tower", [("Testing lab: cube tests, 12 samples", 960)], 6),
]


@stage("petty-cash")
def petty_cash():
	from buildsuite_core.utils import petty_cash as pc
	from buildsuite_core.utils.subcontract_billing import _ensure_account

	for who, key, amount, purpose, ago, disbursed in PETTY_CASH:
		date = workday(ago)
		req = frappe.get_doc(
			{
				"doctype": "Petty Cash Request",
				"project": project(key),
				"company": data.COMPANY,
				"requested_by": user(who),
				"request_date": date,
				"amount": amount,
				"purpose": purpose,
			}
		).insert(ignore_permissions=True)
		if disbursed:
			req.disburse(CASH)
			frappe.db.set_value(
				"Petty Cash Request",
				req.name,
				{"disbursed_by": user("accountant"), "disbursed_on": f"{add_days(date, 1)} 10:30:00"},
				update_modified=False,
			)
		stamp("Petty Cash Request", req.name, who, date)

	petty = pc.resolve_petty_cash_account(data.COMPANY)
	site_expenses = _ensure_account(data.COMPANY, "Site Expenses", "Expense", "Expense Account", "Expenses")
	for who, key, lines, ago in EXPENSES:
		date = workday(ago)
		employee = employee_for(who)
		doc = frappe.get_doc(
			{
				"doctype": "Expense Entry",
				"date": date,
				"company": data.COMPANY,
				"project": project(key),
				"employee": employee,
				"payment_account": petty,
				"paid_from": "Petty Cash",
				"expense_entry_table": [
					{
						"employee": employee,
						"payment_account": petty,
						"expense_account": site_expenses,
						"project": project(key),
						"amount": amount,
						"description": desc,
					}
					for desc, amount in lines
				],
			}
		).insert(ignore_permissions=True)
		doc.submit()
		stamp("Expense Entry", doc.name, who, date)


def load():
	billing()
	retention_release()
	petty_cash()
