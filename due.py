#!/usr/bin/env python3
"""Is a scheduled camera check due now?  due.py [--now 2026-12-24T15:00+08:00]   exit 0 = run, 1 = skip; prints why.
The check slots are Mon 09:00, Tue 11:40, Thu 15:00 and Fri 17:25 (Taipei): one inside each weekday timing band the page
is used in. Since 2026-12-22 a slot runs only
  - once a month: the slot whose turn it is this month (they take turns month by month), on its first weekday of the month
    (the 1st-7th) - so that a broken check (stream format changed, camera moved) is noticed within a month;
  - after the official timetable changed: every slot in the 7 days from recheck.json's "from" date, i.e. each band once.
    parse_plan.py writes that date whenever a timetable's content changes (it also resets the camera corrections).
Used by .github/workflows/check.yml (scheduled runs) and by the VPS cron's ensure-check.sh. A manual run is never gated."""
import datetime, json, os, sys
D = os.path.dirname(os.path.abspath(__file__))
TZ = datetime.timezone(datetime.timedelta(hours=8))
SLOTS = {0: 'Mon 09:00', 1: 'Tue 11:40', 3: 'Thu 15:00', 4: 'Fri 17:25'}     # weekday -> slot, in turn order

def due(now, recheck_from=None):
    slot = SLOTS.get(now.weekday())
    if slot is None: return False, 'no check slot on this weekday'
    if recheck_from is not None and 0 <= (now.date() - recheck_from).days < 7:
        return True, f'{slot}: timetable changed, rechecking every band in the 7 days from {recheck_from}'
    turn = list(SLOTS.values())[(now.year * 12 + now.month - 1) % len(SLOTS)]
    if slot == turn and now.day <= 7: return True, f'{slot}: this month\'s check'
    return False, f'{slot}: not due (this month\'s check is {turn} in the first week)'

if __name__ == '__main__':
    now = datetime.datetime.fromisoformat(sys.argv[sys.argv.index('--now') + 1]) if '--now' in sys.argv else datetime.datetime.now(TZ)
    now = now.astimezone(TZ); p = os.path.join(D, 'recheck.json')
    rf = datetime.date.fromisoformat(json.load(open(p))['from']) if os.path.exists(p) else None
    ok, why = due(now, rf); print(why); sys.exit(0 if ok else 1)
