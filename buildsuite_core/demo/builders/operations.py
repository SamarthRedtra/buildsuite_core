# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Site operations: procurement to supplier bill, material consumption, subcontract work,
the field workforce with attendance and labour cost, and plant usage."""

import zlib

import frappe
from frappe.utils import add_days, flt, getdate

from buildsuite_core.demo import data
from buildsuite_core.demo.builders.common import BANK, day, project, stage, stamp, user, workday, workdays

# (project, [(item, qty)], MR days ago, outcome)
# outcome: paid / billed = received in full and billed; partial = 60% received, not billed;
# ordered = PO only; requested = submitted MR only; draft = MR not yet submitted
PURCHASES = [
	("tower", [("RMC-C30", 420)], 96, "paid"),
	("tower", [("REBAR-T16", 85)], 93, "paid"),
	("tower", [("REBAR-T12", 30), ("BW-ANN", 600)], 89, "paid"),
	("tower", [("PLY-18", 400)], 86, "paid"),
	("tower", [("RMC-C30", 380)], 70, "paid"),
	("tower", [("BLK-200", 45000), ("CEM-OPC-50", 900), ("SAND-WSH", 60)], 61, "billed"),
	("tower", [("REBAR-T16", 70)], 55, "billed"),
	("tower", [("RMC-C30", 410)], 42, "billed"),
	("tower", [("CBL-4C16", 2400)], 35, "partial"),
	("tower", [("RMC-C30", 360)], 21, "partial"),
	("tower", [("REBAR-T16", 60)], 10, "ordered"),
	("tower", [("BLK-200", 30000)], 4, "requested"),
	("villas", [("RMC-C30", 520)], 99, "paid"),
	("villas", [("REBAR-T16", 48)], 97, "paid"),
	("villas", [("CEM-OPC-50", 1500), ("SAND-WSH", 120)], 80, "paid"),
	("villas", [("BLK-200", 60000)], 50, "billed"),
	("villas", [("RMC-C30", 450)], 30, "billed"),
	("villas", [("TIL-POR-6060", 1200)], 14, "ordered"),
	("villas", [("BLK-200", 20000)], 3, "draft"),
	("fitout", [("TIL-POR-6060", 650)], 140, "paid"),
]

# item -> BOQ group the material is issued against
COST_GROUP = {
	"RMC-C30": "Superstructure",
	"RMC-C40": "Substructure",
	"REBAR-T16": "Superstructure",
	"REBAR-T12": "Superstructure",
	"BW-ANN": "Superstructure",
	"PLY-18": "Superstructure",
	"BLK-200": "Finishes",
	"CEM-OPC-50": "Finishes",
	"SAND-WSH": "Finishes",
	"CBL-4C16": "Preliminaries and MEP",
	"TIL-POR-6060": "Finishes",
}


def _rate(item):
	return data.RATES[data.ITEMS[item][2]][4]


def _store(proj):
	from buildsuite_core.utils.stock_entry import get_warehouse_from_project

	return get_warehouse_from_project(proj)


def _cost_code(proj, group_name):
	boq = frappe.db.get_value("BOQ", {"project": proj, "status": "Approved"})
	group = frappe.db.get_value("BOQ Group", {"boq": boq, "group_name": group_name}, "code") if boq else None
	if not group:
		return None
	return frappe.as_json({"type": "group", "group_code": group, "label": f"{group} · {group_name}"})


def _purchase(n, key, lines, ago, outcome):
	from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_receipt
	from erpnext.stock.doctype.material_request.material_request import make_purchase_order
	from erpnext.stock.doctype.purchase_receipt.purchase_receipt import make_purchase_invoice

	from buildsuite_core.api.supplier_bill import record_payment

	proj = project(key)
	store = _store(proj)
	mr_date = workday(ago)
	supplier = data.ITEMS[lines[0][0]][3]
	mr = frappe.get_doc(
		{
			"doctype": "Material Request",
			"material_request_type": "Purchase",
			"company": data.COMPANY,
			"project": proj,
			"transaction_date": mr_date,
			"schedule_date": add_days(mr_date, 7),
			"set_warehouse": store,
			"items": [
				{
					"item_code": item,
					"qty": qty,
					"uom": data.ITEMS[item][1],
					"schedule_date": add_days(mr_date, 7),
					"warehouse": store,
					"project": proj,
				}
				for item, qty in lines
			],
		}
	).insert(ignore_permissions=True)
	engineer = "site" if key in ("tower", "fitout") else "site2"
	if outcome != "draft":
		mr.submit()
	stamp("Material Request", mr.name, engineer, mr_date)
	if outcome in ("draft", "requested"):
		return

	po_date = add_days(mr_date, 2)
	po = make_purchase_order(mr.name)
	po.supplier = supplier
	po.transaction_date = po_date
	po.schedule_date = add_days(po_date, 5)
	po.project = proj
	for row in po.items:
		row.rate = _rate(row.item_code)
		row.schedule_date = po.schedule_date
		row.warehouse = store
		row.project = proj
	po.set_missing_values()
	po.calculate_taxes_and_totals()
	po.insert(ignore_permissions=True)
	po.submit()
	stamp("Purchase Order", po.name, "procurement", po_date)
	if outcome == "ordered":
		return

	pr_date = add_days(po_date, 4)
	pr = make_purchase_receipt(po.name)
	pr.posting_date = pr_date
	pr.set_posting_time = 1
	pr.project = proj
	if outcome == "partial":
		for row in pr.items:
			row.qty = round(flt(row.qty) * 0.6, 2)
			row.received_qty = row.qty
	pr.insert(ignore_permissions=True)
	pr.submit()
	stamp("Purchase Receipt", pr.name, "store", pr_date)
	if outcome == "partial":
		return

	bill_date = add_days(pr_date, 3)
	pi = make_purchase_invoice(pr.name)
	pi.posting_date = bill_date
	pi.set_posting_time = 1
	pi.bill_no = f"INV-{zlib.crc32(supplier.encode()) % 9000 + 1000}-{n:03d}"
	pi.bill_date = bill_date
	pi.due_date = add_days(bill_date, 45)
	# Material bills carry no contract retention (that belongs to subcontract bills).
	pi.project = None
	pi.enable_retention = 0
	pi.retention_percentage = 0
	pi.set("payment_schedule", [])
	pi.insert(ignore_permissions=True)
	pi.submit()
	stamp("Purchase Invoice", pi.name, "accountant", bill_date)
	if outcome == "paid":
		pay_date = add_days(bill_date, 30)
		result = record_payment(
			pi.name, pi.outstanding_amount, pay_date, "Wire Transfer", BANK, f"TT-{n:04d}"
		)
		stamp("Payment Entry", result["payment_entry"], "accountant", pay_date)


@stage("procurement")
def procurement():
	for n, (key, lines, ago, outcome) in enumerate(PURCHASES, start=1):
		_purchase(n, key, lines, ago, outcome)


@stage("consumption")
def consumption():
	"""Issue most of what each store received, a few days after receipt, by cost code."""
	from buildsuite_core.api.material_consumption import save_material_consumption

	for key in ("tower", "villas", "fitout"):
		proj = project(key)
		receipts = frappe.db.sql(
			"""select pri.item_code, pri.qty, pr.posting_date
			from `tabPurchase Receipt Item` pri join `tabPurchase Receipt` pr on pr.name = pri.parent
			where pr.project = %s and pr.docstatus = 1 order by pr.posting_date""",
			proj,
			as_dict=True,
		)
		for i, row in enumerate(receipts):
			share = 0.92 if (getdate(day(1)) - getdate(row.posting_date)).days > 30 else 0.55
			issue_date = add_days(row.posting_date, 3 + i % 4)
			if getdate(issue_date) >= getdate(day(0)):
				issue_date = day(1)
			result = save_material_consumption(
				project=proj,
				items=frappe.as_json([{"item_code": row.item_code, "qty": round(flt(row.qty) * share, 2)}]),
				cost_code=_cost_code(proj, COST_GROUP[row.item_code]),
				posting_date=issue_date,
			)
			doc = frappe.get_doc("Stock Entry", result["name"])
			doc.submit()
			stamp("Stock Entry", doc.name, "store", issue_date)


# --- subcontract ----------------------------------------------------------------------------
# (subcontractor, project, BOQ group, BOQ item, WO days ago, retention %, [(scope, uom, qty, rate)],
#  [(MB days ago, [(line index, qty)])], number of bills paid)
SUBCONTRACTS = [
	(
		"Shield Waterproofing Services WLL",
		"tower",
		"Substructure",
		None,
		160,
		5,
		[
			("Bituminous membrane to raft and basement walls", "Square Meter", 2400, 42.0),
			("Protection board and screed to membrane", "Square Meter", 2400, 18.5),
		],
		[(140, [(0, 1450), (1, 1200)]), (118, [(0, 950), (1, 1200)])],
		2,
	),
	(
		"Orbit MEP Contracting WLL",
		"tower",
		"Preliminaries and MEP",
		"P2",
		70,
		10,
		[
			("First-fix electrical conduits and boxes, L1-L12", "Nos", 12, 46500.0),
			("Plumbing and drainage first fix, L1-L12", "Nos", 12, 38800.0),
			("Chilled-water risers and sleeves", "Meter", 640, 285.0),
		],
		[(40, [(0, 3), (1, 2), (2, 160)]), (12, [(0, 3), (1, 3), (2, 120)])],
		1,
	),
	(
		"Finecoat Interiors & Finishes WLL",
		"fitout",
		"Finishes & Joinery",
		None,
		120,
		5,
		[
			("Paint to gypsum partitions, 3 coats", "Square Meter", 4800, 14.5),
			("Glass film manifestation and signage", "Nos", 1, 18500.0),
		],
		[(75, [(0, 2600)]), (40, [(0, 2200), (1, 1)])],
		2,
	),
]


def _subcontract(sub, key, group_name, item_code, ago, retention, lines, books, paid):
	from buildsuite_core.api.subcontract import certify_measurement_book, save_measurement_book
	from buildsuite_core.api.subcontractor_bill import save_bill, submit_bill
	from buildsuite_core.api.supplier_bill import record_payment

	proj = project(key)
	boq = frappe.db.get_value("BOQ", {"project": proj, "status": "Approved"})
	group = frappe.db.get_value("BOQ Group", {"boq": boq, "group_name": group_name}, "code")
	cost = {"cost_code_type": "Item" if item_code else "Group", "cost_code_group": group}
	if item_code:
		cost["cost_code_item"] = item_code
	cost["cost_code_label"] = f"{group}{' / ' + item_code if item_code else ''} · {group_name}"
	wo = frappe.get_doc(
		{
			"doctype": "Subcontractor Work Order",
			"subcontractor": sub,
			"project": proj,
			"date": day(ago),
			"retention_percent": retention,
			"lines": [{"scope": s, "uom": u, "qty": q, "rate": r, **cost} for s, u, q, r in lines],
		}
	).insert(ignore_permissions=True)
	wo.submit()
	stamp("Subcontractor Work Order", wo.name, "qs", day(ago))
	measurer = "site" if key == "tower" else "site2"
	for ra_no, (mb_ago, entries) in enumerate(books, start=1):
		mb = save_measurement_book(
			work_order=wo.name,
			project=proj,
			date=workday(mb_ago),
			measured_by=user(measurer),
			remarks=f"RA-{ra_no:02d} joint measurement with the subcontractor",
			entries=frappe.as_json(
				[
					{
						"description": lines[idx][0],
						"work_order_line": wo.lines[idx].name,
						"uom": lines[idx][1],
						"quantity": qty,
						**cost,
					}
					for idx, qty in entries
				]
			),
		)
		certify_measurement_book(mb["name"])
		stamp("Measurement Book", mb["name"], measurer, workday(mb_ago))
		bill_date = workday(mb_ago - 3)
		bill = save_bill(
			frappe.as_json(
				{
					"is_direct": 0,
					"work_order": wo.name,
					"date": bill_date,
					"supplier_invoice_no": f"{sub.split()[0].upper()}-RA-{ra_no:02d}",
					"supplier_invoice_date": bill_date,
					"retention_percent": retention,
					"advance_recovery_percent": 0,
				}
			)
		)
		submit_bill(bill["name"])
		stamp("Subcontractor Bill", bill["name"], "qs", bill_date)
		pi = frappe.db.get_value("Subcontractor Bill", bill["name"], "purchase_invoice")
		if pi and ra_no <= paid:
			outstanding = flt(frappe.db.get_value("Purchase Invoice", pi, "outstanding_amount"))
			if outstanding > 0.01:
				pay_date = add_days(bill_date, 21)
				if getdate(pay_date) >= getdate(day(0)):
					pay_date = day(1)
				result = record_payment(
					pi, outstanding, pay_date, "Wire Transfer", BANK, f"SUB-{wo.name[-5:]}-{ra_no}"
				)
				stamp("Payment Entry", result["payment_entry"], "accountant", pay_date)


@stage("subcontract")
def subcontract():
	for spec in SUBCONTRACTS:
		_subcontract(*spec)


# --- workforce ------------------------------------------------------------------------------
def _worker(i):
	first, last = data.WORKERS[i][0], data.WORKERS[i][1]
	return frappe.db.get_value("Employee", {"first_name": first, "last_name": last, "is_labour": 1})


def _crew_project(name):
	return "villas" if "Villa" in name else "tower"


@stage("workforce")
def workforce():
	from buildsuite_core.api.field_attendance import save_field_attendance

	roster = {"tower": set(), "villas": set()}
	for crew, (leader, trade, members) in data.CREWS.items():
		roster[_crew_project(crew)].update([*members, leader])
		if not frappe.db.exists("Crew", {"crew_name": crew}):
			doc = frappe.get_doc(
				{
					"doctype": "Crew",
					"crew_name": crew,
					"trade": trade,
					"crew_leader": _worker(leader),
					"company": data.COMPANY,
					"members": [{"field_employee": _worker(m)} for m in members],
				}
			).insert(ignore_permissions=True)
			stamp("Crew", doc.name, "foreman", day(60))
	assigned = roster["tower"] | roster["villas"]
	roster["villas"].update(i for i in range(len(data.WORKERS)) if i not in assigned)

	for key, idxs in roster.items():
		proj = project(key)
		for i in idxs:
			emp = frappe.get_doc("Employee", _worker(i))
			if not any(r.project == proj for r in emp.custom_project_assigned):
				emp.append("custom_project_assigned", {"project": proj})
				emp.save(ignore_permissions=True)

	for d_i, date in enumerate(workdays(30)):
		for key, idxs in roster.items():
			proj = project(key)
			pour_day = key == "tower" and d_i % 5 == 2
			rows = []
			for i in sorted(idxs):
				seed = (i * 7 + d_i * 3) % 23
				status = "Absent" if seed == 0 else "Half Day" if seed == 1 else "Present"
				rows.append(
					{
						"employee": _worker(i),
						"status": status,
						"overtime_hours": 3
						if pour_day and status == "Present"
						else (2 if seed in (5, 9) else 0),
					}
				)
			sheet = save_field_attendance(
				project=proj,
				date=date,
				status="Present",
				overtime_hours=3 if pour_day else 0,
				comments="Concrete pour; crew stayed back to finish." if pour_day else None,
				employee_list=frappe.as_json(rows),
			)
			frappe.get_doc("Field Attendance", sheet["name"]).submit()
			stamp("Field Attendance", sheet["name"], "foreman", date)


@stage("labour-cost")
def labour_cost():
	from buildsuite_core.utils.subcontract_billing import _ensure_account

	expense = _ensure_account(data.COMPANY, "Site Labour Cost", "Expense", "Expense Account", "Expenses")
	accrual = _ensure_account(data.COMPANY, "Site Wages Payable", "Liability", "", "Current Liabilities")
	from_date, to_date = workdays(30)[0], day(16)
	doc = frappe.get_doc(
		{
			"doctype": "Labour Cost Sheet",
			"project": project("tower"),
			"company": data.COMPANY,
			"from_date": from_date,
			"to_date": to_date,
			"posting_date": day(15),
			"expense_account": expense,
			"credit_account": accrual,
		}
	).insert(ignore_permissions=True)
	doc.submit()
	stamp("Labour Cost Sheet", doc.name, "accountant", day(15))


# --- plant ----------------------------------------------------------------------------------
# machine -> (project, unit, quantity, fuel per day, every nth workday, task subject)
PLANT_RECENT = {
	"TC-01 Tower Crane Liebherr 150 EC-B": ("tower", "Days", 1, 0, 1, "Core walls L7-L12"),
	"FL-05 Telehandler JCB 540-170": ("tower", "Days", 1, 85, 1, "Blockwork L1-L6"),
	"BP-03 Concrete Boom Pump 36 m": ("tower", "Hours", 6, 0, 5, "Slabs L7-L12"),
	"DG-06 Diesel Generator 250 kVA": ("villas", "Days", 1, 140, 1, "First floor slab, villas 1-12"),
	"TM-04 Transit Mixer 9 m3": ("villas", "Days", 1, 110, 2, "First floor slab, villas 1-12"),
}
# machine -> (project, unit, from days ago, to days ago, quantity, fuel, task subject)
PLANT_EARLIER = {
	"EX-02 Excavator CAT 320": ("villas", "Days", 110, 86, 1, 260, "Excavation, villas 1-24"),
	"RL-07 Vibratory Roller 10 t": ("villas", "Days", 100, 88, 1, 120, "Excavation, villas 1-24"),
	"WP-08 Dewatering Pump 4 in": ("tower", "Days", 120, 92, 1, 35, "Basement walls and B2/B1 slabs"),
}


def _use(machine, key, unit, qty, fuel, subject, date):
	proj = project(key)
	machine_name = frappe.db.get_value("Machinery", {"machinery_name": machine})
	doc = frappe.get_doc(
		{
			"doctype": "Machinery Usage",
			"machine": machine_name,
			"project": proj,
			"task": frappe.db.get_value("Task", {"project": proj, "subject": subject}),
			"date": date,
			"quantity": qty,
			"unit": unit,
			"fuel_cost": fuel,
		}
	).insert(ignore_permissions=True)
	stamp("Machinery Usage", doc.name, "site" if key == "tower" else "site2", date)


@stage("plant")
def plant():
	for i, date in enumerate(workdays(30)):
		for machine, (key, unit, qty, fuel, every, subject) in PLANT_RECENT.items():
			if i % every == 0:
				_use(machine, key, unit, qty, fuel, subject, date)
	for machine, (key, unit, start, end, qty, fuel, subject) in PLANT_EARLIER.items():
		for date in workdays(start, end):
			_use(machine, key, unit, qty, fuel, subject, date)


def load():
	procurement()
	consumption()
	subcontract()
	workforce()
	labour_cost()
	plant()
