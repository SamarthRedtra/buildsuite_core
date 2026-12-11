# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Learning Desk: catalog integrity, real-state step detection, XP, levels, badges,
reset and the certificate."""

import frappe
from frappe.utils import add_to_date, now_datetime

from buildsuite_core.api import learning as api
from buildsuite_core.learning import catalog, checks, levels
from buildsuite_core.tests.base import BuildSuiteTestCase


class TestLearningCatalog(BuildSuiteTestCase):
	def test_course_shape(self):
		self.assertEqual(len(catalog.MODULES), 8)
		self.assertEqual(catalog.LESSON_COUNT, 34)
		counts = [len(m["lessons"]) for m in catalog.MODULES]
		self.assertEqual(counts, [4, 5, 7, 5, 3, 4, 2, 4])
		# CRM is the first module — the pipeline that precedes estimation.
		self.assertEqual(catalog.MODULES[0]["id"], "crm")

	def test_crm_module(self):
		crm = {m["id"]: m for m in catalog.MODULES}["crm"]["lessons"]
		self.assertEqual([les["id"] for les in crm], ["crm-lead", "crm-work", "crm-convert", "crm-quote"])
		self.assertEqual([les["xp"] for les in crm], [55, 85, 75, 65])
		self.assertEqual([len(les["steps"]) for les in crm], [2, 3, 2, 2])
		self.assertEqual(sum(les["xp"] for les in crm), 280)

	def test_reference_modules_match_the_study(self):
		by_id = {m["id"]: m for m in catalog.MODULES}
		est = by_id["estimation"]["lessons"]
		self.assertEqual([les["xp"] for les in est], [55, 95, 90, 70, 65])
		self.assertEqual([len(les["steps"]) for les in est], [2, 4, 4, 2, 3])
		self.assertEqual(sum(les["xp"] for les in est), 375)
		site = by_id["site"]["lessons"]
		self.assertEqual([les["xp"] for les in site], [65, 60, 70, 105, 130, 65, 90])
		self.assertEqual([len(les["steps"]) for les in site], [3, 3, 2, 5, 6, 2, 4])
		self.assertEqual(sum(les["xp"] for les in site), 585)
		self.assertEqual(est[0]["steps"][0]["xp"], 5)

	def test_ids_xp_and_checks_are_consistent(self):
		self.assertEqual(len(catalog.LESSONS), 34)
		for les in catalog.LESSONS.values():
			self.assertEqual(les["xp"], sum(s["xp"] for s in les["steps"]))
			step_ids = [s["id"] for s in les["steps"]]
			self.assertEqual(len(step_ids), len(set(step_ids)), les["id"])
			for s in les["steps"]:
				check = s["done_when"].get("check")
				path = s["done_when"].get("path")
				self.assertTrue(check or path, s["id"])
				if check:
					self.assertIn(check, checks.CHECKS, s["id"])

	def test_level_table(self):
		self.assertEqual(levels.level_for(0), 1)
		self.assertEqual(levels.level_for(79), 1)
		self.assertEqual(levels.level_for(80), 2)
		self.assertEqual(levels.level_for(catalog.TOTAL_XP), 10)
		self.assertEqual(levels.next_threshold(80), 200)
		self.assertIsNone(levels.next_threshold(catalog.TOTAL_XP))


class TestLearningProgress(BuildSuiteTestCase):
	def setUp(self):
		super().setUp()
		self.user = (
			frappe.get_doc(
				{
					"doctype": "User",
					"email": f"learner-{self._n}@example.com",
					"first_name": "Learner",
					"send_welcome_email": 0,
					"user_type": "System User",
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		frappe.set_user(self.user)
		self.addCleanup(frappe.set_user, "Administrator")

	def _rate(self, backdate_minutes=0):
		doc = frappe.get_doc(
			{
				"doctype": "Construction Rate Master",
				"rate_code": f"LRN-{frappe.generate_hash(length=6)}",
				"rate_name": "Learner rate",
				"category": "Material",
				"uom": frappe.db.get_value("UOM", {}, "name"),
				"current_rate": 10,
			}
		).insert(ignore_permissions=True)
		if backdate_minutes:
			frappe.db.set_value(
				"Construction Rate Master",
				doc.name,
				"creation",
				add_to_date(now_datetime(), minutes=-backdate_minutes),
				update_modified=False,
			)
		return doc.name

	def test_route_step_then_record_step_completes_the_lesson(self):
		state = api.start_lesson("est-price-book", "Watch")
		self.assertEqual(state["profile"]["active_lesson"], "est-price-book")
		self.assertIn("Committed", [b["badge"] for b in state["badges"]])

		state = api.report_route("/rate-master")
		self.assertEqual(state["completed"], ["open-rate-master"])
		self.assertEqual(state["profile"]["total_xp"], 5)

		self.assertEqual(api.verify()["completed"], [])
		self._rate()
		state = api.verify()
		self.assertEqual(state["completed"], ["add-rate"])
		self.assertTrue(state["lesson_completed"])
		self.assertEqual(state["profile"]["total_xp"], 55)
		self.assertIsNone(state["profile"]["active_lesson"])
		self.assertIn("Rates on file", [b["badge"] for b in state["badges"]])
		self.assertEqual(state["counts"]["done"], 1)
		self.assertEqual(state["counts"]["modules"]["estimation"], {"done": 1, "total": 5})

	def test_records_made_before_the_lesson_do_not_count(self):
		self._rate(backdate_minutes=5)
		api.start_lesson("est-price-book", "Try")
		self.assertEqual(api.verify()["completed"], [])

	def test_xp_is_awarded_once(self):
		api.start_lesson("est-price-book", "Watch")
		api.report_route("/rate-master")
		again = api.report_route("/rate-master/MAT-CEM-OPC")
		self.assertEqual(again["completed"], [])
		self.assertEqual(again["profile"]["total_xp"], 5)

	def test_unrelated_paths_do_not_match(self):
		api.start_lesson("est-price-book", "Watch")
		self.assertEqual(api.report_route("/rate-masters")["completed"], [])
		self.assertEqual(api.report_route("/boq")["completed"], [])

	def test_leave_lesson_clears_the_active_lesson_at_once(self):
		api.start_lesson("est-boq", "Watch")
		state = api.leave_lesson()
		self.assertIsNone(state["profile"]["active_lesson"])
		self.assertEqual(api.report_route("/boq")["completed"], [])

	def test_preferences(self):
		state = api.set_preferences(learning_mode=0, sound=0, read_aloud=1, help_level="Brief")
		p = state["profile"]
		self.assertEqual(
			(p["learning_mode"], p["sound"], p["read_aloud"], p["help_level"]), (0, 0, 1, "Brief")
		)
		with self.assertRaises(frappe.ValidationError):
			api.set_preferences(help_level="Loud")

	def test_reset_clears_progress_and_keeps_records(self):
		api.start_lesson("est-price-book", "Watch")
		api.report_route("/rate-master")
		rate = self._rate()
		api.verify()
		with self.assertRaises(frappe.ValidationError):
			api.reset_progress(0)
		state = api.reset_progress(1)
		self.assertEqual(state["profile"]["total_xp"], 0)
		self.assertEqual(state["badges"], [])
		self.assertEqual(state["counts"]["done"], 0)
		self.assertTrue(frappe.db.exists("Construction Rate Master", rate))

	def test_certificate_needs_the_whole_course(self):
		with self.assertRaises(frappe.PermissionError):
			api.get_certificate()
		profile = frappe.get_doc("Learning Profile", self.user)
		for les in catalog.LESSONS.values():
			profile.append(
				"lessons",
				{
					"lesson": les["id"],
					"status": "Done",
					"steps_done": frappe.as_json([s["id"] for s in les["steps"]]),
					"xp": les["xp"],
				},
			)
		api._save(profile)
		cert = api.get_certificate()
		self.assertRegex(cert["claim_code"], r"^[A-Z0-9]+-LRN-[A-Z0-9]{4}-[A-Z0-9]{4}$")
		self.assertEqual(cert["total_xp"], catalog.TOTAL_XP)
		self.assertEqual(cert["level"], 10)
		state = api.get_state(include_catalog=0)
		self.assertIn("Certified", [b["badge"] for b in state["badges"]])
		# The code is stable once issued.
		self.assertEqual(api.get_certificate()["claim_code"], cert["claim_code"])

	def test_state_is_per_user(self):
		api.start_lesson("est-price-book", "Watch")
		frappe.set_user("Administrator")
		state = api.get_state(include_catalog=0)
		self.assertNotEqual(state["profile"]["active_lesson"], "est-price-book")
