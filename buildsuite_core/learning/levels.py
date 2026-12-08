# Copyright (c) 2026, Infraholic Innovations Pvt. Ltd and contributors
# For license information, please see license.txt
"""XP thresholds for the ten Learning Desk levels. Level 2 at 80 XP matches the reference app;
level 10 is reached only by finishing the whole course."""

from buildsuite_core.learning.catalog import TOTAL_XP

THRESHOLDS = [0, 80, 200, 400, 650, 950, 1300, 1700, 2100, TOTAL_XP]


def level_for(xp):
	level = 1
	for i, floor in enumerate(THRESHOLDS, start=1):
		if xp >= floor:
			level = i
	return level


def next_threshold(xp):
	"""XP needed for the next level, or None at the top."""
	level = level_for(xp)
	return THRESHOLDS[level] if level < len(THRESHOLDS) else None
