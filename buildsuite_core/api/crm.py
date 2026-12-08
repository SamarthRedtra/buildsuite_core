# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""CRM: the pipeline that precedes estimation — Lead → (qualify / notes / assign / mark lost)
→ convert to Customer (+ optional Project) → the Project's BOQ estimate → a Quotation built
from the priced BOQ → Sales Order.

Leads, Opportunities and Quotations are native ERPNext documents; this module is the thin,
permission-aware surface the BuildSuite SPA talks to (mirroring api/customers.py and
api/subcontract.py). Nothing here invents a parallel CRM — it drives the standard selling
cycle so the rest of BuildSuite (Customer, Project, BOQ, Sales Order) links to it natively.
"""

import frappe
from frappe import _
from frappe.utils import flt, nowdate

from buildsuite_core.utils.party import primary_contact, upsert_primary_contact

# Friendly BuildSuite pipeline stages ↔ ERPNext Lead.status. The SPA speaks the left column;
# ERPNext stores the right. "Lost" is modelled as Do Not Contact + a reason (ERPNext Lead has
# no native lost status), so it drops out of the open pipeline.
STAGE_TO_STATUS = {
	"New": "Open",
	"Contacted": "Replied",
	"Qualified": "Interested",
	"Converted": "Converted",
	"Lost": "Do Not Contact",
}
STATUS_TO_STAGE = {
	"Lead": "New",
	"Open": "New",
	"Replied": "Contacted",
	"Opportunity": "Qualified",
	"Interested": "Qualified",
	"Quotation": "Qualified",
	"Converted": "Converted",
	"Lost Quotation": "Lost",
	"Do Not Contact": "Lost",
}
OPEN_STAGES = ("New", "Contacted", "Qualified")
LEAD_TYPES = ("Client", "Channel Partner", "Consultant")


def _require(ptype, doctype="Lead"):
	if not frappe.has_permission(doctype, ptype):
		frappe.throw(
			_("You are not permitted to {0} {1}.").format(ptype, doctype), frappe.PermissionError
		)


def _stage(lead):
	if lead.get("custom_lost_reason") and lead.get("status") in ("Do Not Contact", "Lost Quotation"):
		return "Lost"
	return STATUS_TO_STAGE.get(lead.get("status"), "New")


def _lead_row(lead):
	return {
		"id": lead.get("name"),
		"organization": lead.get("company_name") or lead.get("lead_name") or lead.get("name"),
		"person": lead.get("lead_name") or "",
		"email": lead.get("email_id") or "",
		"phone": lead.get("mobile_no") or lead.get("phone") or "",
		"source": lead.get("utm_source") or "",
		"type": lead.get("type") or "",
		"territory": lead.get("territory") or "",
		"stage": _stage(lead),
		"status": lead.get("status"),
		"owner": lead.get("lead_owner") or lead.get("owner") or "",
		"lostReason": lead.get("custom_lost_reason") or "",
		"customer": _converted_customer(lead.get("name")),
		"created": str(lead.get("creation"))[:10] if lead.get("creation") else "",
	}


def _converted_customer(lead):
	return frappe.db.get_value("Customer", {"lead_name": lead}, "name")


_LEAD_FIELDS = [
	"name", "lead_name", "company_name", "email_id", "mobile_no", "phone", "utm_source",
	"type", "territory", "status", "lead_owner", "owner", "custom_lost_reason", "creation",
]


def _read_lead(name):
	"""One lead's fields as a plain _dict — for returning a fresh row after a db.set_value write
	(avoids re-loading the whole Document and its timestamp check)."""
	return frappe._dict(frappe.db.get_value("Lead", name, _LEAD_FIELDS, as_dict=True))


def _log(lead, content, comment_type="Info"):
	frappe.get_doc(
		{"doctype": "Comment", "comment_type": comment_type, "reference_doctype": "Lead",
		 "reference_name": lead, "content": content}
	).insert(ignore_permissions=True)


def _ensure_source(source):
	"""Lead.source is a Link to UTM Source in this ERPNext; create the named source on demand so
	a free-typed source ('Referral', 'Website', …) just works. Returns the UTM Source name or None."""
	source = (source or "").strip()
	if not source:
		return None
	if not frappe.db.exists("UTM Source", source):
		frappe.get_doc({"doctype": "UTM Source", "name": source}).insert(ignore_permissions=True)
	return source


@frappe.whitelist()
def list_leads(stage: str | None = None, mine: int | None = 0, search: str | None = None):
	"""Open pipeline by default, newest first. `stage` filters to one stage, `mine` to the
	session user's leads, `search` matches organization / person / email."""
	_require("read")
	filters = {}
	if frappe.utils.cint(mine):
		filters["lead_owner"] = frappe.session.user
	leads = frappe.get_all(
		"Lead",
		filters=filters,
		fields=[
			"name", "lead_name", "company_name", "email_id", "mobile_no", "phone", "utm_source",
			"type", "territory", "status", "lead_owner", "owner", "custom_lost_reason", "creation",
		],
		order_by="modified desc",
		limit_page_length=0,
	)
	rows = [_lead_row(frappe._dict(d)) for d in leads]
	if stage:
		rows = [r for r in rows if r["stage"] == stage]
	if search:
		q = search.strip().lower()
		rows = [r for r in rows if q in f"{r['organization']} {r['person']} {r['email']}".lower()]
	return rows


