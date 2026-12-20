-- Reproducible descriptive analysis. SQLite views over versioned observation tables.
CREATE VIEW api_source_summary AS
SELECT provider, count(*) AS requests,
       sum(CASE WHEN status = 'passed' THEN 1 ELSE 0 END) AS passed,
       avg(CASE WHEN status = 'passed' THEN 1.0 ELSE 0.0 END) AS pass_rate,
       avg(elapsed_ms) AS mean_elapsed_ms
FROM checks GROUP BY provider;

CREATE VIEW region_summary AS
SELECT country, count(*) AS researched,
       sum(CASE WHEN status = 'listed' THEN 1 ELSE 0 END) AS listed
FROM registry GROUP BY country;

CREATE VIEW fee_comparison AS
SELECT provider, stage, input_pln, documented_fee_pln, fee_pct, status, checked, source
FROM fee_scenarios ORDER BY stage, input_pln, documented_fee_pln;

CREATE VIEW source_price_consistency AS
SELECT asset, provider, count(*) AS observations, avg(abs(deviation_bps)) AS mean_abs_deviation_bps,
       avg(CASE WHEN age_seconds >= 0 THEN age_seconds END) AS mean_observed_age_seconds
FROM price_quality GROUP BY asset, provider;

CREATE VIEW liquidity_comparison AS
SELECT provider, asset, quote, count(*) AS observations, avg(spread_bps) AS mean_spread_bps,
       avg(buy_slippage_bps_1000) AS mean_buy_slippage_bps_1000
FROM liquidity GROUP BY provider, asset, quote;
