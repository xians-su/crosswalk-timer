#!/bin/bash
# When the scheduled camera check runs (due.py):  bash tests/due.test.sh
# FAIL looks like: a slot that should run printing "not due", or more/fewer than one run in a month without a timetable change.
set -e; cd "$(dirname "$0")/.."
python3 - <<'PY'
import datetime, due
TZ = due.TZ; d = datetime.date
def runs(y, m, rf=None):
    out = []
    for day in range(1, 32):
        try: t = datetime.datetime(y, m, day, 12, tzinfo=TZ)
        except ValueError: break
        if due.due(t, rf)[0]: out.append(t.strftime('%a %d'))
    return out
# no timetable change: exactly one check a month, the slots taking turns month by month
seen = []
for y, m in [(2026, 12), (2027, 1), (2027, 2), (2027, 3), (2027, 4)]:
    r = runs(y, m, d(2026, 1, 1)); assert len(r) == 1 and int(r[0][4:]) <= 7, (y, m, r); seen.append(r[0][:3])
assert seen[:4] == ['Fri', 'Mon', 'Tue', 'Thu'] and seen[4] == seen[0], seen
print('ok   one check a month, taking turns:', seen)
# timetable changed on Tue 2026-12-22: every slot once in the next 7 days, plus the monthly one
r = runs(2026, 12, d(2026, 12, 22)); assert r == ['Fri 04', 'Tue 22', 'Thu 24', 'Fri 25', 'Mon 28'], r
print('ok   after a timetable change every weekday band is checked once:', r)
assert not due.due(datetime.datetime(2026, 12, 23, 12, tzinfo=TZ), d(2026, 12, 22))[0]       # Wednesday: no slot
assert not due.due(datetime.datetime(2026, 12, 29, 12, tzinfo=TZ), d(2026, 12, 22))[0]       # the 8th day: over
print('ok   no check on a day without a slot, nor after the 7 days')
PY
python3 due.py --now 2026-12-24T15:00+08:00 | grep -q 'timetable changed' || { echo 'FAIL due.py command line'; exit 1; }
echo 'ok   due.py reads recheck.json'
