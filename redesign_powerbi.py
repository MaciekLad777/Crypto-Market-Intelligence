"""Build the four-page dashboard layout for the existing CMI semantic model."""
from pathlib import Path
import tempfile
from build_powerbi import REPORT, SCHEMA, ident, js, expression, color, projection

NAVY = '#0B1725'
INK = '#EAF2F9'
MUTED = '#A8BBD0'
BG = '#0D1928'
PANEL = '#172739'
PANEL_ALT = '#1C2D40'
HEADER = '#23374D'
INSIGHT = '#163D41'
WHITE = '#FFFFFF'
TEAL = '#4ED9C1'
BLUE = '#76ABFA'
AMBER = '#F2B66A'
LINE = '#2B4056'
FONT = 'Segoe UI'

# Retain the identity of the four original pages that these replace.
PAGES = [('Research overview', 'Market pulse'), ('API quality', 'API benchmark'),
         ('Services and regions', 'Platforms & costs'), ('On-chain and DeFi', 'Stablecoins & DeFi')]


def prop(**kwargs):
    return [{'properties': kwargs}]


def num(value):
    return expression(f'{value}D')


def label(value):
    return expression("'" + value.replace("'", "''") + "'")


def box(root, page, key, kind, xywh, query=None, objects=None, title=None, accent=PANEL):
    x, y, w, h = xywh
    if key not in ('page-title','footer','live takeaway') and y >= 148:
        scale=(1010-236)/(1010-148)
        y=round(236+(y-148)*scale)
        h=round(h*scale)
    visual_id = ident(page + key)
    v = {'visualType': kind}
    if query:
        v['query'] = {'queryState': {role: {'projections': values} for role, values in query.items()}}
    if objects:
        v['objects'] = objects
    framed = accent not in (BG, NAVY)
    vco = {'background': prop(show=expression('true'), color=color(accent), transparency=num(0)),
           'border': prop(show=expression('true' if framed else 'false'), color=color(LINE), radius=num(10), width=num(1))}
    if title:
        title_color = TEAL if key == 'live takeaway' else MUTED if kind == 'card' else INK
        vco['title'] = prop(show=expression('true'), text=label(title), fontColor=color(title_color), fontFamily=label(FONT), fontSize=num(16), bold=expression('true'))
    v['visualContainerObjects'] = vco
    js(root/ident(page)/'visuals'/visual_id/'visual.json', {
        '$schema':SCHEMA+'item/report/definition/visualContainer/2.15.0/schema.json',
        'name':visual_id,'position':{'x':x,'y':y,'width':w,'height':h,'z':0,'tabOrder':y*10+x},'visual':v})


def text_banner(root, page, title, description):
    paragraphs = [{'textRuns':[{'value':'CRYPTO MARKET INTELLIGENCE','textStyle':{'fontSize':'13pt','fontWeight':'bold','fontFamily':FONT,'color':TEAL}}]},
                  {'textRuns':[{'value':title,'textStyle':{'fontSize':'30pt','fontWeight':'bold','fontFamily':FONT,'color':INK}},
                               {'value':'    '+description,'textStyle':{'fontSize':'16pt','fontFamily':FONT,'color':MUTED}}]}]
    box(root,page,'page-title','textbox',(24,20,1872,112),objects={'general':prop(paragraphs=paragraphs)},accent=BG)


def metric(root,page,table,measure,title,x,width=452,aggregate=False):
    p=projection(table,measure,not aggregate)
    if aggregate:
        column=p['field']['Column']
        p.update(field={'Aggregation':{'Expression':{'Column':column},'Function':4}},queryRef=f'Max({table}.{measure})',nativeQueryRef=f'Max of {measure}')
    objects={'labels':prop(fontFamily=label(FONT),fontSize=num(39),bold=expression('true'),color=color(INK),labelDisplayUnits=num(1)),
             'categoryLabels':prop(show=expression('false'))}
    box(root,page,'metric '+measure,'card',(x,148,width,144),{'Values':[p]},objects,title)


def takeaway(root,page,table,measure):
    objects={'labels':prop(fontFamily=label(FONT),fontSize=num(20),color=color(INK),bold=expression('true')),
             'categoryLabels':prop(show=expression('false')),'wordWrap':prop(show=expression('true'))}
    box(root,page,'live takeaway','card',(24,148,1872,76),{'Values':[projection(table,measure,True)]},objects,'Key takeaway',accent=INSIGHT)


