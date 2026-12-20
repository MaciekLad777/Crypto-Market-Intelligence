"""Read-only market research. No account, order, forecast or private data."""
from __future__ import annotations

import concurrent.futures
import csv
import hashlib
import io
import json
import math
import os
import statistics
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from benchmark import endpoint_id, retain_history, summary, slot_start, PROTOCOL, REQUESTS

ROOT = Path(__file__).parent
ASSETS = {'BTC': ('bitcoin', 'btc-bitcoin', 90), 'ETH': ('ethereum', 'eth-ethereum', 80),
          'SOL': ('solana', 'sol-solana', 48543), 'BNB': ('binancecoin', 'bnb-binance-coin', 2710),
          'XRP': ('ripple', 'xrp-xrp', 58), 'ADA': ('cardano', 'ada-cardano', 257),
          'DOGE': ('dogecoin', 'doge-dogecoin', 2), 'AVAX': ('avalanche-2', 'avax-avalanche', 44883),
          'USDC': ('usd-coin', 'usdc-usd-coin', 33285), 'USDT': ('tether', 'usdt-tether', 518)}
NOW = datetime.now(timezone.utc)
RUN = NOW.isoformat(timespec='seconds')
ENVIRONMENT = 'github_actions' if os.environ.get('GITHUB_ACTIONS')=='true' else 'local'
TRIGGER = os.environ.get('GITHUB_EVENT_NAME','local') if ENVIRONMENT=='github_actions' else 'local'
INITIAL_CLOUD_RUNS = {'2026-12-20T00:48:01+00:00','2026-12-20T01:03:24+00:00','2026-12-20T01:06:23+00:00'}


def finite(value):
    n = float(value)
    if not math.isfinite(n):
        raise ValueError('Non-finite number')
    return n


def iso_epoch(value, ms=False):
    return datetime.fromtimestamp(finite(value) / (1000 if ms else 1), timezone.utc).isoformat()


