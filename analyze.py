"""Build a portable SQL analysis layer and export reproducible CSV research tables."""
import csv
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).parent
SQL = ROOT / 'research' / 'queries.sql'


def build():
    payload = json.loads((ROOT/'docs/data.json').read_text(encoding='utf-8'))
    history = json.loads((ROOT/'data/history.json').read_text(encoding='utf-8'))
    exports = ROOT/'docs'/'exports'; exports.mkdir(exist_ok=True)
    db_file = ROOT/'data'/'research.sqlite3'
    temporary = db_file.with_suffix('.tmp')
    if temporary.exists():
        temporary.unlink()
    con = sqlite3.connect(temporary)
    selected_runs=set(payload.get('benchmark',{}).get('selected_runs',[]))
    schema = {
        'providers':payload['providers'],
        'features':payload['features'],
        'service_qa':payload.get('service_qa',[]),
        'registry':payload['latest']['registry'],
        'fee_scenarios':payload['latest']['fee_scenarios'],
        'checks':[dict(r,benchmark_selected=h['run'] in selected_runs) for h in history for r in h['checks']],
        'price_quality':[dict(r,run=h['run'],benchmark_selected=h['run'] in selected_runs) for h in history for r in h['price_quality']],
    }
    for kind in sorted({x['kind'] for h in history for x in h['observations']}):
        schema[kind]=[r for h in history for r in h['observations'] if r['kind']==kind]
    if payload.get('case_study'):
        schema['case_price_deviation']=payload['case_study']['candles']
        schema['case_block_windows']=payload['case_study']['windows']
        schema['case_chronology']=payload['case_study']['chronology']
    for name,rows in schema.items():
        path=exports/f'{name}.csv'
        columns = list(dict.fromkeys(k for row in rows for k in row))
        if not columns and path.exists():
            with path.open(encoding='utf-8',newline='') as previous:
                columns=next(csv.reader(previous),[])
        if not columns:
            continue
        definitions = []
        for col in columns:
            values = [r[col] for r in rows if r.get(col) is not None]
            dtype = 'REAL' if any(isinstance(v,float) for v in values) else 'INTEGER' if values and all(isinstance(v,(bool,int)) for v in values) else 'TEXT'
            definitions.append(f'"{col}" {dtype}')
        con.execute(f'CREATE TABLE "{name}" ({", ".join(definitions)})')
        con.executemany(f'INSERT INTO "{name}" VALUES ({", ".join("?" for _ in columns)})', [[r.get(c) for c in columns] for r in rows])
        with path.open('w',newline='',encoding='utf-8') as file:
            writer=csv.DictWriter(file,fieldnames=columns);writer.writeheader();writer.writerows(rows)
    con.executescript(SQL.read_text(encoding='utf-8'))
    summary = con.execute('SELECT provider, requests, passed, pass_rate FROM api_source_summary ORDER BY provider').fetchall()
    assert sum(x[1] for x in summary)==len(schema['checks'])
    con.commit();con.close();temporary.replace(db_file)
    print(f'Created {len(schema)} relational datasets and public CSV exports.')


if __name__=='__main__':
    build()