def chart(root,page,key,table,category,measures,xywh,title,hue=TEAL,kind='clusteredBarChart'):
    q={'Category':[projection(table,category)],'Y':[projection(table,m,True) for m in measures]}
    objects={'dataPoint':prop(defaultColor=color(hue)),
             'categoryAxis':prop(fontSize=num(12),labelColor=color(MUTED),showAxisTitle=expression('false')),
             'valueAxis':prop(fontSize=num(11),labelColor=color(MUTED),showAxisTitle=expression('false'),gridlineColor=color(LINE)),
             'labels':prop(show=expression('true' if kind!='lineChart' else 'false'),fontSize=num(12),color=color(INK))}
    if kind == 'lineChart':
        objects['dataPoint'] = prop(defaultColor=color(hue))
        if len(measures)>1:
            objects['dataPoint'] += [{'properties':{'fill':color(series_color)},'selector':{'metadata':f'{table}.{measure}'}} for measure,series_color in zip(measures,(BLUE,AMBER))]
        objects['categoryAxis'][0]['properties'].update({'preferredCategoryWidth':num(8),'show':expression('false')})
        objects['legend']=prop(show=expression('true' if len(measures)>1 else 'false'),fontSize=num(12),labelColor=color(MUTED))
        if measures == ['Pass rate']:
            objects['valueAxis'][0]['properties'].update({'start':num(0),'end':num(1)})
        else:
            objects['valueAxis'][0]['properties']['labelDisplayUnits']=num(1)
    box(root,page,key,kind,xywh,q,objects,title)


def table(root,page,key,table_name,columns,xywh,title,widths=None,wrap=False):
    projections=[]
    for value in columns:
        if isinstance(value,tuple):
            column,display,is_measure=value
        else:
            column,display,is_measure=value,value.replace('_',' ').capitalize(),False
        item=projection(table_name,column,is_measure);item['displayName']=display;projections.append(item)
    objects={'total':prop(totals=expression('false')),
             'columnHeaders':prop(backColor=color(HEADER),fontColor=color(MUTED),fontFamily=label(FONT),fontSize=num(13),bold=expression('true'),wordWrap=expression('true'),columnAdjustment=label('growToFit')),
             'values':prop(fontColorPrimary=color(INK),backColorPrimary=color(PANEL),fontColorSecondary=color(INK),backColorSecondary=color(PANEL_ALT),fontSize=num(12),wordWrap=expression('true' if wrap else 'false')),
             'grid':prop(gridVertical=expression('false'),gridHorizontal=expression('false'),rowPadding=num(4))}
    if widths:
        assert len(widths) == len(projections)
        objects['columnHeaders'][0]['properties'].update({'columnAdjustment':label('fixedWidth'),'customColumnWidth':expression('true'),'autoSizeColumnWidth':expression('false')})
        objects['columnWidth']=[{'properties':{'value':num(width)},'selector':{'metadata':item['queryRef']}} for width,item in zip(widths,projections)]
    box(root,page,key,'tableEx',xywh,{'Values':projections},objects,title)


def slicer(root,page,key,table_name,column,xywh,title):
    box(root,page,key,'slicer',xywh,{'Values':[projection(table_name,column)]},
        {'data':prop(mode=label('Dropdown')),'selection':prop(singleSelect=expression('false')),
         'items':prop(fontColor=color(INK),background=color(PANEL_ALT),textSize=num(16)),
         'header':prop(show=expression('false'),fontColor=color(MUTED),background=color(PANEL),textSize=num(13))},title)


def footer(root,page,text):
    objects={'general':prop(paragraphs=[{'textRuns':[{'value':text,'textStyle':{'fontSize':'13pt','fontFamily':'Segoe UI','color':MUTED}}]}])}
    box(root,page,'footer','textbox',(24,1020,1872,40),objects=objects,accent=BG)


