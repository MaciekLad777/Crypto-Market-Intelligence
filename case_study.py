"""Reproducible March 2023 USDC depeg study with actual historical trade candles and logs."""
import hashlib
import json
import urllib.request
import urllib.error
import time
import statistics
from datetime import datetime, timezone
from pathlib import Path
from collect import atomic_json

ROOT=Path(__file__).parent
TOKEN='0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48'
TOPIC='0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
NODE='https://eth.drpc.org'
WINDOWS=[('2023-03-10T12:00:00+00:00',16797588),('2023-03-11T12:00:00+00:00',16804701),('2023-03-13T12:00:00+00:00',16818931)]


def get(url,body=None):
    req=urllib.request.Request(url,data=json.dumps(body).encode() if body else None,headers={'Accept':'application/json','Content-Type':'application/json','User-Agent':'Independent-Crypto-Market-Research/1.0'})
    with urllib.request.urlopen(req,timeout=30) as resp:raw=resp.read(20_000_000)
    return json.loads(raw),hashlib.sha256(raw).hexdigest()


def rpc(method,params):
    body={'jsonrpc':'2.0','id':1,'method':method,'params':params}
    for attempt in range(3):
        try:
            data,fingerprint=get(NODE,body)
            break
        except urllib.error.HTTPError as error:
            if error.code not in (408,500,502,503,504) or attempt==2:raise
            time.sleep(2**attempt)
    if 'error' in data:raise ValueError(data['error'])
    return data['result'],fingerprint


def build():
    start=int(datetime(2023,3,10,tzinfo=timezone.utc).timestamp()); end=start+4*86400
    url=f'https://www.bitstamp.net/api/v2/ohlc/usdcusd/?step=3600&limit=96&start={start}&end={end}'
    result,fp=get(url); candles=[]
    if result['data']['pair']!='USDC/USD':raise ValueError('Unexpected instrument')
    for r in result['data']['ohlc']:
        t=int(r['timestamp']);
        if not start<=t<end:continue
        candles.append(dict(time=datetime.fromtimestamp(t,timezone.utc).isoformat(),close_deviation_bps=(float(r['close'])-1)*10000,low_deviation_bps=(float(r['low'])-1)*10000,volume_usdc=float(r['volume'])))
    if len(candles)<70:raise ValueError('Historical candle window insufficient')
    candles.sort(key=lambda r:r['time']);windows=[]
    median=statistics.median(c['volume_usdc'] for c in candles)
    for candle in candles:
        candle['volume_vs_window_median']=candle.pop('volume_usdc')/median if median else None
    for target,end_block in WINDOWS:
        block,_=rpc('eth_getBlockByNumber',[hex(end_block),False]); when=datetime.fromtimestamp(int(block['timestamp'],16),timezone.utc)
        if abs((when-datetime.fromisoformat(target)).total_seconds())>60:raise ValueError('Block time does not match research target')
        logs,digest=rpc('eth_getLogs',[{'fromBlock':hex(end_block-19),'toBlock':hex(end_block),'address':TOKEN,'topics':[TOPIC]}])
        if not logs:raise ValueError('Empty historical event sample')
        events=[x for x in logs if len(x['topics'])==3 and not x.get('removed')]
        values=[int(x['data'],16)/1e6 for x in events]
        mint=sum(v for x,v in zip(events,values) if int(x['topics'][1],16)==0)
        burn=sum(v for x,v in zip(events,values) if int(x['topics'][2],16)==0)
        addresses={t for x in events for t in x['topics'][1:] if int(t,16)!=0}
        windows.append(dict(target=target,end_time=when.isoformat(),start_block=end_block-19,end_block=end_block,transfers=len(events),distinct_addresses=len(addresses),gross_usdc=sum(values),mint_usdc=mint,burn_usdc=burn,top10_share=sum(sorted(values,reverse=True)[:10])/sum(values) if sum(values) else None,example_transaction=events[0]['transactionHash'],response_sha256=digest))
    output=dict(checked_at=datetime.now(timezone.utc).isoformat(),title='March 2023 USDC depeg',source=url,source_sha256=fp,block_source=NODE,token=TOKEN,candles=candles,windows=windows,
                chronology=[{'date':'2023-03-10','event':'California authorities closed Silicon Valley Bank and FDIC became receiver.','source':'https://content.govdelivery.com/accounts/USFDIC/bulletins/34de35b'},{'date':'2023-03-11','event':'Circle disclosed reserve exposure at the failed bank. The issuer later reported a $3.3 billion deposit, about 8% of its USDC reserves.','source':'https://www.circle.com/pressroom/3-3-billion-of-usdc-reserve-risk-removed-dollar-de-peg-closes'},{'date':'2023-03-12','event':'US Treasury, Federal Reserve and FDIC announced protection of SVB depositors.','source':'https://www.federalreserve.gov/newsevents/pressreleases/monetary20230312b.htm'},{'date':'2023-03-13','event':'Circle published an update indicating expected restoration of access to the deposit and resumption of banking operations.','source':'https://www.circle.com/pressroom/3-3-billion-of-usdc-reserve-risk-removed-dollar-de-peg-closes'}],
                limitation='Hourly single-venue trade candles and three matched 20-block samples. These are historical descriptive observations: sample block flows do not measure total market flow, transfers may repeat and public addresses are not people. No attacker or causal attribution. No historical order book was available in this study.')
    atomic_json(ROOT/'research/case_study.json',output)
    print('Historical candles:',len(candles),'observed low deviation:',min(x['low_deviation_bps'] for x in candles),'sample transfers:',[x['transfers'] for x in windows])


if __name__=='__main__':build()
