# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Record checks for Learning Desk steps.

Each check answers: has this user done the thing since the lesson started? Records made
before the lesson began (demo data, earlier work) never count.
"""

import frappe


def _made(doctype, user, since, **filters):
	"""A record this user created since the lesson started."""
	return bool(
		frappe.get_all(doctype, filters={"owner": user, "creation": (">=", since), **filters}, limit=1)
	)


def _touched(doctype, user, since, **filters):
	"""A record this user created or last changed since the lesson started."""
	base = {"modified": (">=", since), **filters}
	return bool(
		frappe.get_all(
			doctype,
			filters=base,
			or_filters=[["owner", "=", user], ["modified_by", "=", user]],
			limit=1,
		)
	)


def _submitted(doctype, user, since, **filters):
	return _touched(doctype, user, since, docstatus=1, **filters)


def _child_rows(parent_doctype, child_doctype, user, since, minimum=1, **parent_filters):
	parents = frappe.get_all(
		parent_doctype,
		filters={"modified": (">=", since), **parent_filters},
		or_filters=[["owner", "=", user], ["modified_by", "=", user]],
		pluck="name",
	)
	if not parents:
		return False
	counts = frappe.get_all(
		child_doctype,
		filters={"parent": ("in", parents), "parenttype": parent_doctype},
		fields=["parent", "count(name) as n"],
		group_by="parent",
	)
	return any(row.n >= minimum for row in counts)


def _new_rows(child_doctype, parent_doctype, user, since):
	"""Child rows added since the lesson began, on a parent this user saved."""
	parents = frappe.get_all(
		child_doctype,
		filters={"parenttype": parent_doctype, "creation": (">=", since)},
		pluck="parent",
		distinct=True,
	)
	if not parents:
		return False
	return bool(
		frappe.get_all(
			parent_doctype,
			filters={"name": ("in", parents)},
			or_filters=[["owner", "=", user], ["modified_by", "=", user]],
			limit=1,
		)
	)


def _boq_item(user, since, **filters):
	return _made("BOQ Item", user, since, **filters)


def _supplier_bills(user, since, docstatus=None):
	linked = set(
		frappe.get_all(
			"Subcontractor Bill", filters={"purchase_invoice": ("is", "set")}, pluck="purchase_invoice"
		)
	)
	filters = {"owner": user, "creation": (">=", since)}
	if docstatus is not None:
		filters = {"docstatus": docstatus, "modified": (">=", since)}
	rows = frappe.get_all(
		"Purchase Invoice",
		filters=filters,
		or_filters=None if docstatus is None else [["owner", "=", user], ["modified_by", "=", user]],
		pluck="name",
	)
	return any(name not in linked for name in rows)


CHECKS = {
	# CRM
	"lead_created": lambda u, s: _made("Lead", u, s),
	"lead_note_added": lambda u, s: bool(
		frappe.get_all(
			"Comment",
			filters={
				"reference_doctype": "Lead",
				"comment_type": "Comment",
				"owner": u,
				"creation": (">=", s),
			},
			limit=1,
		)
	),
	"lead_qualified": lambda u, s: _touched("Lead", u, s, status="Interested"),
	"lead_assigned": lambda u, s: bool(
		frappe.get_all(
			"ToDo",
			filters={"assigned_by": u, "reference_type": "Lead", "creation": (">=", s)},
			limit=1,
		)
	),
	"lead_converted": lambda u, s: _made("Customer", u, s, lead_name=("is", "set")),
	"quotation_from_boq": lambda u, s: _made("Quotation", u, s, custom_buildsuite_boq=("is", "set")),
	# Estimation
	"rate_created": lambda u, s: _made("Construction Rate Master", u, s),
	"boq_created": lambda u, s: _made("BOQ", u, s),
	"boq_group_created": lambda u, s: _made("BOQ Group", u, s),
	"boq_item_priced": lambda u, s: _boq_item(u, s, planned_qty=(">", 0), rate=(">", 0)),
	"assembly_created": lambda u, s: _made("Assembly", u, s),
	"assembly_two_components": lambda u, s: _child_rows("Assembly", "Assembly Component", u, s, minimum=2),
	"boq_item_assembly": lambda u, s: _boq_item(u, s, quantity_source="Assembly"),
	"boq_submitted": lambda u, s: _touched("BOQ", u, s, status=("in", ["Submitted", "Approved"])),
	"boq_approved": lambda u, s: bool(
		frappe.get_all("BOQ", filters={"approved_by": u, "modified": (">=", s)}, limit=1)
	),
	"template_created": lambda u, s: _child_rows(
		"Estimate Template", "Estimate Template Row", u, s, owner=u, creation=(">=", s)
	),
	"boq_item_template": lambda u, s: _boq_item(u, s, quantity_source="Template"),
	# Site Execution
	"project_created": lambda u, s: _made("Project", u, s),
	"task_created": lambda u, s: _made("Task", u, s, project=("is", "set")),
	"task_second": lambda u, s: frappe.db.count(
		"Task", {"owner": u, "creation": (">=", s), "project": ("is", "set")}
	)
	>= 2,
	"progress_entry_created": lambda u, s: _made("Task Progress Entry", u, s),
	"wp_created": lambda u, s: _made("Work Package", u, s),
	"task_in_wp": lambda u, s: _touched("Task", u, s, work_package=("is", "set")),
	"team_member_added": lambda u, s: _new_rows("Project Team", "Project", u, s),
	"task_assigned": lambda u, s: bool(
		frappe.get_all(
			"ToDo",
			filters={"assigned_by": u, "reference_type": "Task", "creation": (">=", s)},
			limit=1,
		)
	),
	"stage_created": lambda u, s: _made("Stage Planning", u, s),
	"stage_has_task": lambda u, s: _child_rows("Stage Planning", "Stage Planning Task", u, s),
	"stage_dates": lambda u, s: _touched(
		"Stage Planning", u, s, planned_start=("is", "set"), planned_end=("is", "set")
	),
	"stage_submitted": lambda u, s: _touched(
		"Stage Planning", u, s, workflow_state=("in", ["Pending Approval", "Approved"])
	),
	"stage_approved": lambda u, s: _touched("Stage Planning", u, s, workflow_state="Approved"),
	"task_dependency": lambda u, s: _new_rows("Task Depends On", "Task", u, s),
	"sco_created": lambda u, s: _made("Scope Change Order", u, s),
	"sco_approved": lambda u, s: bool(
		frappe.get_all(
			"Scope Change Order",
			filters={"approved_by": u, "status": "Approved", "modified": (">=", s)},
			limit=1,
		)
	),
	"sco_revision": lambda u, s: _made("BOQ", u, s, source_sco=("is", "set")),
	# Procurement
	"mr_created": lambda u, s: _made("Material Request", u, s),
	"mr_submitted": lambda u, s: _submitted("Material Request", u, s),
	"po_created": lambda u, s: _made("Purchase Order", u, s),
	"po_submitted": lambda u, s: _submitted("Purchase Order", u, s),
	"pr_created": lambda u, s: _made("Purchase Receipt", u, s),
	"pr_submitted": lambda u, s: _submitted("Purchase Receipt", u, s),
	"issue_created": lambda u, s: _made("Stock Entry", u, s, purpose="Material Issue"),
	"issue_submitted": lambda u, s: _submitted("Stock Entry", u, s, purpose="Material Issue"),
	"bill_created": lambda u, s: _supplier_bills(u, s),
	"bill_submitted": lambda u, s: _supplier_bills(u, s, docstatus=1),
	# Subcontract
	"subcontractor_created": lambda u, s: _made("Supplier", u, s, supplier_type="Subcontractor"),
	"wo_created": lambda u, s: _made("Subcontractor Work Order", u, s),
	"wo_submitted": lambda u, s: _submitted("Subcontractor Work Order", u, s),
	"mb_created": lambda u, s: _made("Measurement Book", u, s),
	"mb_certified": lambda u, s: bool(
		frappe.get_all(
			"Measurement Book",
			filters={"certified_by": u, "status": "Certified", "modified": (">=", s)},
			limit=1,
		)
	),
	"sub_bill_submitted": lambda u, s: _submitted("Subcontractor Bill", u, s),
	# Workforce
	"field_employee_created": lambda u, s: _made("Employee", u, s, is_labour=1),
	"crew_created": lambda u, s: _made("Crew", u, s, members_count=(">=", 1)),
	"attendance_created": lambda u, s: _made("Field Attendance", u, s),
	"attendance_submitted": lambda u, s: _submitted("Field Attendance", u, s),
	"lcs_created": lambda u, s: _made("Labour Cost Sheet", u, s),
	"lcs_submitted": lambda u, s: _submitted("Labour Cost Sheet", u, s),
	# Equipment
	"machine_created": lambda u, s: _made("Machinery", u, s),
	"usage_created": lambda u, s: _made("Machinery Usage", u, s, project=("is", "set")),
	# Project Finance
	"petty_cash_requested": lambda u, s: _made("Petty Cash Request", u, s),
	"petty_cash_disbursed": lambda u, s: bool(
		frappe.get_all(
			"Petty Cash Request",
			filters={"status": "Disbursed", "modified": (">=", s)},
			or_filters=[["owner", "=", u], ["disbursed_by", "=", u], ["requested_by", "=", u]],
			limit=1,
		)
	),
	"expense_created": lambda u, s: _made("Expense Entry", u, s),
	"expense_submitted": lambda u, s: _submitted("Expense Entry", u, s),
	"invoice_created": lambda u, s: _made("Sales Invoice", u, s),
	"invoice_submitted": lambda u, s: _submitted("Sales Invoice", u, s),
	"receipt_recorded": lambda u, s: _submitted("Payment Entry", u, s, payment_type="Receive"),
}


def run(check_id, user, since):
	fn = CHECKS.get(check_id)
	if not fn:
		return False
	try:
		return bool(fn(user, since))
	except frappe.PermissionError:
		return False
