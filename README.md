# Crypto Market Intelligence

Independent research portfolio by Maciek Ładno. An evidence-backed comparison of cryptocurrency services, data quality, market liquidity, settled funding and public blockchain activity. The product is descriptive research. It does not generate forecasts, trading signals or orders.

**[Interactive public report](https://macieklad777.github.io/Crypto-Market-Intelligence/)** · [Full research report](https://macieklad777.github.io/Crypto-Market-Intelligence/research-report.pdf) · [Executive brief](https://macieklad777.github.io/Crypto-Market-Intelligence/executive-brief.pdf) · [Research evidence](research/) · [Scheduled collection](.github/workflows/research.yml)

## Architecture

A sustained GitHub-hosted Actions controller checks the repository every 90 seconds and dispatches collection for an unobserved UTC hour, with a scheduled recovery workflow. The controller queues a successor before the runner expires and stops at 72 complete hourly samples. The original scheduled collector remains a fallback and returns to one sample per six-hour UTC slot after the target is met. Once a slot has a complete scheduled or dispatched cloud sample, subsequent automated invocations skip collection. Each recorded observation retains its source, UTC time, response status and, where available, hash. A versioned JSON history and static report are produced without a desktop, database server or secrets. The dashboard reads `docs/data.json`; data can also be imported into Power BI. A failed endpoint remains visible in the log. The formal benchmark began 2026-12-20 15:00 UTC and targets 72 distinct hourly samples × 46 attempted source checks, including explicit failed attempts. GitHub cron missed some hours in the original window; those gaps are recorded, and collection continues until all 72 samples have been obtained. The projected completion time assumes no further missing hours. The already recorded complete cloud sample at 15:14 UTC is included in the first hour. Deployment and local test runs are retained separately. The public dataset contains a `benchmark` ledger with selected runs, missing elapsed slots, per-endpoint P50/P95 and symbol coverage, and per-source asset freshness and price-deviation summaries. A missed slot is recorded without fabricating a recovery observation. The selected benchmark runs remain in the archive after the rolling operational history advances. The short-duration sample describes observed availability, with gaps explicitly reported.

## Research modules

* Regional landscape: 17 providers and wallet products, 42 separately sourced feature observations, selected legal operators and ESMA register matches for Poland, Germany and Czechia.
* Costs: public schedule components for standard amounts (100, 1,000, 5,000 PLN, translated using NBP's dated EUR reference) and same-snapshot USDC/EUR order-book buy/sell cost estimates. An account/order preview is needed for complete end-to-end corridors; no prices or fees are invented. The dashboard marks component estimates separately from unavailable quotes.
* API quality: observed HTTP results, latency, response hashes, asset coverage, source timestamp age and deviation versus the median of available aggregate sources. The median is a descriptive reference and is not ground truth. Provider-specific timestamp differences are explicit. Raw market API responses and aggregator prices are not redistributed.
* Public service QA: 33 browser test cases across Kanga Exchange, OKX Europe, Coinbase, Crypto.com and Bybit EU, including a mobile-sized viewport. The evidence log records successful, blocked, incomplete and failed outcomes, including a corrected fee transcription and a responsive-layout finding. No authenticated account tests or financial transactions were performed.
* Spot markets: calculated spread, finite-depth book liquidity, hypothetical purchase slippage and historical daily return/risk metrics. USD and USDT quote books are distinct. A truncated book provides only a lower bound for depth.
* Perpetual markets: historical settled funding rates from OKX and Hyperliquid and USD-normalized open-interest snapshots. No future rates are included.
* Blockchain: finalized Ethereum USDC event window, transfer count, token volume and address count, plus a traceable transaction. Address counts are not user counts. DeFi protocol change metrics from DefiLlama. The March 2023 USDC depeg case uses verified primary statements, 95 historical hourly Bitstamp candles and three matched 20-block Ethereum transfer samples (`case_study.py` and `research/case_study.json`).

Initial evidence from the original three-provider study on 14 November 2026 is preserved in `research/`. Each current request is read-only, including Ethereum JSON-RPC and the Hyperliquid info endpoint. No private accounts, client information or transactions are used.

## Reproduce locally

Python 3.11+ with standard library only:

```sh
python -m unittest discover -s tests -v
python collect.py
python analyze.py
python -m pip install reportlab==4.4.0
python research_report.py
python -m http.server 8000 --directory docs
```

The observation archive retains the latest 120 runs and Git retains prior versions. Every scheduled job is serialized. Source access and regional product availability may change. The report displays the original research dates alongside automated collection dates. Product-level and jurisdiction-specific legal status must be checked against the responsible authority and product agreement.

`analyze.py` generates versioned SQLite and CSV datasets and reproducible research views (`research/queries.sql`). `research_report.py` renders a dated full research report and two-page executive brief automatically. The Power BI project in `report/` connects to the same public JSON feed; `build_powerbi.py` regenerates its nine-page PBIP/PBIR/TMDL source. The cloud-hosted web report operates independently of Power BI Desktop or Service.

## Source use

Attribution and source links are attached to research observations. Public exports include derived descriptive measures and public register/fee information, not bulk third-party response payloads. Official [ESMA register](https://www.esma.europa.eu/esmas-activities/digital-finance-and-innovation/markets-crypto-assets-regulation-mica), [NBP](https://api.nbp.pl/en.html), [CoinGecko](https://www.coingecko.com/en/api), [CoinMarketCap](https://coinmarketcap.com/api/), [CoinPaprika](https://docs.coinpaprika.com/), [CoinLore](https://www.coinlore.com/cryptocurrency-data-api), [Kraken](https://docs.kraken.com/), [Coinbase](https://docs.cdp.coinbase.com/exchange/), [Binance](https://developers.binance.com/en/docs/products/spot/rest-api), [OKX](https://www.okx.com/docs-v5/en/), [Bybit](https://bybit-exchange.github.io/docs/v5/intro), [Hyperliquid](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api), [DefiLlama](https://api-docs.defillama.com/) and [PublicNode](https://ethereum-rpc.publicnode.com).

This independent portfolio records observations and research limitations. It is not a recommendation to purchase assets or use a platform.