@frappe.whitelist()
def pipeline_summary():
	"""Counts per stage for the CRM landing — the simple funnel."""
	_require("read")
	counts = {s: 0 for s in list(STAGE_TO_STATUS)}
	for lead in frappe.get_all(
		"Lead", fields=["status", "custom_lost_reason"], limit_page_length=0
	):
		counts[_stage(frappe._dict(lead))] = counts.get(_stage(frappe._dict(lead)), 0) + 1
	open_count = sum(counts[s] for s in OPEN_STAGES)
	return {"counts": counts, "open": open_count, "stages": list(STAGE_TO_STATUS)}


@frappe.whitelist()
def get_lead(name: str):
	"""A lead with its activity timeline (comments + logged activities) and convert target."""
	_require("read")
	lead = frappe.get_doc("Lead", name)
	lead.check_permission("read")
	row = _lead_row(lead)
	row["marketSegment"] = lead.get("market_segment") or ""
	row["timeline"] = _timeline(name)
	row["project"] = frappe.db.get_value("Project", {"customer": row["customer"]}, "name") if row["customer"] else None
	return row


def _timeline(lead):
	"""Comments (notes/activities) logged against the lead, newest first."""
	rows = frappe.get_all(
		"Comment",
		filters={"reference_doctype": "Lead", "reference_name": lead, "comment_type": ("in", ("Comment", "Info"))},
		fields=["content", "comment_email", "comment_by", "creation", "comment_type"],
		order_by="creation desc",
		limit_page_length=50,
	)
	return [
		{
			"text": frappe.utils.strip_html(r.content or ""),
			"by": r.comment_by or r.comment_email or "",
			"on": str(r.creation),
			"type": r.comment_type,
		}
		for r in rows
	]


@frappe.whitelist()
def create_lead(
	organization: str,
	person: str | None = None,
	email: str | None = None,
	phone: str | None = None,
	source: str | None = None,
	lead_type: str = "Client",
	territory: str | None = None,
	notes: str | None = None,
):
	"""Create a Lead. `organization` is the prospect company; `person` the contact."""
	_require("create")
	organization = (organization or "").strip()
	if not organization:
		frappe.throw(_("Organization name is required."))
	doc = frappe.new_doc("Lead")
	doc.company_name = organization
	doc.lead_name = (person or "").strip() or organization
	doc.email_id = (email or "").strip() or None
	doc.mobile_no = (phone or "").strip() or None
	doc.utm_source = _ensure_source(source)
	doc.type = lead_type if lead_type in LEAD_TYPES else "Client"
	doc.territory = territory or None
	doc.status = "Open"
	doc.insert()
	# `notes` on Lead is a child table; an opening note goes on the comment timeline instead.
	if (notes or "").strip():
		frappe.get_doc(
			{"doctype": "Comment", "comment_type": "Comment", "reference_doctype": "Lead",
			 "reference_name": doc.name, "content": notes.strip()}
		).insert(ignore_permissions=True)
	return {"name": doc.name, **_lead_row(doc)}


