# summary_guard

Checks an AI call summary against the call transcript, and flags the details
the caller never said.

CallMissed answers the call and writes a summary the business owner reads
instead of the recording. A summary that invents a price, a time, a phone
number or a name is worse than no summary: the owner acts on it.

This tool reads both and reports every claim the transcript does not support.

```
$ python3 summary_guard.py demo-transcript.txt demo-summary.json
2 unsupported claim(s). Score 60.
  price            500          the caller never said this amount
  phone            9876543210   this number is not in the transcript
```

## What it checks

| Field | What counts as supported |
| --- | --- |
| `appointment_time` | a clock time in the transcript, matched on a 24 hour clock, so "4 pm" matches "16:00" |
| `appointment_date` | a day word (today, tomorrow, a weekday) or a month-date pair in the transcript |
| `price` / `amount` / `fee` | the amount, after normalising `Rs`, `₹`, `1,200` and `1200` |
| `phone` / `callback_number` | the ten digit number, with or without +91 and spacing |
| `customer_name` | every word of the name appears in what the caller said |

The score is the share of claims the transcript supports, so a summary with
nothing to check scores 100 and one that invents half its fields scores low.

## Why it is built this way

The comparison happens on normalised text, not on model output, so the same
transcript and summary always give the same answer. Times are compared as
values rather than strings, which is what lets "4 pm" in a summary match
"16:00" in a transcript. Numbers are compared after thousands separators and
currency words are stripped, because "Rs 1,200" and "1200" are the same price.

No dependencies: Python 3 standard library only.

## Run it

```
python3 summary_guard.py transcript.txt summary.json
python3 summary_guard.py --selftest
```

The self-test covers a clean summary, a summary with an invented price and
phone, an invented name, a time written two different ways, and a price that
must not pass as a phone number.

## Where this would go in the product

Every summary CallMissed sends could pass through this before it reaches the
owner, and anything unsupported could be shown as "not in the recording"
instead of silently trusted. The same check runs on the transcript, so it costs
nothing extra per call.

Built by Deepak Adhikari.
