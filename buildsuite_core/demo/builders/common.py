# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Shared helpers for the demo builders: relative dates, persona stamping and run-once stages."""

import contextlib
import functools
import zlib

import frappe
from frappe.utils import add_days, get_datetime, getdate, today

from buildsuite_core.demo import data

BANK = f"Commercial Bank Current - {data.ABBR}"
CASH = f"Cash - {data.ABBR}"
STAGE_KEY = "awbc_demo_stage:"


def day(offset):
	"""The date `offset` days before today (negative = in the future)."""
	return add_days(today(), -offset)


def is_workday(date):
	"""Qatar site week: Saturday to Thursday. Friday is the weekly day off."""
	return getdate(date).weekday() != 4


def workday(offset):
	"""The workday on or before `offset` days ago."""
	date = day(offset)
	while not is_workday(date):
		date = add_days(date, -1)
	return date


def workdays(back, until=1):
	"""Workdays from `back` days ago up to `until` days ago, oldest first."""
	return [day(o) for o in range(back, until - 1, -1) if is_workday(day(o))]


def user(key):
	return data.email(key)


@contextlib.contextmanager
def as_user(key):
	"""Run a block as a persona user so approvals and audit rows carry a real name."""
	previous = frappe.session.user
	frappe.set_user(user(key) if "@" not in key else key)
	try:
		yield
	finally:
		frappe.set_user(previous)


def stamp(doctype, name, key, on=None):
	"""Make a record look like the persona created it on the given date."""
	values = {"owner": user(key), "modified_by": user(key)}
	if on:
		seed = zlib.crc32(str(name).encode())
		when = get_datetime(f"{getdate(on)} {7 + seed % 10:02d}:{seed % 60:02d}:00")
		values.update(creation=when, modified=when)
	frappe.db.set_value(doctype, name, values, update_modified=False)


def project(key):
	return frappe.db.get_value("Project", {"custom_project_id": data.PROJECTS[key]["id"]}, "name")


def stage(name):
	"""Run a transaction batch once. The batch commits as a unit, so a failed run leaves nothing half-made."""

	def wrap(fn):
		@functools.wraps(fn)
		def inner(*args, **kwargs):
			if frappe.db.get_default(STAGE_KEY + name):
				print(f"  - {name}: already loaded")
				return None
			result = fn(*args, **kwargs)
			frappe.db.set_default(STAGE_KEY + name, today())
			frappe.db.commit()  # nosemgrep - CLI demo loader, one commit per batch
			print(f"  + {name}")
			return result

		return inner

	return wrap


def ensure(doctype, filters, values=None):
	"""Get-or-insert by natural key. Returns the record name."""
	name = frappe.db.get_value(doctype, filters, "name")
	if name:
		return name
	doc = frappe.get_doc(
		{"doctype": doctype, **(filters if isinstance(filters, dict) else {}), **(values or {})}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def employee_for(key):
	return frappe.db.get_value("Employee", {"user_id": user(key)}, "name")
