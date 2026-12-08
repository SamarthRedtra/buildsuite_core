# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt

"""CRM pipeline: Lead → qualify / notes / assign / mark lost → convert to Customer (+ Project)
→ Quotation built from the priced BOQ. Drives the native ERPNext selling cycle."""

import frappe

from buildsuite_core.api import contract, crm
from buildsuite_core.tests.base import BuildSuiteTestCase


class TestCrm(BuildSuiteTestCase):
	def _lead(self, **kw):
		# Lead email is unique in ERPNext — vary it per call so a test can make several leads.
		tag = frappe.generate_hash(length=6)
		return crm.create_lead(
			organization=kw.get("organization", f"UAT Developer {tag}"),
			person=kw.get("person", "UAT Person"),
			email=kw.get("email", f"uat-{tag}@example.com"),
			phone=kw.get("phone", "55500000"),
			source=kw.get("source", "Referral"),
			lead_type=kw.get("lead_type", "Client"),
			notes=kw.get("notes"),
		)

	# --- lead lifecycle -----------------------------------------------------------
	def test_create_lead_starts_in_new_stage(self):
		lead = self._lead(notes="Opening enquiry")
		self.assertEqual(lead["stage"], "New")
		got = crm.get_lead(lead["id"])
		self.assertEqual(got["organization"], lead["organization"])
		self.assertTrue(got["organization"].startswith("UAT Developer"))
		# the opening note is on the timeline (Lead.notes is a child table, not touched)
		self.assertTrue(any("Opening enquiry" in t["text"] for t in got["timeline"]))

	def test_source_is_created_on_demand(self):
		self._lead(source=f"Tender Portal {self._n}")
		self.assertTrue(frappe.db.exists("UTM Source", f"Tender Portal {self._n}"))

	def test_qualify_moves_stage_and_logs_timeline(self):
		lead = self._lead()
		crm.set_stage(lead["id"], "Contacted")
		row = crm.set_stage(lead["id"], "Qualified")
		self.assertEqual(row["stage"], "Qualified")
		crm.add_note(lead["id"], "Spoke to the client", activity_type="Call")
		timeline = crm.get_lead(lead["id"])["timeline"]
		self.assertTrue(any("[Call] Spoke to the client" in t["text"] for t in timeline))

	def test_set_stage_rejects_converted_and_lost(self):
		lead = self._lead()
		with self.assertRaises(frappe.ValidationError):
			crm.set_stage(lead["id"], "Converted")
		with self.assertRaises(frappe.ValidationError):
			crm.set_stage(lead["id"], "Lost")

	def test_mark_lost_sets_stage_and_reason(self):
		lead = self._lead()
		row = crm.mark_lost(lead["id"], "Lost to a competitor")
		self.assertEqual(row["stage"], "Lost")
		self.assertEqual(row["lostReason"], "Lost to a competitor")

	def test_assign_sets_owner(self):
		lead = self._lead()
		row = crm.assign_lead(lead["id"], "Administrator")
		self.assertEqual(row["owner"], "Administrator")

	# --- conversion ---------------------------------------------------------------
	def test_convert_creates_customer_and_project_and_backlinks(self):
		lead = self._lead()
		res = crm.convert_lead(lead["id"], create_project=1)
		self.assertTrue(frappe.db.exists("Customer", res["customer"]))
		self.assertTrue(res["project"] and frappe.db.exists("Project", res["project"]))
		# ERPNext back-links the new Customer to its Lead
		self.assertEqual(frappe.db.get_value("Customer", res["customer"], "lead_name"), lead["id"])
		self.assertEqual(frappe.db.get_value("Project", res["project"], "customer"), res["customer"])
		self.assertEqual(crm.get_lead(lead["id"])["stage"], "Converted")

	def test_convert_is_idempotent(self):
		lead = self._lead()
		first = crm.convert_lead(lead["id"], create_project=0)
		second = crm.convert_lead(lead["id"], create_project=0)
		self.assertEqual(first["customer"], second["customer"])
		self.assertTrue(second["already_converted"])

	def test_two_leads_same_org_both_get_a_project(self):
		# Project.project_name is unique — converting two same-named leads must not collide.
		org = f"Acme Contracting {self._n}"
		a = crm.convert_lead(self._lead(organization=org)["id"], create_project=1)
		b = crm.convert_lead(self._lead(organization=org)["id"], create_project=1)
		self.assertTrue(a["project"] and b["project"])
		self.assertNotEqual(a["project"], b["project"])

	def test_cannot_mark_a_converted_lead_lost(self):
		lead = self._lead()
		crm.convert_lead(lead["id"], create_project=0)
		with self.assertRaises(frappe.ValidationError):
			crm.mark_lost(lead["id"], "too late")

	# --- quotation from the priced BOQ --------------------------------------------
	def _approved_boq_with_customer(self):
		customer = crm.convert_lead(self._lead()["id"], create_project=1)
		project = customer["project"]
		boq = frappe.get_doc(
			{"doctype": "BOQ", "project": project, "title": "UAT BOQ", "margin_rate": 10, "tax_rate": 0}
		).insert(ignore_permissions=True)
		group = frappe.get_doc(
			{"doctype": "BOQ Group", "boq": boq.name, "code": "A", "group_name": "Civil"}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "BOQ Item", "boq": boq.name, "boq_group": group.name, "code": "A.1",
				"description": "Works", "unit": "Nos", "planned_qty": 10, "rate": 100,
			}
		).insert(ignore_permissions=True)
		boq.reload()
		frappe.db.set_value("BOQ", boq.name, "status", "Submitted")
		return boq.name, project

	def test_boq_to_quotation_links_both_ways(self):
		boq, project = self._approved_boq_with_customer()
		res = contract.boq_to_quotation(boq)
		quotation = res["quotation"]
		self.assertTrue(frappe.db.exists("Quotation", quotation))
		self.assertEqual(frappe.db.get_value("BOQ", boq, "custom_quotation"), quotation)
		self.assertEqual(frappe.db.get_value("Quotation", quotation, "custom_buildsuite_boq"), boq)
		self.assertEqual(frappe.db.get_value("Quotation", quotation, "custom_project"), project)
		# 10 * 100 = 1000 planned + 10% margin = 1100 (tax 0)
		self.assertEqual(res["grand_total"], 1100)

	def test_boq_to_quotation_is_idempotent(self):
		boq, _ = self._approved_boq_with_customer()
		first = contract.boq_to_quotation(boq)
		second = contract.boq_to_quotation(boq)
		self.assertEqual(first["quotation"], second["quotation"])
		self.assertTrue(second["already_created"])

	def test_boq_to_quotation_needs_a_submitted_boq(self):
		customer = crm.convert_lead(self._lead()["id"], create_project=1)
		boq = frappe.get_doc(
			{"doctype": "BOQ", "project": customer["project"], "title": "Draft", "margin_rate": 10}
		).insert(ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			contract.boq_to_quotation(boq.name)