def get_json(provider, kind, url, parse, body=None, expected_assets=None):
    start = time.perf_counter()
    stamp = datetime.now(timezone.utc).isoformat()
    key = endpoint_id(provider, kind, url, body)
    expected = set(expected_assets or ())
    scope = json.dumps({k:v for k,v in (body or {}).items() if k != 'startTime'},sort_keys=True) if body else None
    meta = dict(provider=provider, kind=kind, source=url, observed_at=stamp, run=RUN,
                endpoint_id=key, request_id=f'{RUN}/{key}', request_scope=scope,
                expected_assets=','.join(sorted(expected)) or None, expected_asset_count=len(expected) or None,
                returned_assets=None, covered_asset_count=0 if expected else None,coverage_complete=False if expected else None,
                http=None, status='failed', elapsed_ms=None, sha256=None, records=0, error=None)
    try:
        req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None,
                                     headers={'User-Agent': 'Independent-Crypto-Market-Research/1.0', 'Accept': 'application/json', 'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=22) as response:
            raw = response.read(12_000_000)
            meta['http'] = response.status
        meta['received_at'] = datetime.now(timezone.utc).isoformat()
        meta['response_elapsed_ms'] = round((time.perf_counter()-start)*1000)
        meta['sha256'] = hashlib.sha256(raw).hexdigest()
        data = parse(json.loads(raw))
        if not data:
            raise ValueError('No valid records returned')
        returned = {row['asset'] for row in data if row.get('asset')}
        if kind=='aggregate_price' and len(returned)!=len(data):
            raise ValueError('Duplicate or missing asset identity in aggregate response')
        if returned: meta['returned_assets'] = ','.join(sorted(returned))
        if expected:
            meta.update(covered_asset_count=len(returned & expected), coverage_complete=expected <= returned)
        meta.update(status='passed', records=len(data))
        return meta, data
    except urllib.error.HTTPError as error:
        meta.update(http=error.code, error=f'HTTP {error.code}', received_at=datetime.now(timezone.utc).isoformat())
    except (ValueError, KeyError, TypeError, IndexError, OSError, urllib.error.URLError) as error:
        meta['error'] = str(error)[:180]
    finally:
        meta['elapsed_ms'] = round((time.perf_counter() - start) * 1000)
        meta['finished_at'] = datetime.now(timezone.utc).isoformat()
    return meta, []


def price_row(symbol, value, timestamp=None, timestamp_kind='price'):
    value = finite(value)
    if value <= 0:
        raise ValueError('Non-positive price')
    if timestamp:
        try:
            parsed = datetime.fromisoformat(timestamp.replace('Z','+00:00'))
            if parsed.tzinfo is None: raise ValueError('Missing timezone')
            timestamp = parsed.astimezone(timezone.utc).isoformat()
        except (ValueError,TypeError,AttributeError):
            timestamp=None; timestamp_kind='invalid'
    return dict(asset=symbol, price=value, price_time=timestamp, timestamp_kind=timestamp_kind)


def gecko(data):
    return [price_row(s, data[a[0]]['usd'], iso_epoch(data[a[0]]['last_updated_at']))
            for s, a in ASSETS.items() if a[0] in data and 'usd' in data[a[0]] and 'last_updated_at' in data[a[0]]]


def cmc(data):
    if str(data['status']['error_code']) != '0':
        raise ValueError('Provider returned an error')
    rows = []
    for asset in data['data']:
        if asset['symbol'] not in ASSETS:
            continue
        for quote in asset['quotes']:
            if quote['symbol'] == 'USD':
                timestamp=quote.get('last_updated') or asset.get('last_updated')
                rows.append(price_row(asset['symbol'],quote['price'],timestamp,'price' if timestamp else 'unavailable'))
    return rows


def paprika(data):
    return [price_row(data['symbol'], data['quotes']['USD']['price'], data['last_updated'])]


def lore(data):
    return [price_row(x['symbol'], x['price_usd'], None, 'unavailable') for x in data if x['symbol'] in ASSETS]


def book_metrics(bids, asks):
    bids = sorted([(finite(x[0]), finite(x[1])) for x in bids], reverse=True)
    asks = sorted([(finite(x[0]), finite(x[1])) for x in asks])
    if not bids or not asks or bids[0][0] <= 0 or asks[0][0] < bids[0][0] or any(p <= 0 or q <= 0 for p, q in bids + asks):
        raise ValueError('Invalid order book')
    mid = (bids[0][0] + asks[0][0]) / 2
    row = {'spread_bps': (asks[0][0] - bids[0][0]) / mid * 10000,
           'bid_levels': len(bids), 'ask_levels': len(asks)}
    for band in (0.005, 0.01):
        tag = '05' if band == 0.005 else '1'
        # A book truncated before a boundary gives a lower bound, never a full-depth estimate.
        row['bid_depth_'+tag] = sum(p*q for p,q in bids if p >= mid*(1-band))
        row['ask_depth_'+tag] = sum(p*q for p,q in asks if p <= mid*(1+band))
        row['depth_complete_'+tag] = bids[-1][0] < mid*(1-band) and asks[-1][0] > mid*(1+band)
    for target in (100, 1000, 5000):
        remaining, units = target, 0.0
        for price, size in asks:
            spend = min(remaining, price * size)
            units += spend / price
            remaining -= spend
            if remaining < 1e-8:
                break
        row[f'buy_slippage_bps_{target}'] = (target / units / mid - 1) * 10000 if remaining < 1e-8 else None
    return row


def book_parser(venue, asset, quote, data):
    stamp = None
    if venue == 'Kraken':
        if data['error']:
            raise ValueError(str(data['error']))
        book = next(iter(data['result'].values()))
    elif venue == 'OKX':
        if data['code'] != '0':
            raise ValueError(data.get('msg', 'Provider error'))
        book = data['data'][0]
        stamp = iso_epoch(book['ts'], True)
    elif venue == 'Bybit':
        if data['retCode'] != 0:
            raise ValueError(data['retMsg'])
        d = data['result']
        book = {'bids': d['b'], 'asks': d['a']}
        stamp = iso_epoch(d['ts'], True)
    else:
        book = data
        stamp = book.get('time')
    return [dict(asset=asset, quote=quote, snapshot_time=stamp, **book_metrics(book['bids'], book['asks']))]


def corridor_book(venue, data):
    if venue=='Kraken':
        if data['error']:
            raise ValueError(str(data['error']))
        data=next(iter(data['result'].values()))
    elif venue=='OKX':
        if data['code']!='0':
            raise ValueError(data.get('msg','Provider error'))
        data=data['data'][0]
    book_metrics(data['bids'],data['asks'])
    return [dict(bids=data['bids'],asks=data['asks'])]


def corridor_costs(books, fx):
    conversion=next((x['pln_per_unit'] for x in fx if x['currency']=='EUR'),None)
    if not conversion:return []
    out=[]
    for book in books:
        bids=sorted([(finite(x[0]),finite(x[1])) for x in book['bids']],reverse=True)
        asks=sorted([(finite(x[0]),finite(x[1])) for x in book['asks']])
        for pln in (100,1000,5000):
            amount=pln/conversion;remaining=amount;units=0.0
            for price,size in asks:
                spend=min(remaining,price*size);units+=spend/price;remaining-=spend
                if remaining<1e-8:break
            to_sell=units; proceeds=0.0
            for price,size in bids:
                sold=min(to_sell,size);proceeds+=sold*price;to_sell-=sold
                if to_sell<1e-8:break
            complete=remaining<1e-8 and to_sell<1e-8
            out.append(dict(kind='stablecoin_book',provider=book['provider'],observed_at=book['observed_at'],run=RUN,
                            asset='USDC',quote='EUR',input_pln=pln,input_eur=amount,
                            roundtrip_spread_cost_pln=(amount-proceeds)*conversion if complete else None,
                            roundtrip_spread_bps=(1-proceeds/amount)*10000 if complete else None,
                            modeled_net_eur=proceeds if complete else None,status='book estimate' if complete else 'insufficient sampled depth',
                            source=book['source'],scope='Same-snapshot hypothetical buy and sell; trading, blockchain withdrawal, FX and bank charges excluded.'))
    return out


def historical_metrics(candles):
    candles = sorted(candles)
    days = [(d, finite(p)) for d,p in candles if d < NOW.date().isoformat() and finite(p) > 0]
    if len(days) < 31:
        raise ValueError('Insufficient completed history')
    if len({d for d,p in days}) != len(days):
        raise ValueError('Duplicate dates')
    recent = days[-31:]
    returns = [math.log(b[1]/a[1]) for a,b in zip(recent,recent[1:])]
    first_date = datetime.fromisoformat(recent[0][0]).date()
    last_date = datetime.fromisoformat(recent[-1][0]).date()
    if (last_date - first_date).days != 30:
        raise ValueError('Non-consecutive 30-day window')
    peak = recent[0][1]; drawdown = 0
    for _, price in recent:
        peak = max(peak, price)
        drawdown = min(drawdown, price/peak - 1)
    return dict(as_of=recent[-1][0], return_1d=recent[-1][1]/recent[-2][1]-1,
                return_7d=recent[-1][1]/recent[-8][1]-1, return_30d=recent[-1][1]/recent[0][1]-1,
                annualized_volatility_30d=statistics.stdev(returns)*math.sqrt(365), max_drawdown_30d=drawdown,
                sample_days=len(days))


def kraken_history(asset, data):
    if data['error']:
        raise ValueError(str(data['error']))
    candles = next(v for k,v in data['result'].items() if k != 'last')
    days = [(iso_epoch(x[0])[:10], x[4]) for x in candles]
    completed = [(iso_epoch(x[0])[:10], finite(x[4]), finite(x[6])) for x in candles if iso_epoch(x[0])[:10] < NOW.date().isoformat()]
    completed.sort()
    sample = completed[-31:]
    returns = {b[0]:math.log(b[1]/a[1]) for a,b in zip(sample,sample[1:])}
    volume_ratio = sample[-1][2]/statistics.median(x[2] for x in sample[:-1]) if statistics.median(x[2] for x in sample[:-1]) else None
    return [dict(asset=asset, quote='USD', volume_vs_30d_median=volume_ratio, returns_series=returns, **historical_metrics(days))]


def funding_okx(asset, data):
    if data['code'] != '0':
        raise ValueError(data['msg'])
    return [dict(asset=asset, instrument=asset+'-USDT-SWAP', settlement=iso_epoch(x['fundingTime'], True),
                 settled_funding_rate=finite(x['realizedRate']), quote='USDT') for x in data['data'] if x.get('realizedRate')]


def funding_hyper(asset, data):
    return [dict(asset=asset, instrument=asset+' perpetual', settlement=iso_epoch(x['time'], True),
                 settled_funding_rate=finite(x['fundingRate']), quote='USD') for x in data]


def open_interest_okx(asset, data):
    if data['code'] != '0':
        raise ValueError(data.get('msg','Provider error'))
    x = data['data'][0]
    return [dict(asset=asset, instrument=x['instId'], quote='USDT', open_interest_native=finite(x['oi']),
                 native_unit='contracts', open_interest_usd=finite(x['oiUsd']), base_open_interest=finite(x['oiCcy']),
                 snapshot_time=iso_epoch(x['ts'],True))]


def open_interest_hyper(data):
    meta, ctx = data
    result = []
    for instrument, x in zip(meta['universe'],ctx):
        if instrument['name'] not in ('BTC','ETH'):
            continue
        units = finite(x['openInterest']); price = finite(x['markPx'])
        result.append(dict(asset=instrument['name'],instrument=instrument['name']+' perpetual',quote='USD',
                           open_interest_native=units,native_unit='base asset',open_interest_usd=units*price,
                           base_open_interest=units,snapshot_time=None))
    return result


def defi(data):
    selected = {'Aave V3', 'Lido', 'Uniswap V3', 'Uniswap V2', 'Compound V3'}
    return [dict(protocol=x['name'], category=x.get('category'), chain_count=len(x.get('chains', [])),
                 tvl_change_1d=x.get('change_1d'), tvl_change_7d=x.get('change_7d'), tvl_change_1m=x.get('change_1m'),
                 project_url=x.get('url')) for x in data if x['name'] in selected]


def nbp(data):
    x = data['rates'][0]
    return [dict(currency=data['code'], pln_per_unit=finite(x['mid']), effective_date=x['effectiveDate'])]


def rpc(method, params):
    url = 'https://ethereum-rpc.publicnode.com'
    req = urllib.request.Request(url, data=json.dumps({'jsonrpc':'2.0','id':1,'method':method,'params':params}).encode(),
                                 headers={'Content-Type':'application/json', 'User-Agent':'Independent-Crypto-Market-Research/1.0'})
    with urllib.request.urlopen(req, timeout=25) as response:
        value = json.load(response)
    if 'error' in value:
        raise ValueError(str(value['error']))
    return value['result']


def chain_data():
    # Public event logs from finalized blocks. Addresses remain in-memory.
    head = rpc('eth_getBlockByNumber', ['finalized', False])
    end = int(head['number'], 16); start = end - 99
    token = '0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48'
    topic = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
    logs = rpc('eth_getLogs', [{'fromBlock':hex(start),'toBlock':hex(end),'address':token,'topics':[topic]}])
    values = [int(x['data'], 16)/1e6 for x in logs if len(x['topics']) == 3 and not x.get('removed')]
    addresses = {t for x in logs if len(x['topics']) == 3 for t in x['topics'][1:] if int(t,16) != 0}
    volume = sum(values)
    return [dict(chain='Ethereum', asset='USDC', start_block=start, end_block=end,
                 end_time=iso_epoch(int(head['timestamp'],16)), transfer_count=len(values), distinct_addresses=len(addresses),
                 token_volume=volume, top10_transfer_share=sum(sorted(values, reverse=True)[:10])/volume if volume else None,
                 example_tx=logs[0]['transactionHash'] if logs else None,
                 source='https://ethereum-rpc.publicnode.com', token_contract=token,
                 evidence_sha256=hashlib.sha256(json.dumps(logs,sort_keys=True).encode()).hexdigest())]


def registry(providers):
    url = 'https://www.esma.europa.eu/sites/default/files/2024-12/CASPS.csv'
    req = urllib.request.Request(url, headers={'User-Agent':'Independent-Crypto-Market-Research/1.0'})
    with urllib.request.urlopen(req,timeout=30) as response:
        raw = response.read(10_000_000)
    records = list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
    if not records or 'ae_lei_name' not in records[0]:
        raise ValueError('ESMA register schema changed')
    output = []
    for provider in providers:
        matches = [r for r in records if r['ae_lei_name'].strip().casefold() == provider['operator'].casefold()]
        for country in ('PL','DE','CZ'):
            qualifying = [r for r in matches if not r['ac_authorisationEndDate'].strip() and (country==r['ae_homeMemberState'] or country in {x.strip() for x in r['ac_serviceCode_cou'].split('|')})]
            record = qualifying[0] if qualifying else (matches[0] if matches else None)
            output.append(dict(provider=provider['provider'], operator=provider['operator'], country=country,
                               status='listed' if qualifying else 'not established', home_country=record['ae_homeMemberState'] if record else None,
                               lei=record['ae_lei'] if record else None, registration_date=record['ac_authorisationNotificationDate'] if record else None,
                               source=url, observed_at=RUN, source_sha256=hashlib.sha256(raw).hexdigest(),
                               interpretation='Register entry for operator/country; individual product eligibility was not tested.'))
    return output


def fee_scenarios(fees, fx):
    eur = next((r['pln_per_unit'] for r in fx if r['currency']=='EUR'), None)
    out = []
    for f in fees:
        for pln in (100,1000,5000):
            amount = pln/eur if f['currency']=='EUR' and eur else pln if f['currency']=='PLN' else None
            flag = 'component estimate only'
            cost = None
            if amount is None or f['percent'] is None or f['flat'] is None:
                flag = 'account quote required'
            elif f.get('minimum') is not None and amount < f['minimum']:
                flag = 'below published minimum'
            else:
                cost = amount*f['percent']/100 + f['flat']
                if f.get('min_fee') is not None:
                    cost = max(cost, f['min_fee'])
                if f.get('max_fee') is not None:
                    cost = min(cost, f['max_fee'])
                if f['currency']=='EUR':
                    cost *= eur
            out.append(dict(provider=f['provider'], stage=f['stage'], input_pln=pln, documented_fee_pln=cost,
                            fee_pct=cost/pln*100 if cost is not None else None, status=flag,
                            checked=f['checked'], observed_at=RUN, source=f['source'], scope=f['scope']))
    return out


def jobs():
    ids = ','.join(v[0] for v in ASSETS.values())
    yield ('CoinGecko','aggregate_price',f'https://api.coingecko.com/api/v3/simple/price?ids={ids}&vs_currencies=usd&include_last_updated_at=true',gecko,None,tuple(ASSETS))
    yield ('CoinMarketCap','aggregate_price','https://pro-api.coinmarketcap.com/public-api/v2/simple/price?symbol='+','.join(ASSETS)+'&convert=USD',cmc,None,tuple(ASSETS))
    for symbol in ('BTC','ETH','SOL','USDC'):
        yield ('CoinPaprika','aggregate_price','https://api.coinpaprika.com/v1/tickers/'+ASSETS[symbol][1],paprika,None,(symbol,))
    yield ('CoinLore','aggregate_price','https://api.coinlore.net/api/ticker/?id='+','.join(str(v[2]) for v in ASSETS.values()),lore,None,tuple(ASSETS))
    for asset in ('BTC','ETH','SOL','XRP','ADA','DOGE','AVAX','USDC'):
        pair = ('XBT' if asset == 'BTC' else asset)+'USD'
        yield ('Kraken','history',f'https://api.kraken.com/0/public/OHLC?pair={pair}&interval=1440',lambda x,a=asset:kraken_history(a,x))
    for asset in ('BTC','ETH','SOL'):
        pair = ('XBT' if asset == 'BTC' else asset)+'USD'
        sources = [('Kraken','USD',f'https://api.kraken.com/0/public/Depth?pair={pair}&count=100'),
                   ('Coinbase','USD',f'https://api.exchange.coinbase.com/products/{asset}-USD/book?level=2'),
                   ('Binance','USDT',f'https://data-api.binance.vision/api/v3/depth?symbol={asset}USDT&limit=100'),
                   ('OKX','USDT',f'https://www.okx.com/api/v5/market/books?instId={asset}-USDT&sz=100'),
                   ('Bybit','USDT',f'https://api.bybit.com/v5/market/orderbook?category=spot&symbol={asset}USDT&limit=100')]
        for venue,quote,url in sources:
            yield (venue,'liquidity',url,lambda x,v=venue,a=asset,q=quote:book_parser(v,a,q,x))
    for asset in ('BTC','ETH'):
        yield ('OKX','settled_funding',f'https://www.okx.com/api/v5/public/funding-rate-history?instId={asset}-USDT-SWAP&limit=10',lambda x,a=asset:funding_okx(a,x))
        yield ('Hyperliquid','settled_funding','https://api.hyperliquid.xyz/info',lambda x,a=asset:funding_hyper(a,x),{'type':'fundingHistory','coin':asset,'startTime':int(NOW.timestamp()*1000)-3*86400000})
        yield ('OKX','open_interest',f'https://www.okx.com/api/v5/public/open-interest?instType=SWAP&instId={asset}-USDT-SWAP',lambda x,a=asset:open_interest_okx(a,x))
    yield ('Hyperliquid','open_interest','https://api.hyperliquid.xyz/info',open_interest_hyper,{'type':'metaAndAssetCtxs'})
    yield ('DefiLlama','defi','https://api.llama.fi/protocols',defi)
    for venue,url in [('Kraken','https://api.kraken.com/0/public/Depth?pair=USDCEUR&count=100'),('Bitstamp','https://www.bitstamp.net/api/v2/order_book/usdceur/'),('Coinbase','https://api.exchange.coinbase.com/products/USDC-EUR/book?level=2'),('OKX','https://www.okx.com/api/v5/market/books?instId=USDC-EUR&sz=100')]:
        yield (venue,'stablecoin_book',url,lambda x,v=venue:corridor_book(v,x))
    yield ('NBP','fx','https://api.nbp.pl/api/exchangerates/rates/a/eur/?format=json',nbp)
    yield ('NBP','fx','https://api.nbp.pl/api/exchangerates/rates/a/usd/?format=json',nbp)


def read_json(path, default):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    temp.replace(path)


def price_quality(rows):
    results = []
    for asset in ASSETS:
        current = [r for r in rows if r['asset'] == asset]
        prices = [r['price'] for r in current]
        received = [datetime.fromisoformat(r.get('received_at',r['observed_at'])) for r in current]
        receipt_span = (max(received)-min(received)).total_seconds() if received else None
        median = statistics.median(prices) if prices else None
        for row in current:
            age = None
            if row['price_time']:
                dt = datetime.fromisoformat(row['price_time'].replace('Z','+00:00'))
                age = (datetime.fromisoformat(row.get('received_at', row['observed_at']))-dt).total_seconds()
            # Only derived comparisons; no raw vendor prices or API payloads are exported.
            results.append({k:row[k] for k in ('provider','asset','observed_at','source','price_time','timestamp_kind')} |
                           dict(deviation_bps=(row['price']/median-1)*10000 if len({r['provider'] for r in current})>1 and receipt_span<=60 else None,
                                comparable_sources=len({r['provider'] for r in current}), age_seconds=age,
                                received_at=row.get('received_at',row['observed_at']), receipt_span_seconds=receipt_span,
                                timestamp_status='future' if age is not None and age<0 else 'valid' if age is not None else row['timestamp_kind']))
    return results


def main():
    results = []; checks = []; prices = []; books=[]
    planned=list(jobs())
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        for meta, records in pool.map(lambda args:get_json(*args), planned):
            checks.append(meta)
            for row in records:
                row.update(provider=meta['provider'], kind=meta['kind'], observed_at=meta['observed_at'], received_at=meta['received_at'], source=meta['source'], run=RUN)
                (prices if meta['kind']=='aggregate_price' else books if meta['kind']=='stablecoin_book' else results).append(row)
    results.extend(corridor_costs(books,[x for x in results if x['kind']=='fx']))
    historic = [x for x in results if x['kind']=='history']
    for i, a in enumerate(historic):
        for b in historic[i+1:]:
            overlap = sorted(a['returns_series'].keys() & b['returns_series'].keys())
            if len(overlap)>=20:
                x = [a['returns_series'][d] for d in overlap]; y = [b['returns_series'][d] for d in overlap]
                if statistics.stdev(x)>0 and statistics.stdev(y)>0:
                    results.append(dict(kind='correlation', provider='Kraken', asset=a['asset'], paired_asset=b['asset'], coefficient=statistics.correlation(x,y), sample_days=len(overlap), as_of=overlap[-1], source='https://api.kraken.com/0/public/OHLC', observed_at=RUN, run=RUN))
    for row in historic:
        del row['returns_series']
    try:
        results.extend(dict(r, kind='onchain', provider='Ethereum JSON-RPC', observed_at=RUN, run=RUN) for r in chain_data())
    except (ValueError, KeyError, TypeError, OSError, urllib.error.URLError) as error:
        checks.append(dict(provider='Ethereum JSON-RPC', kind='onchain', source='https://ethereum-rpc.publicnode.com', observed_at=RUN, run=RUN, status='failed', error=str(error)[:180], records=0))
    else:
        checks.append(dict(provider='Ethereum JSON-RPC', kind='onchain', source='https://ethereum-rpc.publicnode.com', observed_at=RUN, run=RUN, status='passed', records=1))
    research = read_json(ROOT/'research/providers.json', [])
    fees = read_json(ROOT/'research/fees.json', [])
    features = [dict(provider=r[0],feature=r[1],documented_value=r[2],source=r[3],checked='2026-12-20',status='provider documentation') for r in read_json(ROOT/'research/features.json', [])]
    service_qa = [dict(test_id=r[0],provider=r[1],environment=r[2],steps=r[3],expected=r[4],actual=r[5],status=r[6],source=r[7],checked='2026-12-20') for r in read_json(ROOT/'research/service_qa.json', [])]
    try:
        reg = registry(research)
    except (ValueError, KeyError, TypeError, OSError, urllib.error.URLError) as error:
        reg = []
        checks.append(dict(provider='ESMA', kind='registry', source='https://www.esma.europa.eu/sites/default/files/2024-12/CASPS.csv', observed_at=RUN, run=RUN, status='failed', error=str(error)[:180], records=0))
    else:
        checks.append(dict(provider='ESMA', kind='registry', source='https://www.esma.europa.eu/sites/default/files/2024-12/CASPS.csv', observed_at=RUN, run=RUN, status='passed', records=len(reg)))
    for row in checks:
        if 'endpoint_id' not in row:
            key=endpoint_id(row['provider'],row['kind'],row['source'])
            row.update(endpoint_id=key,request_id=f'{RUN}/{key}',request_scope='composite source check',finished_at=datetime.now(timezone.utc).isoformat())
    expected_ids={endpoint_id(job[0],job[1],job[2],job[4] if len(job)>4 else None) for job in planned}
    expected_ids.update(endpoint_id(r['provider'],r['kind'],r['source']) for r in checks if r['kind'] in ('onchain','registry'))
    assert len(checks)==REQUESTS and len(expected_ids)==REQUESTS and {r['endpoint_id'] for r in checks}==expected_ids, 'Incomplete or duplicate endpoint attempts'
    quality = price_quality(prices)
    history = read_json(ROOT/'data/history.json', [])
    for row in checks+results+quality:
        row.update(environment=ENVIRONMENT,trigger=TRIGGER,benchmark_slot=slot_start(NOW).isoformat() if ENVIRONMENT=='github_actions' else None,protocol_version=PROTOCOL)
    entry = dict(run=RUN, environment=ENVIRONMENT, trigger=TRIGGER, protocol_version=PROTOCOL,
                 benchmark_slot=slot_start(NOW).isoformat() if ENVIRONMENT=='github_actions' else None,
                 workflow_run_id=os.getenv('GITHUB_RUN_ID'),workflow_run_attempt=os.getenv('GITHUB_RUN_ATTEMPT'), checks=checks, observations=results, price_quality=quality,
                 registry=reg, fee_scenarios=fee_scenarios(fees,[r for r in results if r['kind']=='fx']))
    for h in history:
        if 'environment' not in h:
            h.update(environment='github_actions' if h['run'] in INITIAL_CLOUD_RUNS else 'local', trigger='push' if h['run'] in INITIAL_CLOUD_RUNS else 'local')
            for record in h['checks']+h['observations']+h['price_quality']:
                record['environment']=h['environment']
        if h['run']<='2026-12-20T01:11:06+00:00':
            for record in h.get('fee_scenarios',[]):
                if record['provider']=='Kanga Exchange' and record['stage']=='EUR withdrawal':
                    record['status']='superseded: corrected fee floor'
                    record['correction_source']='https://github.com/MaciekLad777/Crypto-Market-Intelligence/blob/main/research/corrections.md'
    history = retain_history(history,entry)
    latest = entry if any(x['status']=='passed' for x in checks) else next((h for h in reversed(history[:-1]) if any(x['status']=='passed' for x in h['checks'])),entry)
    if latest is not entry: print('All sources failed; retaining prior market snapshot and archiving the failed attempts')
    atomic_json(ROOT/'data/history.json', history)
    atomic_json(ROOT/'docs/data.json', dict(latest=latest, benchmark=summary(history,datetime.now(timezone.utc)), history=[dict(run=h['run'], environment=h['environment'], trigger=h['trigger'], protocol_version=h.get('protocol_version'), benchmark_slot=h.get('benchmark_slot'), checks=h['checks'], price_quality=h['price_quality']) for h in history], providers=research, fees=fees, features=features, service_qa=service_qa, case_study=read_json(ROOT/'research/case_study.json',None)))
    print(f'{RUN}: {sum(c["status"]=="passed" for c in checks)}/{len(checks)} checks passed; {len(results)} observations; {len(quality)} aggregate comparisons')


if __name__ == '__main__':
    main()
