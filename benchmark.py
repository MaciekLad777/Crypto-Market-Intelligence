"""Collect 72 distinct hourly cloud samples; keep elapsed gaps and failures visible."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import hashlib
import json
import math
import os
import statistics
import sys

ROOT = Path(__file__).parent
START = datetime(2026, 12, 20, 15, tzinfo=timezone.utc)
SLOT = timedelta(hours=1)
TOTAL = 72
END = START + TOTAL * SLOT
REQUESTS = 46
PROTOCOL = 2


def utc(value):
    return datetime.fromisoformat(value.replace('Z', '+00:00')).astimezone(timezone.utc)


def slot_start(dt):
    dt = dt.astimezone(timezone.utc)
    return dt.replace(minute=0, second=0, microsecond=0)


def endpoint_id(provider, kind, url, body=None):
    stable_body = {k:v for k,v in (body or {}).items() if k != 'startTime'}
    identity = json.dumps([provider, kind, url, stable_body], sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(identity.encode()).hexdigest()[:20]


def complete(entry):
    checks = entry.get('checks', [])
    ids = {x.get('endpoint_id') for x in checks}
    return (entry.get('protocol_version') == PROTOCOL and len(checks) == REQUESTS
            and len(ids) == REQUESTS and None not in ids
            and all(x.get('status') in ('passed', 'failed') and x.get('request_id') for x in checks))


def qualified(entry):
    return (entry.get('environment') == 'github_actions'
            and entry.get('trigger') in ('schedule', 'workflow_dispatch') and complete(entry))


def selected_entries(history):
    """First 72 qualified hourly observations, including complete all-failure samples."""
    chosen = {}
    for entry in sorted(history, key=lambda x:x['run']):
        if qualified(entry):
            slot = slot_start(utc(entry['run']))
            if START <= slot:
                chosen.setdefault(slot, entry)
                if len(chosen) == TOTAL:
                    break
    return chosen


def should_collect(history, event, now):
    if event != 'schedule':
        return True
    benchmark_active = now >= START and len(selected_entries(history)) < TOTAL
    def collection_slot(dt):
        hour=slot_start(dt)
        if benchmark_active:
            return hour
        return hour.replace(hour=hour.hour // 6 * 6)
    slot = collection_slot(now)
    return not any(qualified(e) and collection_slot(utc(e['run'])) == slot for e in history)


def retain_history(history, entry):
    rows = sorted([h for h in history if h['run'] != entry['run']] + [entry], key=lambda x:x['run'])
    selected = selected_entries(rows)
    for slot, sample in selected.items():
        assigned=slot.isoformat()
        for record in [sample]+sample.get('checks',[])+sample.get('observations',[])+sample.get('price_quality',[]):
            old_slot=record.get('benchmark_slot')
            if old_slot and old_slot!=assigned:
                record.setdefault('previous_benchmark_slot',old_slot)
            record['benchmark_slot']=assigned
    protected = {e['run'] for e in selected.values()}
    protected.update(e['run'] for e in rows[-120:])
    return [e for e in rows if e['run'] in protected]


def p95(values):
    return sorted(values)[math.ceil(len(values)*.95)-1] if values else None


def summary(history, now):
    selected = selected_entries(history)
    complete_benchmark = len(selected) == TOTAL
    current = max(START, slot_start(now))
    if complete_benchmark:
        window_end = max(selected) + SLOT
    else:
        next_slot = current + SLOT if current in selected else current
        window_end = max(END, next_slot + (TOTAL - len(selected))*SLOT)
    slots = []
    for i in range((window_end-START)//SLOT):
        start = START + i*SLOT
        observed = selected.get(start)
        status = 'collected' if observed else 'missing' if start+SLOT <= now else 'open' if start <= now else 'upcoming'
        slots.append(dict(slot_start=start.isoformat(), slot_end=(start+SLOT).isoformat(), status=status,
                          run=observed['run'] if observed else None,
                          requests=len(observed['checks']) if observed else 0,
                          passed=sum(r['status']=='passed' for r in observed['checks']) if observed else 0))
    endpoints = {}
    price_groups = {}
    for entry in selected.values():
        for row in entry['checks']:
            endpoints.setdefault(row['endpoint_id'], []).append(row)
        for row in entry.get('price_quality', []):
            price_groups.setdefault((row['provider'],row['asset']), []).append(row)
    endpoint_summary=[]
    for key, rows in sorted(endpoints.items()):
        first=rows[0]; elapsed=[r['elapsed_ms'] for r in rows if r.get('elapsed_ms') is not None]
        expected=sum(r.get('expected_asset_count') or 0 for r in rows)
        returned=sum(r.get('covered_asset_count') or 0 for r in rows)
        endpoint_summary.append(dict(endpoint_id=key,provider=first['provider'],kind=first['kind'],source=first['source'],
              request_scope=first.get('request_scope'),requests=len(rows),passed=sum(r['status']=='passed' for r in rows),
              p50_elapsed_ms=statistics.median(elapsed) if elapsed else None,p95_elapsed_ms=p95(elapsed),
              expected_asset_observations=expected,covered_asset_observations=returned,
              asset_coverage=returned/expected if expected else None))
    price_summary=[]
    for (provider,asset),rows in sorted(price_groups.items()):
        age=[r['age_seconds'] for r in rows if r.get('age_seconds') is not None and r['age_seconds']>=0]
        deviation=[abs(r['deviation_bps']) for r in rows if r.get('deviation_bps') is not None]
        price_summary.append(dict(provider=provider,asset=asset,observations=len(rows),
            valid_timestamp_count=len(age),p50_age_seconds=statistics.median(age) if age else None,p95_age_seconds=p95(age),
            p50_abs_deviation_bps=statistics.median(deviation) if deviation else None,p95_abs_deviation_bps=p95(deviation)))
    return dict(protocol_version=PROTOCOL,window_start=START.isoformat(),window_end=window_end.isoformat(),
                original_window_end=END.isoformat(), completed=complete_benchmark,
                window_end_is_estimate=not complete_benchmark,
                as_of=now.isoformat(),slot_hours=int(SLOT.total_seconds()/3600),planned_slots=TOTAL,collected_slots=len(selected),
                missing_elapsed_slots=sum(s['status']=='missing' for s in slots),
                expected_requests=TOTAL*REQUESTS,observed_requests=sum(s['requests'] for s in slots),
                selected_runs=[e['run'] for e in selected.values()],slots=slots,endpoints=endpoint_summary,price_by_asset=price_summary)


if __name__ == '__main__':
    history=json.loads((ROOT/'data/history.json').read_text(encoding='utf-8'))
    if len(sys.argv)>1 and sys.argv[1]=='gate':
        event = 'schedule' if os.getenv('BENCHMARK_DRIVER') == 'true' else os.getenv('GITHUB_EVENT_NAME','local')
        collect=should_collect(history,event,datetime.now(timezone.utc))
        print(f'collect={str(collect).lower()}')
        if os.getenv('GITHUB_OUTPUT'):
            with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as stream:
                stream.write(f'collect={str(collect).lower()}\n')
    else:
        print(json.dumps(summary(history,datetime.now(timezone.utc)),indent=2))
