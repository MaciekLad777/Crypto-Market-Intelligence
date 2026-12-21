"""Generate dated client-facing research reports from the latest verified observations."""
import collections
import html
import json
import statistics
from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer, PageBreak, KeepTogether

ROOT = Path(__file__).parent
NAVY = colors.HexColor('#15394A'); TEAL=colors.HexColor('#007F78'); MUTED=colors.HexColor('#587281'); PALE=colors.HexColor('#EDF5F4')
STYLES=getSampleStyleSheet()
STYLES.add(ParagraphStyle(name='CoverTitle',fontName='Helvetica-Bold',fontSize=34,leading=39,textColor=NAVY,spaceAfter=18))
STYLES.add(ParagraphStyle(name='SectionTitle',fontName='Helvetica-Bold',fontSize=25,leading=30,textColor=NAVY,spaceAfter=16))
STYLES.add(ParagraphStyle(name='Copy',fontName='Helvetica',fontSize=10.4,leading=15,textColor=NAVY,spaceAfter=9))
STYLES.add(ParagraphStyle(name='TableSmall',fontName='Helvetica',fontSize=8.2,leading=10.5,textColor=NAVY))
STYLES.add(ParagraphStyle(name='TableHeader',fontName='Helvetica-Bold',fontSize=8.2,leading=10.5,textColor=colors.white))
STYLES.add(ParagraphStyle(name='Kicker',fontName='Helvetica-Bold',fontSize=10,leading=13,textColor=TEAL,spaceAfter=14))
STYLES.add(ParagraphStyle(name='Note',fontName='Helvetica',fontSize=8.5,leading=12,textColor=MUTED,spaceAfter=10))


def e(x):return html.escape(str(x if x is not None else 'Unavailable'))
def n(x,d=2):return 'Unavailable' if x is None else f'{float(x):,.{d}f}'
def p(x):return 'Unavailable' if x is None else f'{float(x)*100:,.2f}%'
def source(x,label='Source'):return f'<link href="{html.escape(x,quote=True)}" color="#007F78">{e(label)}</link>'
def para(x,style='Copy'):return Paragraph(x,STYLES[style])


def table(headers, rows, widths):
    t=Table([[para(e(h),'TableHeader') for h in headers]]+[[para(str(v),'TableSmall') for v in r] for r in rows],colWidths=widths,repeatRows=1,hAlign='LEFT')
    t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),NAVY),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,PALE]),('LINEBELOW',(0,0),(-1,0),.5,TEAL)]))
    return t


def frame(page,doc):
    w,h=A4;page.setStrokeColor(TEAL);page.setLineWidth(4);page.line(42,h-32,92,h-32)
    page.setFillColor(MUTED);page.setFont('Helvetica',8);page.drawString(42,27,'MACIEK LADNO  /  INDEPENDENT CRYPTO MARKET RESEARCH');page.drawRightString(w-42,27,str(doc.page))


