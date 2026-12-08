# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Hide-the-desk routing: login home page and the /app, /desk bounce."""

from types import SimpleNamespace
from unittest.mock import patch

import frappe
from werkzeug.exceptions import HTTPException

from buildsuite_core.tests.base import BuildSuiteTestCase
from buildsuite_core.utils import routing


class TestRouting(BuildSuiteTestCase):
	def _hidden(self, value):
		return patch.object(routing, "desk_hidden", return_value=value)

	def _request(self, path, user, method="GET"):
		frappe.local.request = SimpleNamespace(path=path, method=method)
		self.addCleanup(lambda: setattr(frappe.local, "request", None))
		frappe.session.user = user

	def test_home_page_is_core_for_suite_users_only(self):
		with (
			self._hidden(True),
			patch("buildsuite_core.api.permission._has_app_permission", return_value=True),
		):
			self.assertEqual(routing.home_page("pm@awbc.demo"), "core")
			self.assertIsNone(routing.home_page("Administrator"))
			self.assertIsNone(routing.home_page("Guest"))
		with self._hidden(False):
			self.assertIsNone(routing.home_page("pm@awbc.demo"))

	def test_desk_urls_bounce_to_core_while_hidden(self):
		with self._hidden(True):
			for path in ("/app", "/app/project/PRJ-1", "/desk", "/desk/project", "/apps"):
				self._request(path, "pm@awbc.demo")
				with self.assertRaises(HTTPException) as raised:
					routing.redirect_desk()
				response = raised.exception.response
				self.assertEqual((response.status_code, response.headers["Location"]), (302, "/core"), path)

	def test_administrator_guests_and_other_paths_pass_through(self):
		with self._hidden(True):
			for path, user in (
				("/app/project", "Administrator"),
				("/app/project", "Guest"),
				("/core/boq", "pm@awbc.demo"),
				("/api/method/frappe.auth.get_logged_user", "pm@awbc.demo"),
				("/application-form", "pm@awbc.demo"),
			):
				self._request(path, user)
				self.assertIsNone(routing.redirect_desk(), (path, user))
			self._request("/app/project", "pm@awbc.demo", method="POST")
			self.assertIsNone(routing.redirect_desk())

	def test_nothing_changes_while_desk_is_visible(self):
		with self._hidden(False):
			self._request("/app/project", "pm@awbc.demo")
			self.assertIsNone(routing.redirect_desk())
			self.assertTrue(routing.has_desk_access("pm@awbc.demo"))
		with self._hidden(True):
			self.assertFalse(routing.has_desk_access("pm@awbc.demo"))
			self.assertTrue(routing.has_desk_access("Administrator"))
