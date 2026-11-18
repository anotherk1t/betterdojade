#!/usr/bin/env python3
"""Shared calendar definition for the seasonal sample.

Importing this module keeps the selection script and the analysis script on the
same dates. The archive runs from 7 March to 1 November 2026; there is no
December-February data.
"""

from __future__ import annotations

from datetime import datetime, timedelta

# One Monday-Sunday week per month. The week-of-month varies on purpose so the
# sample is not always the first (or last) week.
WEEKS = [
    ("2026-03-16", "2026-03-22", "March"),
    ("2026-04-13", "2026-04-19", "April"),
    ("2026-05-18", "2026-05-24", "May"),
    ("2026-06-22", "2026-06-28", "June"),
    ("2026-07-06", "2026-07-12", "July"),
    ("2026-08-17", "2026-08-23", "August"),
    ("2026-09-21", "2026-09-27", "September"),
    ("2026-10-05", "2026-10-11", "October"),
]

# Public holidays and special days outside the weeks above. 2026 holidays in
# the archive window: Easter Sunday/Monday, 1 and 3 May, Corpus Christi,
# 15 August, 1 November. 2 May is the long-weekend bridge. 26-30 October is an
# extreme-event window kept out of the monthly baseline.
EXTRA_DAYS = [
    ("2026-04-05", "Easter Sunday"),
    ("2026-04-06", "Easter Monday"),
    ("2026-05-01", "Labour Day"),
    ("2026-05-02", "long-weekend bridge"),
    ("2026-05-03", "Constitution Day"),
    ("2026-06-04", "Corpus Christi"),
    ("2026-08-15", "Assumption Day"),
    ("2026-10-26", "late-October incident window"),
    ("2026-10-27", "late-October incident window"),
    ("2026-10-28", "late-October incident window"),
    ("2026-10-29", "late-October incident window"),
    ("2026-10-30", "late-October incident window"),
    ("2026-11-01", "All Saints, archive tail"),
]

HOLIDAYS = [
    "2026-04-05", "2026-04-06", "2026-05-01", "2026-05-02",
    "2026-05-03", "2026-06-04", "2026-08-15", "2026-11-01",
]


def sample_dates() -> dict[str, str]:
    """Return every selected local date mapped to its label."""
    selected: dict[str, str] = {}
    for start, end, label in WEEKS:
        day = datetime.strptime(start, "%Y-%m-%d").date()
        stop = datetime.strptime(end, "%Y-%m-%d").date()
        while day <= stop:
            selected[day.strftime("%Y-%m-%d")] = label
            day += timedelta(days=1)
    for date, label in EXTRA_DAYS:
        selected[date] = label
    return selected