def bundle():
    data=json.loads((ROOT/'docs/data.json').read_text(encoding='utf-8')); l=data['latest']; o=l['observations']; checks=l['checks']; hist=data['history']; reg=l['registry']; fees=l['fee_scenarios']; qual=l['price_quality']
    kind=lambda k:[r for r in o if r['kind']==k]
    benchmark=data.get('benchmark',{}); selected_runs=set(benchmark.get('selected_runs',[])); selected=[h for h in hist if h['run'] in selected_runs]
    slots=benchmark.get('collected_slots',0); missed=benchmark.get('missing_elapsed_slots',0); planned=benchmark.get('planned_slots',72)
    passed=sum(x['status']=='passed' for x in checks); allchecks=[x for h in selected for x in h['checks']]; by=collections.defaultdict(list)
    for x in allchecks:by[x['provider']].append(x)
    source_counts=[[e(k),e(len(v)),e(sum(r['status']=='passed' for r in v)),n(statistics.median([r['elapsed_ms'] for r in v if r.get('elapsed_ms') is not None]),0) if any(r.get('elapsed_ms') is not None for r in v) else 'Unavailable'] for k,v in sorted(by.items())]
    summary=f'The latest collection cycle returned {passed} successful checks out of {len(checks)}, with {len(o)} market observations and {len(qual)} aggregate-source price comparisons. Public research covers {len(data["providers"])} service or wallet products, with {len(reg)} country-level register checks. The defined cloud benchmark has {slots}/{planned} hourly slots collected and {missed} elapsed slots missed. The target is 72 distinct hourly cloud samples; missed hours extend the observation window.'
    story=[]
    def page(title,desc=None):
        if story:story.append(PageBreak())
        story.append(para('CRYPTO MARKET INTELLIGENCE  /  RESEARCH REPORT','Kicker'));story.append(para(title,'SectionTitle'))
        if desc:story.append(para(desc))
    def notes(*items):story.extend(para(x) for x in items)
    story.extend([Spacer(1,34),para('INDEPENDENT RESEARCH PORTFOLIO','Kicker'),para('Crypto Market Intelligence','CoverTitle'),para('Exchange services, regional market coverage, transfer economics and evidence-led data analysis'),Spacer(1,30),para('Maciek Ladno  ·  Snapshot '+e(l['run']),'Kicker'),para(summary),Spacer(1,12),table(['Research area','Current coverage'],[['Services',e(len(data['providers']))+' documented products'],['Regional register',e(len(reg))+' operator / country checks'],['API quality',e(passed)+' / '+e(len(checks))+' passed in latest cycle'],['Market',e(len(kind('liquidity')))+' sampled order books; '+e(len(kind('history')))+' historical asset metrics'],['Blockchain',e(len(kind('onchain')))+' finalized-block event windows'],['Method','Public data, read-only requests, no financial execution']], [180,329]),Spacer(1,20),para('Interactive report: '+source('https://macieklad777.github.io/Crypto-Market-Intelligence/','Open public dashboard')+' &nbsp; | &nbsp; '+source('https://github.com/MaciekLad777/Crypto-Market-Intelligence','Code and history'),'Note')])
    page('1. Research design and evidence','The project investigates which cryptocurrency services can be compared reliably, what information is verifiable, and how market data varies across sources.')
    notes('Scope: Poland, Germany and Czechia; exchange, ramp, wallet and broker services; fee components; public market data; historical settled funding; finalized USDC transfers.','Evidence hierarchy: official register; provider terms and help pages; observed public API responses; computed descriptive measures. Each record links to its source and carries a research or observation date. Provider declarations and independently observed API behaviour are stored separately.','The cloud collector targets one sample per hour until 72 distinct hourly samples are recorded, then returns to a six-hour operational cadence. Failed requests, incomplete books and missing timestamps remain visible. SHA-256 fingerprints of API responses support data-integrity checks without redistributing raw vendor payloads.','The original November 2026 three-request study is preserved in the repository. This expanded study implements the proposed tests for identity, freshness, coverage, consistency and operational observation.')
    story.append(table(['Method','Operational rule'],[['Identity','Provider-specific IDs; separate base, quote and contract types.'],['Timing','UTC, source time when supplied; completed dates only for daily returns.'],['Evidence','Request metadata, source URL, response code, observed result and fingerprint.'],['Comparison','Compare compatible assets and quotes. USD and USDT are distinguished.'],['Availability','Observed success during recorded samples; no extrapolated uptime guarantee.']], [125,384]))
    page('2. Regional landscape','The ESMA register is used as a legal-operator reference. Product access, specific features and eligibility are separate research questions.')
    story.append(table(['Market','Products reviewed','Operator/country entries matched'],[[e(c),e(sum(r['country']==c for r in reg)),e(sum(r['country']==c and r['status']=='listed' for r in reg))] for c in ('PL','DE','CZ')],[135,180,194]))
    for c,label in [('PL','Poland'),('DE','Germany'),('CZ','Czechia')]:
        matched=[r['provider'] for r in reg if r['country']==c and r['status']=='listed']
        notes(f'<b>{label}:</b> the selected register snapshot matched {e(", ".join(matched) or "no selected operators")}. This does not establish access to a particular product. The country must be confirmed at onboarding and checked against the selected service conditions.')
    notes('For Poland, the NBP EUR/PLN reference supports a transparent conversion benchmark. For Germany and Czechia, local-currency and bank-method quotes require country-specific confirmation. No residence or account verification in these countries was performed.','Register and method reference: '+source('https://www.esma.europa.eu/esmas-activities/digital-finance-and-innovation/markets-crypto-assets-regulation-mica','ESMA MiCA register')+'; '+source('https://api.nbp.pl/en.html','NBP public API')+'.')
    page('3. Comparison of services','The selected service universe includes centralized exchanges, broker apps, payment providers, physical exchange offices and self-custody wallets.')
    story.append(table(['Service','Type / documented feature','Evidence'],[[e(x['provider']),e(x['category']+' | '+x['capabilities']),source(x['source'])+'<br/>'+e(x['checked'])] for x in data['providers'][:10]],[93,340,76]))
    page('3. Comparison of services (continued)','The source-level research also contains individual documented feature observations, with the original URL and review date for each record.')
    story.append(table(['Service','Type / documented feature','Evidence'],[[e(x['provider']),e(x['category']+' | '+x['capabilities']),source(x['source'])+'<br/>'+e(x['checked'])] for x in data['providers'][10:]],[93,340,76]))
    notes('The feature evidence archive contains '+str(len(data.get('features',[])))+' individually sourced claims. Historic descriptions do not establish current operation; the FlyingAtom service notice is preserved in the service dataset. For local services and regional restrictions, review the currently applicable operator terms and country-level record.')
    page('4. Costs and payment methods','The following figures are calculated from published fee components for a hypothetical PLN 1,000 amount. They are not confirmed account quotes or executed transfers.')
    rows=[r for r in fees if r['input_pln']==1000]
    story.append(table(['Provider / stage','PLN component','Evidence status'],[[e(r['provider']+' / '+r['stage']),n(r['documented_fee_pln']),e(r['status'])+' '+source(r['source'])] for r in rows],[255,95,159]))
    notes('A separate fee component below the published minimum is unavailable. A missing account-dependent cost is not treated as zero. The public dataset contains all three amount scenarios (PLN 100, 1,000 and 5,000).','Total corridor cost remains incomplete when fiat conversion, trading fee, blockchain fee, payout, spread or bank cost is not documented for the same scenario. Avoid duplicating spread costs already included in a quote.')
    page('5. Stablecoin market conversion','The sampled USDC/EUR order books provide an independent, same-snapshot comparison of hypothetical purchase and sale costs. The FX conversion uses a dated NBP reference.')
    stable=[r for r in kind('stablecoin_book') if r['input_pln']==1000]
    story.append(table(['Venue','Modeled EUR net','Spread cost (PLN)','Spread cost (bps)'],[[e(r['provider']),n(r['modeled_net_eur'],4),n(r['roundtrip_spread_cost_pln'],4),n(r['roundtrip_spread_bps'],4)] for r in stable],[160,120,115,114]))
    notes('Method: purchase USDC from sampled asks at EUR-equivalent input, then simulate sale against sampled bids. The proceeds represent a transparent order-book spread and depth benchmark. No orders were placed. Trading fees, network fees, actual retail FX conversion and recipient bank charges are excluded.','For retail stablecoin remittance, obtain the source-side pre-confirmation quote, network fee and receiving-side payout quote at aligned times. The expected deliverable is a fully documented stage-by-stage amount and fee reconciliation. The dashboard identifies unavailable stages instead of manufacturing net payout values.')
    page('6. API quality benchmark','Performance is based exclusively on observed requests. The monitor records unsuccessful attempts in addition to successful responses.')
    story.append(table(['Provider','Requests','Passed','Median ms'],source_counts,[210,95,95,109]))
    notes(f'The benchmark covers {slots}/{planned} planned hourly slots, with {missed} elapsed slots missed. A sustained GitHub Actions controller checks for missing hourly samples and dispatches collection until the target is met. Scheduled runs provide recovery. Local and deployment runs remain in the archive and are excluded from the formal benchmark. A complete attempted slot includes every endpoint outcome, including failures. The comparison is evaluated after all 72 distinct hourly samples are recorded; elapsed gaps remain disclosed. It characterizes short-duration observations. Kernel/runner timing and provider response time are not directly interchangeable.','The latest source-price assessment contains '+str(len(qual))+' comparisons. Individual deviations from the observed cross-source median are available in the dashboard and CSV. Prices are compared in USD; the median is a descriptive benchmark rather than independently verified fair value.')
    page('7. Market and liquidity analytics','Spread and depth metrics are derived from sampled books, with quote currencies explicitly distinguished. The daily asset analysis uses completed Kraken USD candles.')
    story.append(table(['Asset','1d return','7d return','30d return','Annualized vol.','Max drawdown'],[[e(x['asset']),p(x['return_1d']),p(x['return_7d']),p(x['return_30d']),p(x['annualized_volatility_30d']),p(x['max_drawdown_30d'])] for x in kind('history')],[65,86,86,86,97,89]))
    notes('The latest order-book sample covers '+str(len(kind('liquidity')))+' venue/asset/quote combinations. Spread is (ask minus bid) / midpoint in basis points. Finite sampled depth may be a lower bound. Hypothetical order slippage is only reported where the sampled book can fill the target size.','Daily return, annualized volatility and maximum drawdown are calculated over aligned completed dates. The correlation dataset uses matching daily log-return observations (at least 20 matching days). Risk metrics describe historical variation.')
    story.append(table(['Venue','Asset / quote','Spread bps','Filled depth band'],[[e(x['provider']),e(x['asset']+'/'+x['quote']),n(x['spread_bps'],4),'Both boundaries' if x['depth_complete_05'] else 'Lower bound'] for x in kind('liquidity') if x['asset']=='BTC'],[150,110,110,139]))
    page('8. Perpetual derivatives','Only realized funding settlements and observed open-interest snapshots are collected.')
    story.append(table(['Venue','Instrument','Native unit','USD notional'],[[e(x['provider']),e(x['instrument']),e(x['native_unit']),n(x['open_interest_usd'],0)] for x in kind('open_interest')],[120,150,110,129]))
    funds=collections.defaultdict(list)
    for r in kind('settled_funding'):funds[r['provider'],r['asset']].append(r['settled_funding_rate'])
    story.append(Spacer(1,12));story.append(table(['Venue','Asset','Settlements','Mean rate per settlement'],[[e(v),e(a),e(len(rs)),p(statistics.mean(rs))] for (v,a),rs in sorted(funds.items())],[140,90,110,169]))
    notes('OKX publishes a USD open-interest notional; Hyperliquid base-asset open interest is converted using its observed mark price. Native units differ between sources. Rates are per settlement interval; intervals may differ across exchanges. Neither metrics nor the report estimate future funding.')
    page('9. Public blockchain and DeFi','Ethereum USDC transfer events are collected from a contiguous sample of 100 finalized blocks. Reported protocol changes are sourced from DefiLlama.')
    for x in kind('onchain'):
        story.append(table(['Measure','Observed value'],[['Block window',e(str(x['start_block'])+' - '+str(x['end_block']))],['End time',e(x['end_time'])],['Transfer events',n(x['transfer_count'],0)],['Distinct addresses',n(x['distinct_addresses'],0)],['USDC token movement',n(x['token_volume'],0)],['Largest 10 event share',p(x['top10_transfer_share'])],['Example transaction',source('https://etherscan.io/tx/'+x['example_tx'],'View in explorer') if x.get('example_tx') else 'Unavailable']],[230,279]))
    story.append(Spacer(1,15));story.append(table(['Protocol','Chains','7d TVL change (%)'],[[e(x['protocol']),e(x['chain_count']),n(x['tvl_change_7d'])] for x in kind('defi')],[230,100,179]));notes('Distinct addresses are not individual users. Repeated movements may inflate token-transfer volume relative to economic activity. No ownership attribution or incident accusation is made. A forensic incident reconstruction would require separately sourced historical transaction and market records.')
    if data.get('case_study'):
        case=data['case_study']; low=min(case['candles'],key=lambda x:x['low_deviation_bps'])
        page('Case study: March 2023 USDC depeg','Historical observation of documented banking disruption, Bitstamp USDC/USD hourly deviations and comparable Ethereum transfer samples.')
        notes('The sampled '+str(len(case['candles']))+' hourly trade candles recorded a lowest intrahour deviation of '+n(low['low_deviation_bps'],1)+' basis points versus $1 at '+e(low['time'])+'. This is an observed single-venue low; wider market prices and liquidity may differ. '+source(case['source'],'Historical candle endpoint')+'.')
        story.append(table(['Date','Documented event','Evidence'],[[e(x['date']),e(x['event']),source(x['source'])] for x in case['chronology']],[85,348,76]))
        story.append(Spacer(1,12));story.append(table(['20-block sample end UTC','Transfers','Gross USDC','Example'],[[e(x['end_time']),n(x['transfers'],0),n(x['gross_usdc'],0),source('https://etherscan.io/tx/'+x['example_transaction'],'Explorer')] for x in case['windows']],[185,85,155,84]))
        notes(e(case['limitation'])+' '+source(case['block_source'],'Public Ethereum historical RPC')+'.')
    page('10. Quality assurance and handover','Automated test cases use read-only sources. Test results are stored with endpoint, observed UTC and status. Financial operations and account-specific workflows are unverified without an appropriate test environment.')
    failures=[x for x in checks if x['status']!='passed']
    story.append(table(['Source','Check','Observed result'],[[e(x['provider']),e(x['kind']),e(x.get('error'))] for x in failures] or [['All selected endpoints','Latest run','No failed checks']],[155,160,194]))
    qa=data.get('service_qa',[]); counts=collections.Counter(x['status'] for x in qa)
    if qa:
        notes('Public browser service QA: '+str(len(qa))+' documented cases across Kanga Exchange, OKX Europe, Coinbase, Crypto.com and Bybit EU. Outcomes: '+e(', '.join(f'{k}: {v}' for k,v in sorted(counts.items())))+'. A logged-out verification gate is reported as blocked, not as a platform error. The viewport test is a responsive-browser simulation.')
        story.append(table(['Finding','Observed outcome'],[[e(x['test_id']+' '+x['provider']),e(x['actual'])] for x in qa if x['status'] in ('failed','incomplete','blocked')],[128,381]))
    notes('Reproducibility: Python collection; a normalized SQL analysis database with view definitions; CSV exports; JSON archive; public report; repository history and CI. The automated test suite verifies order-book arithmetic, risk and fee calculations, missing data and price metadata handling.','Remaining scope: account-level screens and actual deposits, withdrawals, orders or cross-border flows require an authorized test setup. The benchmark remains in progress until 72 distinct hourly samples are recorded; conclusions only cover collected observations. Direct regulatory judgement and investment recommendations are outside this research scope.','Project: '+source('https://github.com/MaciekLad777/Crypto-Market-Intelligence','Repository and methodology')+' | '+source('https://macieklad777.github.io/Crypto-Market-Intelligence/data.json','Structured data')+' | '+source('https://macieklad777.github.io/Crypto-Market-Intelligence/','Interactive report'))
    full=ROOT/'docs'/'research-report.pdf'; SimpleDocTemplate(str(full),pagesize=A4,leftMargin=42,rightMargin=42,topMargin=55,bottomMargin=48,title='Crypto Market Intelligence - Research Report',author='Maciek Ladno').build(story,onFirstPage=frame,onLaterPages=frame)
    brief=[para('EXECUTIVE BRIEF','Kicker'),para('Crypto Market Intelligence','CoverTitle'),para('Current snapshot '+e(l['run']),'Note'),para(summary),table(['Decision area','Evidence available'],[['Service selection','Documented service scope and public operator register.'],['Transfer cost','Published fee components and observed USDC/EUR book simulations.'],['Data quality','Recorded API pass rate, timing, freshness and price deviations.'],['Market risk','Completed historical candle statistics and sampled order books.'],['Derivatives and chain','Settled funding, open interest, finalized USDC events and DeFi changes.']],[150,359]),Spacer(1,16),para('Coverage and constraints','SectionTitle'),para('The study is a comparative research demonstration. Provider terms and registry coverage are distinct from specific customer eligibility. Account-level quote and transaction stages remain incomplete where credentials are required. No funds were transferred or orders placed. The target of 72 distinct hourly samples is reported as collection progresses.'),PageBreak(),para('EVIDENCE AND DELIVERY','Kicker'),para('Research outputs','SectionTitle'),para('Every observation has a source and an observation timestamp where available. The project keeps successful and failed read paths, uses consistent asset and quote identities, and reports descriptive historical and spot observations. The live output can be examined by provider, asset, country and scenario.'),table(['Latest cycle','Count'],[['API / source checks',e(len(checks))],['Passed checks',e(passed)],['Price-source comparisons',e(len(qual))],['Market observations',e(len(o))],['Provider/country register rows',e(len(reg))],['Benchmark slots collected',e(f'{slots}/{planned}')]],[320,189]),Spacer(1,20),para(source('https://macieklad777.github.io/Crypto-Market-Intelligence/','Interactive public dashboard')+'<br/>'+source('https://github.com/MaciekLad777/Crypto-Market-Intelligence','Source repository and data history')+'<br/>'+source('https://macieklad777.github.io/Crypto-Market-Intelligence/research-report.pdf','Full research report'))]
    SimpleDocTemplate(str(ROOT/'docs'/'executive-brief.pdf'),pagesize=A4,leftMargin=42,rightMargin=42,topMargin=55,bottomMargin=48,title='Crypto Market Intelligence - Executive Brief',author='Maciek Ladno').build(brief,onFirstPage=frame,onLaterPages=frame)


if __name__=='__main__':bundle()