@frappe.whitelist()
def update_lead(name: str, **fields):
	"""Edit a lead's organization / person / contact / source / territory."""
	_require("write")
	doc = frappe.get_doc("Lead", name)
	mapping = {
		"organization": "company_name",
		"person": "lead_name",
		"email": "email_id",
		"phone": "mobile_no",
		"territory": "territory",
	}
	for key, target in mapping.items():
		if key in fields and fields[key] is not None:
			doc.set(target, (str(fields[key]).strip() or None))
	if "source" in fields:
		doc.utm_source = _ensure_source(fields["source"])
	if fields.get("lead_type") in LEAD_TYPES:
		doc.type = fields["lead_type"]
	doc.save()
	return _lead_row(doc)


@frappe.whitelist()
def set_stage(name: str, stage: str):
	"""Qualify / move a lead along the pipeline. 'Converted' goes through convert_lead;
	'Lost' through mark_lost — use this for New / Contacted / Qualified."""
	_require("write")
	if stage not in STAGE_TO_STATUS:
		frappe.throw(_("Unknown stage {0}").format(stage))
	if stage == "Converted":
		frappe.throw(_("Use Convert to Customer to move a lead to Converted."))
	if stage == "Lost":
		frappe.throw(_("Use Mark as Lost to close a lead."))
	if not frappe.db.exists("Lead", name):
		frappe.throw(_("Lead {0} not found").format(name))
	frappe.db.set_value("Lead", name, {"status": STAGE_TO_STATUS[stage], "custom_lost_reason": None})
	_log(name, _("Stage changed to {0}").format(stage))
	return _lead_row(_read_lead(name))


@frappe.whitelist()
def add_note(name: str, note: str, activity_type: str | None = None):
	"""Log a note / call / meeting against the lead's timeline."""
	_require("write")
	note = (note or "").strip()
	if not note:
		frappe.throw(_("Note cannot be empty."))
	if not frappe.db.exists("Lead", name):
		frappe.throw(_("Lead {0} not found").format(name))
	prefix = f"[{activity_type}] " if activity_type else ""
	_log(name, prefix + note, comment_type="Comment")
	return {"timeline": _timeline(name)}


@frappe.whitelist()
def assign_lead(name: str, user: str):
	"""Set the lead owner (salesperson / estimator) and raise a standard assignment ToDo."""
	_require("write")
	if not frappe.db.exists("User", user):
		frappe.throw(_("Unknown user {0}").format(user))
	if not frappe.db.exists("Lead", name):
		frappe.throw(_("Lead {0} not found").format(name))
	frappe.db.set_value("Lead", name, "lead_owner", user)
	from frappe.desk.form.assign_to import add as assign_add

	try:
		assign_add({"assign_to": [user], "doctype": "Lead", "name": name})
	except frappe.ValidationError:
		pass  # already assigned — the owner field is the source of truth
	_log(name, _("Assigned to {0}").format(user))
	return _lead_row(_read_lead(name))


@frappe.whitelist()
def mark_lost(name: str, reason: str | None = None):
	"""Close a lead as Lost with a reason (kept for pipeline reporting)."""
	_require("write")
	if not frappe.db.exists("Lead", name):
		frappe.throw(_("Lead {0} not found").format(name))
	if _converted_customer(name):
		frappe.throw(_("This lead is already converted to a customer."))
	reason = (reason or "").strip() or _("No reason given")
	frappe.db.set_value("Lead", name, {"status": "Do Not Contact", "custom_lost_reason": reason})
	_log(name, _("Marked Lost: {0}").format(reason))
	return _lead_row(_read_lead(name))


