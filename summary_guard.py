#!/usr/bin/env python3
"""summary_guard - check an AI call summary against the call transcript.

CallMissed answers a call, then writes a summary the business owner reads
instead of the recording. The risk is a summary that states a time, a price,
a phone number or a name the caller never said. This script pulls those
claims out of the summary and looks for each one in the transcript.

Usage:
    python3 summary_guard.py transcript.txt summary.json
    python3 summary_guard.py --selftest
"""
import json
import re
import sys

MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}
DAY_WORDS = {
    "today": "today", "tonight": "tonight", "tomorrow": "tomorrow",
    "yesterday": "yesterday", "monday": "monday", "tuesday": "tuesday",
    "wednesday": "wednesday", "thursday": "thursday", "friday": "friday",
    "saturday": "saturday", "sunday": "sunday",
}


def normalise(text):
    """Lowercase, unify digits and drop punctuation so numbers compare."""
    text = text.lower()
    text = text.replace("\u20b9", " rs ").replace("rupees", " rs ")
    text = re.sub(r"(\d)[,.](\d{3})\b", r"\1\2", text)          # 1,200 -> 1200
    text = re.sub(r"\b(\d{1,2})[.:](\d{2})\s*(am|pm)\b", r"\1:\2\3", text)
    text = re.sub(r"\b(\d{1,2})\s*(am|pm)\b", r"\1 \2", text)    # 4pm -> 4 pm
    text = re.sub(r"[^a-z0-9: ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def times(text):
    """Every clock time mentioned, as 'HH:MM' on a 24 hour clock."""
    out = set()
    for m in re.finditer(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", text):
        hour = int(m.group(1)) % 12
        if m.group(3) == "pm":
            hour += 12
        out.add("%02d:%02d" % (hour, int(m.group(2) or 0)))
    for m in re.finditer(r"\b(\d{1,2}):(\d{2})\b", text):
        hour, minute = int(m.group(1)), int(m.group(2))
        if hour < 24 and minute < 60:
            out.add("%02d:%02d" % (hour, minute))
    return out


def amounts(text):
    """Money amounts and bare numbers that could be a price or a quantity."""
    out = set()
    for m in re.finditer(r"(?:rs\s*)(\d{2,6})\b", text):
        out.add(m.group(1))
    for m in re.finditer(r"\b(\d{2,6})\b", text):
        out.add(m.group(1))
    return out


def dates(text):
    """Day words and month-date pairs mentioned in the text."""
    out = {word for word in DAY_WORDS if re.search(r"\b%s\b" % word, text)}
    for m in re.finditer(r"\b(\d{1,2})\s*(?:st|nd|rd|th)?\s+([a-z]{3,9})\b", text):
        month = MONTHS.get(m.group(2)[:3])
        if month:
            out.add("%02d/%02d" % (int(m.group(1)), month))
    for m in re.finditer(r"\b([a-z]{3,9})\s+(\d{1,2})\b", text):
        month = MONTHS.get(m.group(1)[:3])
        if month:
            out.add("%02d/%02d" % (int(m.group(2)), month))
    return out


def phones(text):
    """Ten digit phone numbers, with or without spacing."""
    out = set()
    for m in re.finditer(r"\b(?:\+?91[\s-]?)?([6-9]\d{4})[\s-]?(\d{5})\b", text):
        out.add(m.group(1) + m.group(2))
    return out


def names(summary, transcript):
    """The customer name in the summary, and whether the caller said it."""
    said = summary.get("customer_name") or summary.get("name")
    if not said:
        return []
    first = normalise(said).split()
    if not first:
        return []
    return [(said, all(word in transcript.split() for word in first))]


def check(transcript, summary):
    """Return (findings, score). Score counts the claims the call supports."""
    said = normalise(transcript)
    findings = []
    supported = 0
    total = 0

    claimed_time = summary.get("appointment_time") or summary.get("time")
    for value in (claimed_time.split(",") if isinstance(claimed_time, str) else []):
        claimed = times(normalise(value))
        for stamp in sorted(claimed):
            total += 1
            if stamp in times(said):
                supported += 1
            else:
                findings.append({
                    "field": "appointment_time",
                    "value": stamp,
                    "why": "no clock time like this in the transcript",
                })

    for field in ("price", "amount", "fee"):
        if summary.get(field) is None:
            continue
        for number in amounts(normalise(str(summary[field]))):
            total += 1
            if number in amounts(said):
                supported += 1
            else:
                findings.append({
                    "field": field,
                    "value": number,
                    "why": "the caller never said this amount",
                })

    for field in ("appointment_date", "date"):
        if not summary.get(field):
            continue
        for mark in sorted(dates(normalise(str(summary[field])))):
            total += 1
            if mark in dates(said):
                supported += 1
            else:
                findings.append({
                    "field": field,
                    "value": mark,
                    "why": "no such day or date in the transcript",
                })

    for field in ("phone", "callback_number"):
        if not summary.get(field):
            continue
        for number in sorted(phones(normalise(str(summary[field])))):
            total += 1
            if number in phones(said):
                supported += 1
            else:
                findings.append({
                    "field": field,
                    "value": number,
                    "why": "this number is not in the transcript",
                })

    for value, ok in names(summary, said):
        total += 1
        if ok:
            supported += 1
        else:
            findings.append({
                "field": "customer_name",
                "value": value,
                "why": "the caller never gave this name",
            })

    score = 0 if total == 0 else round(100 * supported / total)
    return findings, score


def report(transcript, summary):
    findings, score = check(transcript, summary)
    lines = []
    if not findings:
        lines.append("Every claim in the summary is in the transcript. Score 100.")
    else:
        lines.append("%d unsupported claim(s). Score %d." % (len(findings), score))
        for item in findings:
            lines.append("  %-16s %-12s %s" % (item["field"], item["value"], item["why"]))
    return "\n".join(lines)


def selftest():
    transcript = (
        "Agent: Namaste, CallMissed speaking. How can I help?\n"
        "Caller: I need a dental cleaning tomorrow at 4 pm. My name is Rakesh.\n"
        "Agent: Booked for tomorrow 4 pm, Rakesh. Anything else?\n"
        "Caller: No, that is all.\n"
    )
    good = {
        "customer_name": "Rakesh",
        "appointment_time": "4 pm",
        "appointment_date": "tomorrow",
    }
    findings, score = check(transcript, good)
    assert findings == [], findings
    assert score == 100, score

    bad = dict(good, price="Rs 500", phone="9876543210")
    findings, score = check(transcript, bad)
    fields = {item["field"] for item in findings}
    assert fields == {"price", "phone"}, fields
    assert score == 60, score

    invented_name = dict(good, customer_name="Suresh")
    findings, _ = check(transcript, invented_name)
    assert [item["field"] for item in findings] == ["customer_name"], findings

    # A time said as "16:00" in the transcript matches "4 pm" in the summary.
    findings, score = check("Booked for 16:00 today.", {"appointment_time": "4 pm"})
    assert findings == [] and score == 100, (findings, score)

    # A number that only appears as a price is not a free pass for a phone.
    findings, _ = check("It costs 500 rs.", {"phone": "9876543210"})
    assert findings and findings[0]["field"] == "phone", findings
    print("all checks passed")


def main(argv):
    if "--selftest" in argv:
        selftest()
        return 0
    if len(argv) != 3:
        print(__doc__)
        return 2
    with open(argv[1], encoding="utf-8") as handle:
        transcript = handle.read()
    with open(argv[2], encoding="utf-8") as handle:
        summary = json.load(handle)
    print(report(transcript, summary))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
