# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""Learning Desk API. Every method works on the signed-in user's own progress only.

Step XP is awarded here, once per step. Screen-reached steps are reported by the app;
record steps are verified here against real data made since the lesson started.
"""

import json
import secrets

import frappe
from frappe import _
from frappe.utils import cint, now_datetime

from buildsuite_core.learning import catalog, checks, levels

PREFERENCES = ("learning_mode", "open_on_start", "sound", "read_aloud", "help_level", "desk_dismissed")
HELP_LEVELS = ("Full", "Brief", "Off")
MODES = ("Watch", "Try")
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _user():
	user = frappe.session.user
	if user == "Guest":
		frappe.throw(_("Sign in to use the Learning Desk."), frappe.PermissionError)
	return user


def _profile(for_update=False):
	user = _user()
	if not frappe.db.exists("Learning Profile", user):
		doc = frappe.get_doc({"doctype": "Learning Profile", "user": user})
		doc.insert(ignore_permissions=True)
		return doc
	return frappe.get_doc("Learning Profile", user, for_update=for_update)


def _row(profile, lesson_id, create=False):
	for row in profile.lessons:
		if row.lesson == lesson_id:
			return row
	if not create:
		return None
	return profile.append(
		"lessons", {"lesson": lesson_id, "status": "Not Started", "steps_done": "[]", "xp": 0}
	)


def _steps_done(row):
	try:
		return list(json.loads(row.steps_done or "[]"))
	except ValueError:
		return []


def _award(profile, badge):
	if any(b.badge == badge for b in profile.badges):
		return False
	profile.append("badges", {"badge": badge, "awarded_on": now_datetime()})
	return True


def _done_count(profile):
	return sum(1 for row in profile.lessons if row.status == "Done" and row.lesson in catalog.LESSONS)


def _claim_code():
	abbr = frappe.db.get_value(
		"Company", frappe.db.get_single_value("Global Defaults", "default_company"), "abbr"
	)
	part = lambda: "".join(secrets.choice(CODE_ALPHABET) for _ in range(4))  # noqa: E731
	return f"{(abbr or 'BS').upper()}-LRN-{part()}-{part()}"


def _recompute(profile):
	profile.total_xp = sum(cint(row.xp) for row in profile.lessons)
	profile.level = levels.level_for(profile.total_xp)
	if _done_count(profile) >= catalog.LESSON_COUNT:
		if not profile.certificate_code:
			profile.certificate_code = _claim_code()
			profile.certified_on = now_datetime()
		_award(profile, catalog.CERTIFIED)


def _complete(profile, lesson, step_ids):
	"""Mark steps done and award their XP once. Returns the ids newly completed."""
	row = _row(profile, lesson["id"], create=True)
	done = _steps_done(row)
	new = [sid for sid in step_ids if sid not in done]
	if not new:
		return [], False
	xp = {s["id"]: s["xp"] for s in lesson["steps"]}
	done.extend(new)
	row.steps_done = json.dumps(done)
	row.xp = sum(xp[sid] for sid in done if sid in xp)
	if row.status == "Not Started":
		row.status = "In Progress"
		row.started_on = row.started_on or now_datetime()
	finished = all(s["id"] in done for s in lesson["steps"])
	if finished:
		row.status = "Done"
		row.completed_on = now_datetime()
		_award(profile, lesson["badge"])
		if profile.active_lesson == lesson["id"]:
			profile.active_lesson = None
			profile.active_mode = None
	return new, finished


def _active(profile):
	lesson = catalog.get_lesson(profile.active_lesson) if profile.active_lesson else None
	row = _row(profile, lesson["id"]) if lesson else None
	return lesson, row


def _path_matches(path, prefix):
	path = (path or "").rstrip("/") or "/"
	prefix = prefix.rstrip("/") or "/"
	return path == prefix or path.startswith(prefix + "/")


def _serialize(profile, **extra):
	lessons = {
		row.lesson: {
			"status": row.status,
			"steps_done": _steps_done(row),
			"xp": cint(row.xp),
			"started_on": row.started_on,
			"completed_on": row.completed_on,
		}
		for row in profile.lessons
		if row.lesson in catalog.LESSONS
	}
	modules = {}
	for module in catalog.MODULES:
		ids = [les["id"] for les in module["lessons"]]
		modules[module["id"]] = {
			"done": sum(1 for i in ids if lessons.get(i, {}).get("status") == "Done"),
			"total": len(ids),
		}
	return {
		"profile": {
			"learning_mode": cint(profile.learning_mode),
			"open_on_start": cint(profile.open_on_start),
			"sound": cint(profile.sound),
			"read_aloud": cint(profile.read_aloud),
			"help_level": profile.help_level or "Full",
			"desk_dismissed": cint(profile.desk_dismissed),
			"active_lesson": profile.active_lesson,
			"active_mode": profile.active_mode,
			"total_xp": cint(profile.total_xp),
			"level": cint(profile.level) or 1,
			"next_level_xp": levels.next_threshold(cint(profile.total_xp)),
			"certified": bool(profile.certificate_code),
		},
		"lessons": lessons,
		"badges": [{"badge": b.badge, "awarded_on": b.awarded_on} for b in profile.badges],
		"counts": {"done": _done_count(profile), "total": catalog.LESSON_COUNT, "modules": modules},
		**extra,
	}


def _save(profile):
	_recompute(profile)
	profile.save(ignore_permissions=True)


@frappe.whitelist()
def get_state(include_catalog: int | str = 1):
	profile = _profile()
	extra = (
		{"catalog": catalog.public_catalog(), "levels": levels.THRESHOLDS} if cint(include_catalog) else {}
	)
	return _serialize(profile, **extra)


@frappe.whitelist(methods=["POST"])
def set_preferences(**prefs):
	profile = _profile(for_update=True)
	for key in PREFERENCES:
		if key not in prefs:
			continue
		value = prefs[key]
		if key == "help_level":
			if value not in HELP_LEVELS:
				frappe.throw(_("Help must be Full, Brief or Off."))
			profile.help_level = value
		else:
			profile.set(key, 1 if cint(value) else 0)
	profile.save(ignore_permissions=True)
	return _serialize(profile)


@frappe.whitelist(methods=["POST"])
def start_lesson(lesson: str, mode: str = "Watch"):
	found = catalog.get_lesson(lesson)
	if not found:
		frappe.throw(_("Unknown lesson."))
	if mode not in MODES:
		frappe.throw(_("Mode must be Watch or Try."))
	profile = _profile(for_update=True)
	row = _row(profile, lesson, create=True)
	if row.status != "Done":
		row.status = "In Progress"
		# Restarting keeps finished steps; only records made from now on count for the rest.
		row.started_on = now_datetime()
	profile.active_lesson = lesson
	profile.active_mode = mode
	profile.desk_dismissed = 0
	committed = _award(profile, catalog.COMMITTED)
	_save(profile)
	return _serialize(profile, awarded=[catalog.COMMITTED] if committed else [])


@frappe.whitelist(methods=["POST"])
def report_route(path: str):
	"""The app reached a screen. Completes matching screen steps of the active lesson."""
	profile = _profile(for_update=True)
	lesson, row = _active(profile)
	if not lesson or not row:
		return _serialize(profile, completed=[], lesson_completed=False)
	ids = [
		s["id"]
		for s in lesson["steps"]
		if s["done_when"].get("path") and _path_matches(path, s["done_when"]["path"])
	]
	new, finished = _complete(profile, lesson, ids)
	if new:
		_save(profile)
	return _serialize(profile, completed=new, lesson_completed=finished, lesson=lesson["id"])


@frappe.whitelist(methods=["POST"])
def verify():
	"""Run the record checks for the active lesson's pending steps."""
	profile = _profile(for_update=True)
	lesson, row = _active(profile)
	if not lesson or not row:
		return _serialize(profile, completed=[], lesson_completed=False)
	done = _steps_done(row)
	since = row.started_on
	user = profile.user
	ids = [
		s["id"]
		for s in lesson["steps"]
		if s["id"] not in done
		and s["done_when"].get("check")
		and checks.run(s["done_when"]["check"], user, since)
	]
	new, finished = _complete(profile, lesson, ids)
	if new:
		_save(profile)
	return _serialize(profile, completed=new, lesson_completed=finished, lesson=lesson["id"])


