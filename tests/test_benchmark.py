from datetime import timedelta
import unittest
from unittest.mock import patch
import io
import json
from benchmark import START, END, SLOT, REQUESTS, PROTOCOL, TOTAL, endpoint_id, should_collect, selected_entries, summary, retain_history
from collect import get_json, jobs, price_row, cmc


def sample(time, trigger='schedule', environment='github_actions', failed=False):
    return dict(run=time.isoformat(), environment=environment, trigger=trigger, protocol_version=PROTOCOL,
                checks=[dict(endpoint_id=str(i),request_id=f'{time.isoformat()}/{i}',status='failed' if failed else 'passed',provider='test',kind='test',source='public') for i in range(REQUESTS)],price_quality=[])


class BenchmarkReliability(unittest.TestCase):
    def test_schedule_deduplicates_and_retries_within_slot(self):
        first=START+timedelta(minutes=23)
        self.assertTrue(should_collect([], 'schedule',first))
        data=[sample(first,trigger='push'),sample(first+timedelta(minutes=2),environment='local')]
        self.assertTrue(should_collect(data,'schedule',first+timedelta(hours=1)))
        data.append(sample(first+timedelta(minutes=10),failed=True))
        self.assertFalse(should_collect(data,'schedule',first+timedelta(minutes=20)))
        self.assertTrue(should_collect(data,'schedule',START+SLOT))
        self.assertTrue(should_collect(data,'workflow_dispatch',first+timedelta(minutes=20)))
        # A missed hour extends the benchmark until the sample target is reached.
        after=END+timedelta(hours=3)
        self.assertTrue(should_collect([sample(after)],'schedule',after+timedelta(hours=1)))
        completed=[sample(START+i*SLOT) for i in range(TOTAL)]
        self.assertFalse(should_collect(completed+[sample(after)],'schedule',after+timedelta(hours=1)))
        self.assertTrue(should_collect(completed+[sample(after)],'schedule',after+timedelta(hours=6)))

    def test_window_counts_distinct_slots_and_keeps_failures(self):
        a=sample(START+timedelta(minutes=24),failed=True)
        b=sample(START+timedelta(minutes=40),trigger='workflow_dispatch')
        c=sample(START+2*SLOT+timedelta(minutes=1))
        invalid=sample(START+SLOT);invalid['checks'].pop()
        report=summary([a,b,c,invalid],START+3*SLOT)
        self.assertEqual(report['collected_slots'],2)
        self.assertEqual(report['missing_elapsed_slots'],1)
        self.assertEqual(report['observed_requests'],2*REQUESTS)
        self.assertEqual(report['slots'][0]['passed'],0)
        self.assertEqual(report['expected_requests'],TOTAL*REQUESTS)
        self.assertEqual(len(selected_entries([sample(END)])),1)
        self.assertFalse(report['completed'])
        self.assertEqual(report['window_end'],(END+SLOT).isoformat())
        later=[sample(END+SLOT*i) for i in range(125)]
        self.assertIn(a,retain_history([a]+later[:-1],later[-1]))
        self.assertEqual(len(selected_entries([a]+later)),TOTAL)
        final=summary([a]+later,END+126*SLOT)
        self.assertTrue(final['completed'])
        self.assertEqual(final['observed_requests'],TOTAL*REQUESTS)
        self.assertEqual(final['window_end'],(END+(TOTAL-1)*SLOT).isoformat())
        legacy=sample(START+timedelta(minutes=14));legacy['benchmark_slot']=(START-timedelta(hours=3)).isoformat()
        retained=retain_history([legacy],sample(START+SLOT))
        self.assertEqual(retained[0]['benchmark_slot'],START.isoformat())
        self.assertEqual(retained[0]['previous_benchmark_slot'],(START-timedelta(hours=3)).isoformat())

    def test_endpoint_identity_and_expected_coverage(self):
        self.assertEqual(endpoint_id('v','funding','https://v',{'coin':'BTC','startTime':1}),endpoint_id('v','funding','https://v',{'coin':'BTC','startTime':2}))
        self.assertNotEqual(endpoint_id('v','funding','https://v',{'coin':'BTC'}),endpoint_id('v','funding','https://v',{'coin':'ETH'}))
        planned=list(jobs())
        self.assertEqual(len(planned),REQUESTS-2)
        self.assertEqual(len({endpoint_id(x[0],x[1],x[2],x[4] if len(x)>4 else None) for x in planned}),REQUESTS-2)
        payload=io.BytesIO(json.dumps([{'asset':'BTC','price':100}]).encode());payload.status=200
        with patch('urllib.request.urlopen',return_value=payload):
            check,records=get_json('v','aggregate_price','https://v',lambda x:x,None,('BTC','ETH'))
        self.assertEqual(check['status'],'passed')
        self.assertEqual(check['covered_asset_count'],1)
        self.assertFalse(check['coverage_complete'])
        self.assertEqual(check['expected_asset_count'],2)
        self.assertEqual(len(records),1)
        self.assertEqual(price_row('BTC',100,'bad-date')['timestamp_kind'],'invalid')
        response={'status':{'error_code':0,'timestamp':'2026-12-20T15:00:00Z'},'data':[{'symbol':'BTC','quotes':[{'symbol':'USD','price':100,'last_updated':'2026-12-20T14:59:00Z'}]},{'symbol':'ETH','quotes':[{'symbol':'USD','price':200}]}]}
        parsed=cmc(response)
        self.assertEqual(parsed[0]['price_time'],'2026-12-20T14:59:00+00:00')
        self.assertIsNone(parsed[1]['price_time'])


if __name__=='__main__': unittest.main()
