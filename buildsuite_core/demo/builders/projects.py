# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Projects and their plans: work packages, dated tasks with FS links, site progress,
stage plans, BOQs (with a revision from a change order), change orders and contracts."""

import frappe
from frappe.model.workflow import apply_workflow
from frappe.utils import add_days, date_diff, flt, getdate

from buildsuite_core.api import boq as boq_api
from buildsuite_core.demo import data
from buildsuite_core.demo.builders.common import as_user, day, project, stage, stamp, user

MARGIN = 12.0

# project key -> [work package names]
WORK_PACKAGES = {
	"tower": ["Enabling Works", "Substructure", "Superstructure", "MEP", "Finishes", "Facade"],
	"villas": ["Enabling Works", "Substructure", "Superstructure", "MEP", "Finishes", "External Works"],
	"fitout": ["Strip-out", "Partitions & Ceilings", "MEP", "Finishes & Joinery"],
	"school": ["Enabling Works", "Substructure", "Superstructure", "Finishes"],
}

# project key -> [(work package, subject, start day, duration days, FS predecessor index)]
TASKS = {
	"tower": [
		("Enabling Works", "Site mobilisation and hoarding", 0, 14, None),
		("Enabling Works", "Excavation and shoring to B2 level", 14, 35, 0),
		("Enabling Works", "Dewatering system installation", 14, 40, 0),
		("Substructure", "Blinding and raft waterproofing", 49, 14, 1),
		("Substructure", "Raft foundation pour (1,800 m3)", 63, 21, 3),
		("Substructure", "Basement walls and B2/B1 slabs", 84, 35, 4),
		("Superstructure", "Ground floor and podium slab", 119, 21, 5),
		("Superstructure", "Core walls L1-L6", 140, 35, 6),
		("Superstructure", "Slabs L1-L6", 140, 42, 6),
		("Superstructure", "Core walls L7-L12", 182, 35, 7),
		("Superstructure", "Slabs L7-L12", 189, 42, 8),
		("Superstructure", "Core walls and slabs L13-L18", 231, 70, 9),
		("Finishes", "Blockwork L1-L6", 196, 49, 8),
		("MEP", "First-fix MEP L1-L6", 203, 56, 8),
		("Finishes", "Internal plaster L1-L6", 252, 49, 12),
		("Facade", "Curtain wall and facade", 300, 120, 11),
		("Finishes", "Fit-out and finishes L1-L18", 330, 150, 14),
		("Enabling Works", "Testing, commissioning and handover", 500, 40, 16),
	],
	"villas": [
		("Enabling Works", "Site clearance and setting out", 0, 10, None),
		("Substructure", "Excavation, villas 1-24", 10, 25, 0),
		("Substructure", "Footings and ground beams, villas 1-12", 35, 30, 1),
		("Substructure", "Footings and ground beams, villas 13-24", 55, 30, 1),
		("Superstructure", "Ground floor columns and slab, villas 1-12", 65, 35, 2),
		("Superstructure", "First floor slab, villas 1-12", 100, 35, 4),
		("Superstructure", "Ground floor columns and slab, villas 13-24", 85, 35, 3),
		("Finishes", "Blockwork, villas 1-12", 112, 40, 4),
		("Superstructure", "First floor slab, villas 13-24", 125, 35, 6),
		("MEP", "MEP first fix, villas 1-24", 150, 90, 7),
		("Finishes", "Plaster, tiling and paint, villas 1-24", 220, 140, 9),
		("External Works", "External works and landscaping", 330, 70, 10),
		("External Works", "Snagging and handover", 400, 20, 11),
	],
	"fitout": [
		("Strip-out", "Strip-out and making good", 0, 12, None),
		("Partitions & Ceilings", "Gypsum partitions", 12, 25, 0),
		("MEP", "HVAC, lighting and fire alarm modifications", 15, 50, 0),
		("Partitions & Ceilings", "Suspended ceilings", 40, 25, 1),
		("Finishes & Joinery", "Raised floor and carpet tiles", 65, 20, 3),
		("Finishes & Joinery", "Joinery and glass partitions", 70, 30, 3),
		("MEP", "Testing and commissioning", 100, 15, 2),
		("Finishes & Joinery", "Snagging and handover", 115, 15, 6),
	],
	"school": [
		("Enabling Works", "Mobilisation and site set-up", 0, 14, None),
		("Substructure", "Excavation and piling", 14, 40, 0),
		("Substructure", "Foundations and ground slab", 54, 45, 1),
		("Superstructure", "RC frame G+2", 99, 90, 2),
		("Finishes", "Blockwork and finishes", 189, 120, 3),
		("Finishes", "Handover", 330, 30, 4),
	],
}

# project key -> [(stage name, [task indexes], final workflow state)]
STAGES = {
	"tower": [
		("Stage 1 - Substructure", [3, 4, 5], "Approved"),
		("Stage 2 - Superstructure L1-L12", [6, 7, 8, 9, 10], "Approved"),
		("Stage 3 - Superstructure L13-L18 and envelope", [11, 15], "Pending Approval"),
	],
	"villas": [
		("Phase A - Villas 1-12 structure", [2, 4, 5, 7], "Approved"),
		("Phase B - Villas 13-24 structure", [3, 6, 8], "Pending Approval"),
	],
	"fitout": [("Fit-out works, Level 5", [0, 1, 2, 3, 4, 5, 6, 7], "Approved")],
	"school": [("Enabling works and piling", [0, 1], "Draft")],
}

NARRATIVES = [
	"Work progressing to programme.",
	"Concrete pour completed; curing in progress.",
	"Inspection by consultant passed.",
	"Crew increased to recover the programme.",
	"Materials received on site and checked.",
	"Afternoon work restricted by summer working-hours rule.",
]


def _start(key):
	return day(data.PROJECTS[key]["start_offset"])


# --- projects -------------------------------------------------------------------------------
def _project(key, spec):
	name = project(key)
	if name:
		return name
	start = _start(key)
	end = add_days(start, spec["duration"])
	doc = frappe.get_doc(
		{
			"doctype": "Project",
			"project_name": spec["name"],
			"custom_project_id": spec["id"],
			"project_status": spec["status"],
			"status": "Completed" if spec["status"] == "Completed" else "Open",
			"company": data.COMPANY,
			"customer": spec["customer"],
			"project_category": spec["category"],
			"project_type": "External",
			"project_manager": user(spec["pm"]),
			"expected_start_date": start,
			"expected_end_date": end,
			"estimated_costing": round(spec["contract_value"] / (1 + MARGIN / 100), -3),
			"custom_seed_default_work_packages": 0,
			"custom_seed_default_stages": 0,
			"custom_seed_default_tasks": 0,
			"enable_retention": 1,
			"retention_percentage": 5 if key == "fitout" else 10,
			"retention_release_after_days": 365,
			"enable_advance_recovery": 1 if key == "tower" else 0,
			"advance_recovery_percentage": 10 if key == "tower" else 0,
			"notes": f"Site: {spec['location']}. Client: {spec['customer']}.",
		}
	)
	doc.insert(ignore_permissions=True)
	for member in spec["team"]:
		if not any(r.user == user(member) for r in doc.custom_team_members):
			doc.append("custom_team_members", {"user": user(member)})
	doc.save(ignore_permissions=True)
	stamp("Project", doc.name, "director", add_days(start, -21))
	return doc.name


def _progress_for(key, start_day, duration):
	if key == "fitout":
		return 100
	elapsed = data.PROJECTS[key]["start_offset"] - start_day
	if elapsed >= duration:
		return 100
	if elapsed <= 0:
		return 0
	return max(5, min(95, round(elapsed / duration * 100)))


def _plan(key, proj):
	start = _start(key)
	wps = {}
	for i, wp_name in enumerate(WORK_PACKAGES[key], start=1):
		rows = [t for t in TASKS[key] if t[0] == wp_name]
		wp_start = add_days(start, min(r[2] for r in rows))
		wp_end = add_days(start, max(r[2] + r[3] for r in rows))
		name = frappe.db.get_value("Work Package", {"project": proj, "work_package_name": wp_name})
		if not name:
			doc = frappe.get_doc(
				{
					"doctype": "Work Package",
					"project": proj,
					"work_package_name": wp_name,
					"code": f"WP-{i:02d}",
					"status": "Planned",
					"start_date": wp_start,
					"end_date": wp_end,
				}
			).insert(ignore_permissions=True)
			stamp("Work Package", doc.name, data.PROJECTS[key]["pm"], add_days(start, -14))
			name = doc.name
		wps[wp_name] = name

	tasks = []
	for wp_name, subject, s, dur, _pred in TASKS[key]:
		name = frappe.db.get_value("Task", {"project": proj, "subject": subject})
		if not name:
			doc = frappe.get_doc(
				{
					"doctype": "Task",
					"subject": subject,
					"project": proj,
					"work_package": wps[wp_name],
					"exp_start_date": add_days(start, s),
					"exp_end_date": add_days(start, s + dur - 1),
					"task_status": "Yet To Start",
					"task_weight": max(1, dur // 7),
					"is_milestone": 1 if "handover" in subject.lower() else 0,
					"priority": "High" if dur >= 40 else "Medium",
				}
			).insert(ignore_permissions=True)
			stamp("Task", doc.name, data.PROJECTS[key]["pm"], add_days(start, -10))
			name = doc.name
		tasks.append(name)

	for i, (_wp, _subject, _s, _dur, pred) in enumerate(TASKS[key]):
		if pred is None:
			continue
		doc = frappe.get_doc("Task", tasks[i])
		if not any(r.task == tasks[pred] for r in doc.depends_on):
			doc.append("depends_on", {"task": tasks[pred], "dependency_type": "FS", "lag_days": 0})
			doc.save(ignore_permissions=True)
	return wps, tasks


def _site_progress(key, tasks):
	"""Daily-report style progress entries, filed by the site engineer in task order."""
	spec = data.PROJECTS[key]
	engineer = next((m for m in spec["team"] if m.startswith("site")), spec["pm"])
	start = _start(key)
	for i, (_wp, subject, s, dur, _pred) in enumerate(TASKS[key]):
		target = _progress_for(key, s, dur)
		if not target or frappe.db.exists("Task Progress Entry", {"task": tasks[i]}):
			continue
		task_start = add_days(start, s)
		last = min(getdate(add_days(task_start, dur - 1)), getdate(day(1)))
		span = max(1, date_diff(last, task_start))
		steps = max(1, min(5, span // 7))
		for n in range(1, steps + 1):
			entry_date = add_days(task_start, round(span * n / steps))
			while getdate(entry_date).weekday() == 4:
				entry_date = add_days(entry_date, -1)
			value = round(target * n / steps) if n < steps else target
			blocked = key == "villas" and "Blockwork" in subject and n == steps
			doc = frappe.get_doc(
				{
					"doctype": "Task Progress Entry",
					"task": tasks[i],
					"progress_input_mode": "Percent",
					"cumulative_progress": value,
					"entry_date": entry_date,
					"narrative": NARRATIVES[(i + n) % len(NARRATIVES)],
					"skilled": 6 + (i * 3 + n) % 14,
					"unskilled": 10 + (i * 5 + n) % 22,
					"weather": "Hot" if getdate(entry_date).month in (6, 7, 8, 9) else "Clear",
					"blocker": 1 if blocked else 0,
					"blocker_detail": "200 mm block deliveries short by 4,000 nos; supplier promised by Sunday."
					if blocked
					else None,
				}
			).insert(ignore_permissions=True)
			stamp("Task Progress Entry", doc.name, engineer, entry_date)
		if target >= 100:
			frappe.db.set_value(
				"Task",
				tasks[i],
				{"act_start_date": task_start, "act_end_date": last},
				update_modified=False,
			)
		else:
			frappe.db.set_value("Task", tasks[i], "act_start_date", task_start, update_modified=False)

	for i, name in enumerate(tasks):
		pct = _progress_for(key, TASKS[key][i][2], TASKS[key][i][3])
		if 0 < pct < 100 and not frappe.db.exists("ToDo", {"reference_name": name, "status": "Open"}):
			from buildsuite_core.api.task_assignment import set_task_assignee

			with as_user(spec["pm"]):
				set_task_assignee(name, user(engineer))


def _stages(key, proj, tasks):
	spec = data.PROJECTS[key]
	for stage_name, idxs, state in STAGES[key]:
		if frappe.db.exists("Stage Planning", {"project": proj, "stage_name": stage_name}):
			continue
		rows = []
		for i in idxs:
			t = frappe.db.get_value("Task", tasks[i], ["exp_start_date", "exp_end_date"], as_dict=True)
			rows.append({"task": tasks[i], "planned_start": t.exp_start_date, "planned_end": t.exp_end_date})
		doc = frappe.get_doc(
			{
				"doctype": "Stage Planning",
				"project": proj,
				"stage_name": stage_name,
				"planned_start": min(r["planned_start"] for r in rows),
				"planned_end": max(r["planned_end"] for r in rows),
				"planned_task_count": len(rows),
				"description": f"{stage_name} for {spec['name']}.",
				"stage_planning_tasks": rows,
			}
		).insert(ignore_permissions=True)
		if state in ("Pending Approval", "Approved"):
			with as_user(spec["pm"]):
				apply_workflow(frappe.get_doc("Stage Planning", doc.name), "Submit for Approval")
		if state == "Approved":
			with as_user("director"):
				apply_workflow(frappe.get_doc("Stage Planning", doc.name), "Approve")
		stamp("Stage Planning", doc.name, spec["pm"], rows[0]["planned_start"])


# --- BOQs -----------------------------------------------------------------------------------
# project key -> [(group, code, description, assembly or None, qty, unit, manual rate, cost head)]
BOQ_LINES = {
	"villas": [
		(
			"Substructure",
			"A1",
			"Bituminous waterproofing to footings",
			"ASM-WPM-FDN",
			4320,
			"Square Meter",
			0,
			"Material",
		),
		(
			"Substructure",
			"A2",
			"Footings and ground beams C30/37",
			"ASM-C30-SLAB",
			2280,
			"Cubic Meter",
			0,
			"Material",
		),
		("Substructure", "A3", "Reinforcement to footings", "ASM-REBAR-T16", 190, "Tonne", 0, "Material"),
		(
			"Superstructure",
			"B1",
			"Columns and slabs C30/37",
			"ASM-C30-SLAB",
			3360,
			"Cubic Meter",
			0,
			"Material",
		),
		("Superstructure", "B2", "Reinforcement to frame", "ASM-REBAR-T16", 420, "Tonne", 0, "Material"),
		(
			"Superstructure",
			"B3",
			"Formwork to slabs and beams",
			"ASM-FORM-SLAB",
			26000,
			"Square Meter",
			0,
			"Material",
		),
		(
			"Finishes",
			"C1",
			"200 mm blockwork, external and internal",
			"ASM-BLK-200",
			21600,
			"Square Meter",
			0,
			"Material",
		),
		("Finishes", "C2", "Internal cement plaster", "ASM-PLASTER-15", 52000, "Square Meter", 0, "Material"),
		(
			"Finishes",
			"C3",
			"Porcelain floor tiling, supply and fix",
			None,
			9600,
			"Square Meter",
			95,
			"Material",
		),
	],
	"fitout": [
		(
			"Partitions & Ceilings",
			"A1",
			"Gypsum board partitions, 2 layers each side",
			None,
			2400,
			"Square Meter",
			145,
			"Material",
		),
		(
			"Partitions & Ceilings",
			"A2",
			"Suspended mineral-fibre ceiling",
			None,
			3100,
			"Square Meter",
			95,
			"Material",
		),
		(
			"Finishes & Joinery",
			"B1",
			"Raised access floor and carpet tiles",
			None,
			3100,
			"Square Meter",
			210,
			"Material",
		),
		(
			"Finishes & Joinery",
			"B2",
			"Frameless glass partitions and doors",
			None,
			420,
			"Square Meter",
			780,
			"Material",
		),
		("Finishes & Joinery", "B3", "Reception and pantry joinery", None, 1, "Nos", 265000, "Material"),
	],
	"school": [
		("Substructure", "A1", "Foundations C30/37", "ASM-C30-SLAB", 950, "Cubic Meter", 0, "Material"),
		("Substructure", "A2", "Reinforcement to foundations", "ASM-REBAR-T16", 95, "Tonne", 0, "Material"),
		("Superstructure", "B1", "RC frame concrete", "ASM-C30-SLAB", 2100, "Cubic Meter", 0, "Material"),
		("Superstructure", "B2", "Reinforcement to frame", "ASM-REBAR-T16", 260, "Tonne", 0, "Material"),
		("Finishes", "C1", "200 mm blockwork", "ASM-BLK-200", 7800, "Square Meter", 0, "Material"),
	],
}
# project key -> [(group, code, description, share of the remaining cost, cost head)]
BOQ_ALLOWANCES = {
	"tower": [
		(
			"Preliminaries and MEP",
			"P1",
			"Preliminaries, site establishment and supervision",
			0.22,
			"Preliminaries",
		),
		("Preliminaries and MEP", "P2", "MEP services (subcontract)", 0.38, "Subcontract"),
		("Preliminaries and MEP", "P3", "Curtain wall and facade (subcontract)", 0.22, "Subcontract"),
		("Preliminaries and MEP", "P4", "Finishes and fit-out to apartments", 0.18, "Material"),
	],
	"villas": [
		("Preliminaries and MEP", "P1", "Preliminaries and site establishment", 0.25, "Preliminaries"),
		("Preliminaries and MEP", "P2", "MEP services to 24 villas (subcontract)", 0.45, "Subcontract"),
		("Preliminaries and MEP", "P3", "External works, boundary walls and landscaping", 0.30, "Material"),
	],
	"fitout": [
		("MEP", "C1", "HVAC, lighting, fire alarm and data modifications", 0.75, "Subcontract"),
		("MEP", "C2", "Preliminaries and supervision", 0.25, "Preliminaries"),
	],
	"school": [
		("Preliminaries and MEP", "P1", "Preliminaries and site establishment", 0.3, "Preliminaries"),
		("Preliminaries and MEP", "P2", "MEP services (subcontract)", 0.7, "Subcontract"),
	],
}


def _group(boq, name):
	existing = frappe.db.get_value("BOQ Group", {"boq": boq, "group_name": name})
	if existing:
		return existing
	count = frappe.db.count("BOQ Group", {"boq": boq})
	return (
		frappe.get_doc(
			{
				"doctype": "BOQ Group",
				"boq": boq,
				"code": chr(ord("A") + count),
				"group_name": name,
				"idx_order": count + 1,
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def _item(boq, wps, group, code, desc, assembly, qty, unit, rate, head):
	item = frappe.get_doc(
		{
			"doctype": "BOQ Item",
			"boq": boq,
			"boq_group": _group(boq, group),
			"code": code,
			"description": desc,
			"unit": unit,
			"planned_qty": qty,
			"driving_qty": qty if assembly else None,
			"rate": rate if not assembly else 0,
			"quantity_source": "Assembly" if assembly else "Manual",
			"assembly": assembly,
			"work_package": wps.get(group),
			"cost_head": head,
		}
	).insert(ignore_permissions=True)
	if assembly:
		boq_api.explode_item(item.name)
	return item.name


def _boq(key, proj, wps):
	spec = data.PROJECTS[key]
	title = "Tender BOQ - Rev 1" if key != "school" else "Tender BOQ - Draft"
	name = frappe.db.get_value("BOQ", {"project": proj, "revision": 1})
	if name:
		return name
	start = _start(key)
	boq = frappe.get_doc(
		{
			"doctype": "BOQ",
			"project": proj,
			"company": data.COMPANY,
			"title": title,
			"revision": 1,
			"status": "Draft",
			"prepared_by": user("estimator"),
			"prepared_date": add_days(start, -45),
			"margin_rate": MARGIN,
			"tax_rate": 0,
		}
	).insert(ignore_permissions=True)
	if key == "tower":
		boq_api.import_template(boq.name, "TPL-RES-TOWER")
		for item in frappe.get_all("BOQ Item", {"boq": boq.name}, ["name", "boq_group"]):
			group = frappe.db.get_value("BOQ Group", item.boq_group, "group_name")
			if wps.get(group):
				frappe.db.set_value("BOQ Item", item.name, "work_package", wps[group], update_modified=False)
	for line in BOQ_LINES.get(key, []):
		_item(boq.name, wps, *line)
	boq_api.recompute_boq(boq.name)
	boq.reload()
	remaining = spec["contract_value"] / (1 + MARGIN / 100) - flt(boq.planned_amount)
	for group, code, desc, share, head in BOQ_ALLOWANCES[key]:
		_item(boq.name, wps, group, code, desc, None, 1, "Nos", round(remaining * share, -2), head)
	boq.reload()
	boq.save(ignore_permissions=True)
	stamp("BOQ", boq.name, "estimator", add_days(start, -45))
	if key != "school":
		with as_user("estimator"):
			boq_api.submit_boq(boq.name)
		with as_user("director"):
			boq_api.approve_boq(boq.name)
		frappe.db.set_value("BOQ", boq.name, "approved_date", add_days(start, -30), update_modified=False)
	return boq.name


def _contract(key, proj, boq):
	"""The signed contract: a submitted Sales Order raised from the approved BOQ."""
	from buildsuite_core.api.contract import boq_to_sales_order

	existing = frappe.db.get_value("Sales Order", {"project": proj, "docstatus": 1})
	if existing:
		return existing
	spec = data.PROJECTS[key]
	doc = frappe.get_doc("BOQ", boq)
	start = _start(key)
	# Lump-sum contract billed by percentage, so the unit must allow fractions.
	if not frappe.db.exists("UOM", "Lump Sum"):
		frappe.get_doc({"doctype": "UOM", "uom_name": "Lump Sum", "must_be_whole_number": 0}).insert(
			ignore_permissions=True
		)
	result = boq_to_sales_order(
		boq,
		frappe.as_json(
			{
				"transaction_date": add_days(start, -25),
				"delivery_date": add_days(start, spec["duration"]),
				"items": [
					{
						"item_code": "Main Contract Works",
						"uom": "Lump Sum",
						"description": f"Main contract works - {spec['name']}",
						"qty": 1,
						"rate": flt(doc.planned_amount) + flt(doc.margin_amount),
					}
				],
			}
		),
	)
	so = frappe.get_doc("Sales Order", result["sales_order"])
	so.po_no = f"{spec['id']}-LOA"
	so.po_date = add_days(start, -28)
	so.submit()
	stamp("Sales Order", so.name, "accountant", add_days(start, -25))
	return so.name


SCOS = [
	# (project, title, type, impact, recoverable, raised by, days ago, outcome, reason)
	(
		"tower",
		"Additional crystalline waterproofing to B2 retaining walls",
		"Site Condition",
		186500,
		1,
		"site",
		75,
		"Approved",
		"Groundwater found 0.8 m above the design level during excavation.",
	),
	(
		"tower",
		"Upgrade lobby flooring to imported Statuario marble",
		"Client Request",
		420000,
		1,
		"pm",
		40,
		"Rejected",
		"Client asked for a premium lobby finish.",
	),
	(
		"villas",
		"Quartz kitchen worktops in all 24 villas",
		"Client Request",
		312000,
		1,
		"pm2",
		12,
		"Pending Approval",
		"Buyer feedback on the show villa.",
	),
	(
		"fitout",
		"Additional glass meeting room on Level 5",
		"Client Request",
		48500,
		1,
		"pm",
		95,
		"Approved",
		"Tenant added a meeting room after the space plan was frozen.",
	),
]


def _change_orders():
	from buildsuite_core.api.sco import approve_sco, create_boq_revision, reject_sco

	for key, title, kind, impact, recoverable, raised_by, ago, outcome, reason in SCOS:
		proj = project(key)
		if frappe.db.exists("Scope Change Order", {"project": proj, "title": title}):
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Scope Change Order",
				"project": proj,
				"company": data.COMPANY,
				"title": title,
				"type": kind,
				"impact": impact,
				"recoverable": recoverable,
				"status": "Pending Approval",
				"reason": reason,
				"raised_by": user(raised_by),
				"raised_date": day(ago),
			}
		).insert(ignore_permissions=True)
		stamp("Scope Change Order", doc.name, raised_by, day(ago))
		if outcome == "Approved":
			with as_user("director"):
				approve_sco(doc.name)
			frappe.db.set_value(
				"Scope Change Order", doc.name, "approved_date", day(ago - 4), update_modified=False
			)
		elif outcome == "Rejected":
			with as_user("director"):
				reject_sco(doc.name, "Client to procure the marble directly through a nominated supplier.")
		if outcome == "Approved" and key == "tower":
			revision = create_boq_revision(doc.name)
			if isinstance(revision, dict):
				revision = revision.get("boq_revision") or revision.get("name")
			revision = revision or frappe.db.get_value("Scope Change Order", doc.name, "boq_revision")
			wps = {
				w.work_package_name: w.name
				for w in frappe.get_all("Work Package", {"project": proj}, ["name", "work_package_name"])
			}
			_item(
				revision,
				wps,
				"Substructure",
				"S1",
				"Crystalline waterproofing to B2 retaining walls (SCO)",
				None,
				3200,
				"Square Meter",
				round(impact / 3200 / (1 + MARGIN / 100), 2),
				"Material",
			)
			rev = frappe.get_doc("BOQ", revision)
			rev.save(ignore_permissions=True)
			stamp("BOQ", revision, "estimator", day(ago - 6))
			with as_user("estimator"):
				boq_api.submit_boq(revision)
			with as_user("director"):
				boq_api.approve_boq(revision)
			frappe.db.set_value("BOQ", revision, "approved_date", day(ago - 8), update_modified=False)


@stage("projects")
def build():
	for key, spec in data.PROJECTS.items():
		proj = _project(key, spec)
		wps, tasks = _plan(key, proj)
		_site_progress(key, tasks)
		_stages(key, proj, tasks)
		boq = _boq(key, proj, wps)
		if key != "school":
			_contract(key, proj, boq)
		frappe.db.set_value(
			"Project",
			proj,
			"percent_complete",
			round(spec["progress"] * 100, 1),
			update_modified=False,
		)
	_change_orders()


def load():
	build()
