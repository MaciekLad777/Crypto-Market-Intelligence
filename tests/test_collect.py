import unittest
from datetime import timedelta
from collect import book_metrics, fee_scenarios, historical_metrics, NOW, price_quality


class ResearchCalculations(unittest.TestCase):
    def test_book_depth_and_partial_fill(self):
        row = book_metrics([[99, 2], [98, 3]], [[101, 2], [102, 3]])
        self.assertAlmostEqual(row['spread_bps'], 200)
        self.assertIsNone(row['buy_slippage_bps_1000'])
        self.assertTrue(row['depth_complete_05'])
        self.assertAlmostEqual(row['buy_slippage_bps_100'], 100)

    def test_crossed_book_rejected(self):
        with self.assertRaises(ValueError):
            book_metrics([[101, 1]], [[100, 1]])

    def test_minimum_and_maximum_fee(self):
        row = dict(provider='sample', stage='withdrawal', currency='PLN', percent=1, flat=0,
                   min_fee=5, max_fee=30, minimum=None, checked='test', source='test', scope='test')
        values = fee_scenarios([row], [])
        self.assertEqual([x['documented_fee_pln'] for x in values], [5,10,30])
        row['minimum'] = 1000
        self.assertEqual(fee_scenarios([row], [])[0]['status'], 'below published minimum')

    def test_completed_history_metrics(self):
        days = [((NOW.date()-timedelta(days=31-i)).isoformat(),100+i) for i in range(31)]
        result = historical_metrics(days)
        self.assertAlmostEqual(result['return_30d'], .30)
        self.assertEqual(result['max_drawdown_30d'], 0)
        with self.assertRaises(ValueError):
            historical_metrics(days[:-1])

    def test_price_comparison_privacy(self):
        row = dict(asset='BTC', observed_at=NOW.isoformat(), source='test', price_time=None, timestamp_kind='unavailable')
        res = price_quality([dict(row, provider='A',price=100),dict(row,provider='B',price=102)])
        self.assertEqual(len(res),2)
        self.assertNotIn('price',res[0])
        self.assertEqual(res[0]['comparable_sources'],2)
        self.assertIsNone(res[0]['age_seconds'])


if __name__ == '__main__':
    unittest.main()