@frappe.whitelist(methods=["POST"])
def leave_lesson():
	profile = _profile(for_update=True)
	profile.active_lesson = None
	profile.active_mode = None
	profile.save(ignore_permissions=True)
	return _serialize(profile)


@frappe.whitelist(methods=["POST"])
def reset_progress(confirm: int | str = 0):
	"""Clear XP, badges and lesson progress. Records made during lessons are kept."""
	if not cint(confirm):
		frappe.throw(_("Confirm the reset to clear your learning progress."))
	profile = _profile(for_update=True)
	profile.set("lessons", [])
	profile.set("badges", [])
	profile.total_xp = 0
	profile.level = 1
	profile.active_lesson = None
	profile.active_mode = None
	profile.certificate_code = None
	profile.certified_on = None
	profile.save(ignore_permissions=True)
	return _serialize(profile)


@frappe.whitelist()
def get_certificate():
	profile = _profile()
	if _done_count(profile) < catalog.LESSON_COUNT or not profile.certificate_code:
		frappe.throw(
			_("Finish all {0} lessons to unlock the certificate.").format(catalog.LESSON_COUNT),
			frappe.PermissionError,
		)
	company = frappe.db.get_single_value("Global Defaults", "default_company")
	return {
		"full_name": frappe.utils.get_fullname(profile.user),
		"user": profile.user,
		"company": company,
		"course": "BuildSuite Learning Desk",
		"lessons": catalog.LESSON_COUNT,
		"total_xp": cint(profile.total_xp),
		"level": cint(profile.level),
		"certified_on": profile.certified_on,
		"claim_code": profile.certificate_code,
	}