@frappe.whitelist()
def convert_lead(name: str, create_project: int | None = 1, project_name: str | None = None, project_category: str | None = None):
	"""Convert a Lead to a Customer (ERPNext make_customer, which back-links lead_name on the
	Customer), carry the contact over, optionally open a Project to estimate against, and set
	the lead Converted. Idempotent: a lead already linked to a Customer returns it."""
	_require("write")
	if not frappe.has_permission("Customer", "create"):
		frappe.throw(_("You are not permitted to create a customer."), frappe.PermissionError)
	existing = _converted_customer(name)
	if existing:
		project = frappe.db.get_value("Project", {"customer": existing}, "name")
		return {"customer": existing, "project": project, "already_converted": True}

	from erpnext.crm.doctype.lead.lead import make_customer

	lead = frappe.get_doc("Lead", name)
	customer = make_customer(name)
	customer.customer_type = "Company" if lead.company_name else "Individual"
	if not customer.customer_group:
		customer.customer_group = frappe.db.get_default("customer_group") or frappe.db.get_value(
			"Customer Group", {"is_group": 0}, "name"
		)
	if not customer.territory:
		customer.territory = lead.territory or frappe.db.get_default("territory") or frappe.db.get_value(
			"Territory", {"is_group": 0}, "name"
		)
	customer.flags.ignore_permissions = True
	customer.insert()
	# Carry the lead's contact person / phone / email onto the new customer.
	if lead.lead_name or lead.email_id or lead.mobile_no:
		upsert_primary_contact(
			"Customer", customer.name, customer.customer_name, lead.lead_name, lead.mobile_no or lead.phone, lead.email_id
		)

	project = None
	if frappe.utils.cint(create_project if create_project is not None else 1):
		project = _open_project(customer, project_name or lead.company_name or lead.lead_name, project_category)

	frappe.db.set_value("Lead", name, "status", "Converted")
	_log(name, _("Converted to Customer {0}").format(customer.name))
	return {"customer": customer.name, "project": project, "already_converted": False}


def _open_project(customer, title, category):
	company = frappe.defaults.get_global_default("company")
	doc = frappe.new_doc("Project")
	doc.project_name = _unique_project_name((title or customer.customer_name).strip())
	doc.customer = customer.name
	if company:
		doc.company = company
	if category and frappe.db.exists("Project Category", category):
		doc.project_category = category
	doc.expected_start_date = nowdate()
	doc.flags.ignore_permissions = True
	doc.insert()
	return doc.name


def _unique_project_name(base):
	"""Project.project_name is unique — two leads from the same company would collide. Suffix
	the name until it is free (base, base 2, base 3, …)."""
	name = base
	i = 1
	while frappe.db.exists("Project", {"project_name": name}):
		i += 1
		name = f"{base} {i}"
	return name


# --- Quotation (built from the priced BOQ) -----------------------------------------------


@frappe.whitelist()
def list_quotations():
	"""Quotations with customer, project, BOQ link and total — newest first."""
	_require("read", "Quotation")
	rows = frappe.get_all(
		"Quotation",
		fields=["name", "party_name", "customer_name", "status", "grand_total", "currency",
			"transaction_date", "valid_till", "custom_project", "custom_buildsuite_boq"],
		order_by="modified desc",
		limit_page_length=0,
	)
	return [
		{
			"id": q.name,
			"customer": q.customer_name or q.party_name,
			"project": q.custom_project or "",
			"boq": q.custom_buildsuite_boq or "",
			"status": q.status,
			"total": flt(q.grand_total),
			"currency": q.currency,
			"date": str(q.transaction_date) if q.transaction_date else "",
			"validTill": str(q.valid_till) if q.valid_till else "",
		}
		for q in rows
	]


@frappe.whitelist()
def get_quotation(name: str):
	_require("read", "Quotation")
	q = frappe.get_doc("Quotation", name)
	q.check_permission("read")
	return {
		"id": q.name,
		"customer": q.customer_name or q.party_name,
		"project": q.get("custom_project") or "",
		"boq": q.get("custom_buildsuite_boq") or "",
		"status": q.status,
		"total": flt(q.grand_total),
		"currency": q.currency,
		"date": str(q.transaction_date) if q.transaction_date else "",
		"validTill": str(q.valid_till) if q.valid_till else "",
		"salesOrder": frappe.db.get_value("Sales Order", {"custom_buildsuite_boq": q.get("custom_buildsuite_boq")}, "name")
		if q.get("custom_buildsuite_boq")
		else None,
		"items": [
			{"description": i.description or i.item_name, "qty": flt(i.qty), "rate": flt(i.rate), "amount": flt(i.amount)}
			for i in q.items
		],
	}