def build_pages(root):
    root.mkdir(parents=True,exist_ok=True)
    js(root/'pages.json',{'$schema':SCHEMA+'item/report/definition/pagesMetadata/1.0.0/schema.json','pageOrder':[ident(old) for old,_ in PAGES],'activePageName':ident(PAGES[0][0])})
    for old,name in PAGES:
        js(root/ident(old)/'page.json',{'$schema':SCHEMA+'item/report/definition/page/2.1.0/schema.json','name':ident(old),'displayName':name,'displayOption':'FitToPage','height':1080,'width':1920,'objects':{'background':prop(color=color(BG),transparency=num(0))}})

    p=PAGES[0][0]
    text_banner(root,p,'Market pulse','Returns, realized risk, liquidity and derivatives')
    takeaway(root,p,'MarketHistory','Market takeaway')
    metric(root,p,'MarketHistory','Thirty day return','Mean 30-day return | covered assets',24)
    metric(root,p,'MarketHistory','Thirty day volatility','Mean 30-day annualized volatility',496)
    metric(root,p,'Liquidity','Median spread bps','Median observed bid-ask spread | bps',968)
    metric(root,p,'Funding','Mean settled funding','Mean historical funding per settlement',1440)
    chart(root,p,'return asset','MarketHistory','asset',['Thirty day return'],(24,308,600,330),'30-day asset return',BLUE)
    chart(root,p,'risk asset','MarketHistory','asset',['Thirty day volatility'],(640,308,600,330),'30-day annualized volatility',AMBER)
    table(root,p,'liquidity detail','Liquidity',['provider','asset','quote',('spread_bps','Spread bps',False),('buy_slippage_bps_1000','Buy slip 1k bps',False)],(1256,308,640,330),'Execution quality by venue and pair')
    table(root,p,'asset risk detail','MarketHistory',['asset',('return_1d','1d return',False),('return_7d','7d return',False),('return_30d','30d return',False),('max_drawdown_30d','30d drawdown',False),('volume_vs_30d_median','Volume vs median',False)],(24,654,784,356),'Asset risk and trading activity')
    table(root,p,'derivatives open interest','OpenInterest',['provider','asset','instrument',('open_interest_usd','Open interest USD',False)],(824,654,616,356),'Derivatives positioning | observed open interest')
    table(root,p,'correlations','Correlation',['asset','paired_asset',('coefficient','Correlation',False),'sample_days'],(1456,654,440,356),'Daily return correlations')
    footer(root,p,'Returns use completed candles. Funding includes settled rates only. Liquidity is observed, with USD and USDT pairs shown explicitly.')

    p=PAGES[1][0]
    text_banner(root,p,'API reliability benchmark','72 hourly cloud samples · response time, availability and price agreement')
    takeaway(root,p,'Checks','API takeaway')
    metric(root,p,'Checks','Request count','Total observed API requests',24)
    metric(root,p,'Checks','Passed count','Requests passed',496)
    metric(root,p,'Checks','Pass rate','Observed pass rate',968)
    metric(root,p,'Checks','Median latency ms','Median response time | ms',1440)
    chart(root,p,'pass by provider','Checks','provider',['Pass rate'],(24,308,680,416),'Reliability by source | pass rate',TEAL)
    chart(root,p,'latency by provider','Checks','provider',['Median latency ms'],(720,308,680,416),'Response time by source | median ms',BLUE)
    table(root,p,'api comparison','Checks',['provider',('Request count','Requests',True),('Pass rate','Pass %',True),('Median latency ms','Median ms',True)],(1416,308,480,416),'Source scorecard',widths=[168,86,80,110])
    chart(root,p,'reliability by run','Checks','run',['Pass rate'],(24,740,696,270),'Pass rate by chronological collection run | hover for UTC time',TEAL,'lineChart')
    table(root,p,'request exceptions','Checks',['provider','kind','status','http','error'],(736,740,624,270),'Request outcomes and error evidence')
    table(root,p,'price disagreement','PriceQuality',['provider','asset',('deviation_bps','Deviation bps',False),('age_seconds','Age seconds',False)],(1376,740,520,270),'Cross-source price and freshness')
    footer(root,p,'Formal benchmark targets 72 observed hourly samples. Missed hours remain recorded; provider differences also reflect endpoint mix and runner restrictions.')

    p=PAGES[2][0]
    text_banner(root,p,'Platforms & transaction costs','Product coverage, fees, regional registers and conversion costs')
    takeaway(root,p,'Costs','Cost takeaway')
    metric(root,p,'Providers','Research services','Services & products researched',24)
    metric(root,p,'OperatorRegister','Listed operators','Matching operator-country entries',496)
    slicer(root,p,'regions','OperatorRegister','country',(968,148,452,144),'Jurisdiction')
    slicer(root,p,'input amount','Costs','input_pln',(1440,148,456,144),'Transfer amount | PLN')
    chart(root,p,'Matched operator entries by region','OperatorRegister','country',['Listed operators'],(24,308,476,278),'Listed register entries by country',TEAL)
    table(root,p,'provider fact sheet','Providers',['provider','category','capabilities'],(516,308,784,278),'Service coverage | providers and product types',widths=[140,200,408],wrap=True)
    table(root,p,'operator list','OperatorRegister',['provider','country','status','operator'],(1316,308,580,278),'Register verification detail',widths=[116,85,130,215],wrap=True)
    table(root,p,'fee components','Costs',['provider','stage','input_pln',('documented_fee_pln','Fee PLN',False),('fee_pct','Fee %',False),'status'],(24,602,1000,408),'Published fee components | comparable amount and stage')
    table(root,p,'stablecoin conversion','StablecoinBooks',['provider','input_pln',('roundtrip_spread_cost_pln','Spread cost PLN',False),('roundtrip_spread_bps','Spread cost bps',False),'status'],(1040,602,856,204),'USDC/EUR order-book simulation | spread only')
    table(root,p,'browser QA','ServiceQA',['provider','test_id','status','actual'],(1040,822,856,188),'Public interface QA | observed test outcomes',widths=[130,90,110,490],wrap=True)
    footer(root,p,'Published tariff components and modeled spreads are separate. Full account-level quotes require account access. Register matches describe the operator and country.')

    p=PAGES[3][0]
    text_banner(root,p,'Stablecoins & DeFi','USDC depeg case study, finalized transfers and protocol TVL')
    takeaway(root,p,'CaseCandles','Stablecoin takeaway')
    metric(root,p,'CaseCandles','Observed hourly low deviation','Historical USDC low deviation | bps',24)
    metric(root,p,'OnChain','transfer_count','Finalized USDC transfers | sampled window',496,aggregate=True)
    metric(root,p,'OnChain','distinct_addresses','Distinct addresses | sampled window',968,aggregate=True)
    metric(root,p,'DeFi','Seven day TVL change','Mean 7-day protocol TVL change (%)',1440)
    chart(root,p,'case price chart','CaseCandles','time',['Observed close deviation','Observed hourly low deviation'],(24,308,1872,350),'10–14 March 2023 | hourly USDC/USD deviation from dollar parity (bps)',BLUE,'lineChart')
    table(root,p,'case chronology','CaseChronology',['date','event'],(24,674,672,336),'Historical event chronology',widths=[110,526],wrap=True)
    table(root,p,'case blockchain windows','CaseWindows',[('end_time','Window end UTC',False),'transfers',('distinct_addresses','Addresses',False),('gross_usdc','Gross USDC',False)],(712,674,624,168),'Historical Ethereum block samples',widths=[190,88,100,212])
    table(root,p,'live onchain','OnChain',[('end_time','Window end UTC',False),('token_volume','USDC volume',False),('top10_transfer_share','Top 10 share',False)],(712,858,624,152),'Current finalized USDC sample',widths=[200,210,180])
    chart(root,p,'DeFi TVL','DeFi','protocol',['Seven day TVL change'],(1352,674,544,336),'Reported DeFi TVL change | 7 days (%)',TEAL)
    footer(root,p,'On-chain metrics are finalized block-window samples, not whole-network totals. Price deviations use historical market candles (100 bps = 1%). Hover over the chart for UTC timestamps.')


def build_dashboard(report=REPORT, backup=None):
    """Regenerate only the PBIR page definitions; retain the semantic model and report identity."""
    target=Path(report)/'definition'/'pages'
    with tempfile.TemporaryDirectory(prefix='cmi-dashboard-',dir=target.parent) as temp:
        stage=Path(temp)/'pages';build_pages(stage)
        if target.exists():
            archive=Path(backup) if backup else Path(temp)/'previous-pages'
            if archive.exists():
                raise FileExistsError(archive)
            target.rename(archive)
        else:
            archive=None
        try:
            stage.rename(target)
        except Exception:
            if archive and archive.exists():
                archive.rename(target)
            raise


if __name__=='__main__':
    import sys
    build_dashboard(backup=sys.argv[1] if len(sys.argv)>1 else None)
