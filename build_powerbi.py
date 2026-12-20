"""Generate a reproducible PBIP report using the cloud JSON feed."""
import hashlib
import json
import uuid
from pathlib import Path

BASE = Path(__file__).parent / 'report'
NAME = 'Crypto Market Intelligence'
REPORT = BASE / (NAME + '.Report')
MODEL = BASE / (NAME + '.SemanticModel')
SCHEMA = 'https://developer.microsoft.com/json-schemas/fabric/'
FEED = 'https://raw.githubusercontent.com/MaciekLad777/Crypto-Market-Intelligence/main/docs/data.json'


def fields(text='', number='', integer='', boolean=''):
    return {f:t for values,t in [(text,'string'),(number,'double'),(integer,'int64'),(boolean,'boolean')] for f in values.split()}


TABLES = {
    'Providers': ('Raw[providers]', fields('provider category operator scope capabilities source checked evidence')),
    'Features': ('Raw[features]',fields('provider feature documented_value source checked status')),
    'ServiceQA': ('Raw[service_qa]',fields('test_id provider environment steps expected actual status source checked')),
    'OperatorRegister': ('Raw[latest][registry]', fields('provider operator country status home_country lei registration_date source observed_at')),
    'Costs': ('Raw[latest][fee_scenarios]',fields('provider stage status checked observed_at source scope','documented_fee_pln fee_pct','input_pln')),
    'StablecoinBooks': ('List.Select(Raw[latest][observations], each _[kind] = "stablecoin_book")',fields('provider asset quote status observed_at source','input_eur roundtrip_spread_cost_pln roundtrip_spread_bps modeled_net_eur','input_pln')),
    'Checks': ('List.Combine(List.Transform(Raw[history], each _[checks]))',fields('provider kind source observed_at run status error sha256','elapsed_ms','http records')),
    'PriceQuality': ('List.Combine(List.Transform(Raw[history], each _[price_quality]))',fields('provider asset source observed_at price_time timestamp_kind','deviation_bps age_seconds','comparable_sources')),
    'Liquidity': ('List.Select(Raw[latest][observations], each _[kind] = "liquidity")',fields('provider asset quote snapshot_time observed_at source','spread_bps bid_depth_05 ask_depth_05 buy_slippage_bps_1000','bid_levels ask_levels','depth_complete_05')),
    'MarketHistory': ('List.Select(Raw[latest][observations], each _[kind] = "history")',fields('provider asset quote as_of source','return_1d return_7d return_30d annualized_volatility_30d max_drawdown_30d volume_vs_30d_median','sample_days')),
    'Funding': ('List.Select(Raw[latest][observations], each _[kind] = "settled_funding")',fields('provider asset instrument quote settlement source','settled_funding_rate')),
    'OpenInterest': ('List.Select(Raw[latest][observations], each _[kind] = "open_interest")',fields('provider asset instrument quote native_unit snapshot_time source','open_interest_native open_interest_usd base_open_interest')),
    'Correlation': ('List.Select(Raw[latest][observations], each _[kind] = "correlation")',fields('provider asset paired_asset as_of source','coefficient','sample_days')),
    'OnChain': ('List.Select(Raw[latest][observations], each _[kind] = "onchain")',fields('chain asset end_time example_tx source evidence_sha256','token_volume top10_transfer_share','start_block end_block transfer_count distinct_addresses')),
    'DeFi': ('List.Select(Raw[latest][observations], each _[kind] = "defi")',fields('protocol category project_url source','tvl_change_1d tvl_change_7d tvl_change_1m','chain_count')),
    'FX': ('List.Select(Raw[latest][observations], each _[kind] = "fx")',fields('currency effective_date source','pln_per_unit')),
    'CaseCandles': ('if Raw[case_study] = null then {} else Raw[case_study][candles]',fields('time','close_deviation_bps low_deviation_bps volume_vs_window_median')),
    'CaseWindows': ('if Raw[case_study] = null then {} else Raw[case_study][windows]',fields('target end_time example_transaction response_sha256','gross_usdc mint_usdc burn_usdc top10_share','start_block end_block transfers distinct_addresses')),
    'CaseChronology': ('if Raw[case_study] = null then {} else Raw[case_study][chronology]',fields('date event source')),
}
MEASURES = {
    'Providers': {'Research services':('COUNTROWS(Providers)','0')},
    'OperatorRegister': {'Listed operators':('CALCULATE(COUNTROWS(OperatorRegister), OperatorRegister[status] = "listed")','0')},
    'Checks': {'Request count':('COUNTROWS(Checks)','0'), 'Passed count':('CALCULATE(COUNTROWS(Checks), Checks[status] = "passed")','0'),
               'Pass rate':('DIVIDE([Passed count], [Request count])','0.0%'), 'Median latency ms':('MEDIAN(Checks[elapsed_ms])','0.0')},
    'Liquidity': {'Median spread bps':('MEDIAN(Liquidity[spread_bps])','0.0000')},
    'MarketHistory': {'Thirty day return':('AVERAGE(MarketHistory[return_30d])','0.00%'), 'Thirty day volatility':('AVERAGE(MarketHistory[annualized_volatility_30d])','0.00%')},
    'Funding': {'Mean settled funding':('AVERAGE(Funding[settled_funding_rate])','0.0000%')},
    'DeFi': {'Seven day TVL change':('AVERAGE(DeFi[tvl_change_7d])','0.00')},
    'CaseCandles': {'Observed close deviation':('AVERAGE(CaseCandles[close_deviation_bps])','0.00'), 'Observed hourly low deviation':('MIN(CaseCandles[low_deviation_bps])','0.00')},
}


def write(path, content):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(content,encoding='utf-8')


def js(path, value):
    write(path,json.dumps(value,ensure_ascii=False,indent=2)+'\n')


def ident(value):
    return hashlib.sha256(value.encode()).hexdigest()[:20]


def expression(value):
    return {'expr':{'Literal':{'Value':value}}}


def color(value):
    return {'solid':{'color':expression("'"+value+"'")}}


def projection(table, name, measure=False):
    return {'field':{'Measure' if measure else 'Column':{'Expression':{'SourceRef':{'Entity':table}},'Property':name}},
            'queryRef':table+'.'+name,'nativeQueryRef':name,'active':True,'displayName':name.replace('_',' ').capitalize() if '_' in name else name}


def title_object(title):
    return {'title':[{'properties':{'show':expression('true'),'text':expression("'"+title+"'"),'fontColor':color('#173749'),'fontSize':expression('16D')}}]}


def visual(page,name,kind,position,query=None,objects=None,title=None):
    key=ident(page+name)
    x,y,w,h=position
    v={'visualType':kind}
    if query:v['query']={'queryState':{k:{'projections':p} for k,p in query.items()}}
    if objects:v['objects']=objects
    if title:v['visualContainerObjects']=title_object(title)
    js(REPORT/'definition/pages'/ident(page)/'visuals'/key/'visual.json',{'$schema':SCHEMA+'item/report/definition/visualContainer/2.15.0/schema.json','name':key,'position':{'x':x,'y':y,'width':w,'height':h,'z':0,'tabOrder':y*10+x},'visual':v})


def text_box(page,name,text,position,size=18):
    visual(page,name,'textbox',position,objects={'general':[{'properties':{'paragraphs':[{'textRuns':[{'value':text,'textStyle':{'fontSize':f'{size}pt','color':'#15394A','fontWeight':'bold' if size>20 else 'normal','fontFamily':'Segoe UI'}}]}]}}]})


def grid(page,table,cols,position,title):
    visual(page,('Registry' if table == 'OperatorRegister' else table)+title,'tableEx',position,{'Values':[projection(table,c) for c in cols]},objects={'total':[{'properties':{'totals':expression('false')}}],'columnHeaders':[{'properties':{'columnAdjustment':expression("'growToFit'"),'autoSizeColumnWidth':expression('true')}}]},title=title)


def slicer(page,table,col,position):
    visual(page,('Registry' if table == 'OperatorRegister' else table)+col,'slicer',position,{'Values':[projection(table,col)]},objects={'data':[{'properties':{'mode':expression("'Dropdown'")}}],'selection':[{'properties':{'singleSelect':expression('false')}}]},title=col.replace('_',' ').capitalize())


def chart(page,table,category,measure,position,title):
    visual(page,title,'barChart',position,{'Category':[projection(table,category)],'Y':[projection(table,measure,True)]},objects={'dataPoint':[{'properties':{'defaultColor':color('#008A80')}}]},title=title)


PAGES = [
 ('Research overview','Automated checks and regional operator register coverage.'),
 ('Services and regions','Documented capabilities and ESMA operator register entries.'),
 ('Transfer costs','Published fee components; incomplete account quotes are identified.'),
 ('API quality','Measured requests, market-source consistency and timestamp availability.'),
 ('Market liquidity','USD and USDT books remain distinct; statistics use completed candles.'),
 ('Settled funding','Historical settlements, never future rates.'),
 ('On-chain and DeFi','Finalized USDC transfer sample and observed protocol changes.'),
 ('USDC depeg case study','Historical March 2023 observations, documented chronology and matched Ethereum block samples.'),
 ('Evidence','Read-only endpoint checks, dates and source records.'),
]


def build():
    js(BASE/(NAME+'.pbip'),{'$schema':SCHEMA+'pbip/pbipProperties/1.0.0/schema.json','version':'1.0','artifacts':[{'report':{'path':NAME+'.Report'}}],'settings':{}})
    js(MODEL/'definition.pbism',{'$schema':SCHEMA+'item/semanticModel/definitionProperties/1.0.0/schema.json','version':'4.2','settings':{}})
    js(REPORT/'definition.pbir',{'$schema':SCHEMA+'item/report/definitionProperties/2.0.0/schema.json','version':'4.0','datasetReference':{'byPath':{'path':'../'+NAME+'.SemanticModel'}}})
    for folder,item_type in [(REPORT,'Report'),(MODEL,'SemanticModel')]:
        js(folder/'.platform',{'$schema':SCHEMA+'gitIntegration/platformProperties/2.0.0/schema.json','metadata':{'type':item_type,'displayName':NAME},'config':{'version':'2.0','logicalId':str(uuid.uuid5(uuid.NAMESPACE_URL,FEED+item_type))}})
    write(MODEL/'definition/database.tmdl','database\n\tcompatibilityLevel: 1606\n')
    write(MODEL/'definition/model.tmdl','model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n\tsourceQueryCulture: en-US\n\tdataAccessOptions\n\t\tlegacyRedirects\n\t\treturnErrorValuesAsNull\n\n'+ '\n'.join('ref table '+t for t in TABLES)+'\n\nannotation PBI_ProTooling = ["DevMode"]\n')
    mtypes={'string':'text','double':'number','int64':'Int64.Type','boolean':'logical'}
    for table,(selection,cols) in TABLES.items():
        parts=['table '+table,'']
        for label,(dax,fmt) in MEASURES.get(table,{}).items():
            parts += [f"\tmeasure '{label}' = {dax}",f'\t\tformatString: {fmt}','']
        for col,dtype in cols.items():
            parts += [f'\tcolumn {col}',f'\t\tdataType: {dtype}','\t\tsummarizeBy: none',f'\t\tsourceColumn: {col}']
            if dtype=='double':
                fmt='0.00%' if col.startswith('return_') or col in ('annualized_volatility_30d','max_drawdown_30d','settled_funding_rate','top10_transfer_share') else '#,0.0000'
                parts += ['\t\tformatString: '+fmt]
            parts += ['']
        collist='{'+', '.join('"'+c+'"' for c in cols)+'}'
        typelist='{'+', '.join('{"'+c+'", '+('type '+mtypes[t] if t!='int64' else 'Int64.Type')+'}' for c,t in cols.items())+'}'
        parts += [f'\tpartition {table} = m','\t\tmode: import','\t\tsource =','\t\t\tlet',f'\t\t\t\tRaw = Json.Document(Web.Contents("{FEED}")),',f'\t\t\t\tRecords = {selection},',f'\t\t\t\tData = Table.FromRecords(Records, {collist}, MissingField.UseNull),',f'\t\t\t\tTyped = Table.TransformColumnTypes(Data, {typelist}, "en-US")','\t\t\tin','\t\t\t\tTyped','','\tannotation PBI_ResultType = Table','']
        if table == 'OperatorRegister':
            # Keep the register import independent from the JSON record hierarchy.
            start = parts.index('\t\t\tlet')
            parts[start:] = ['\t\t\tlet',
                f'\t\t\t\tRegisterCsv = Csv.Document(Web.Contents("{FEED.replace("data.json", "exports/registry.csv")}"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),',
                '\t\t\t\tRegisterHeaders = Table.PromoteHeaders(RegisterCsv, [PromoteAllScalars=true]),',
                f'\t\t\t\tRegisterFields = Table.SelectColumns(RegisterHeaders, {collist}, MissingField.UseNull),',
                f'\t\t\t\tRegisterTyped = Table.TransformColumnTypes(RegisterFields, {typelist}, "en-US")',
                '\t\t\tin', '\t\t\t\tRegisterTyped', '', '\tannotation PBI_ResultType = Table', '']
        write(MODEL/'definition/tables'/f'{table}.tmdl','\n'.join(parts))
    write(MODEL/'definition/relationships.tmdl','relationship ProviderRegistry\n\tfromColumn: OperatorRegister.provider\n\ttoColumn: Providers.provider\n\nrelationship ProviderCosts\n\tfromColumn: Costs.provider\n\ttoColumn: Providers.provider\n\nrelationship ProviderFeatures\n\tfromColumn: Features.provider\n\ttoColumn: Providers.provider\n')
    js(REPORT/'definition/version.json',{'$schema':SCHEMA+'item/report/definition/versionMetadata/1.0.0/schema.json','version':'2.0.0'})
    js(REPORT/'definition/report.json',{'$schema':SCHEMA+'item/report/definition/report/3.5.0/schema.json','themeCollection':{'baseTheme':{'name':'CY26SU02','reportVersionAtImport':{'visual':'2.6.0','report':'3.1.0','page':'2.3.0'},'type':'SharedResources'}},'resourcePackages':[{'name':'SharedResources','type':'SharedResources','items':[{'name':'CY26SU02','path':'BaseThemes/CY26SU02.json','type':'BaseTheme'}]}],'settings':{'useEnhancedTooltips':False},'linguisticSchemaSyncVersion':2})
    js(REPORT/'definition/pages/pages.json',{'$schema':SCHEMA+'item/report/definition/pagesMetadata/1.0.0/schema.json','pageOrder':[ident(p) for p,_ in PAGES],'activePageName':ident(PAGES[0][0])})
    for page,subtitle in PAGES:
        key=ident(page)
        js(REPORT/'definition/pages'/key/'page.json',{'$schema':SCHEMA+'item/report/definition/page/2.1.0/schema.json','name':key,'displayName':page,'displayOption':'FitToPage','height':1080,'width':1920,'objects':{'background':[{'properties':{'color':color('#F3F6F7'),'transparency':expression('0D')}}]}})
        text_box(page,'page-title',page,(32,8,1150,72),32)
        text_box(page,'subtitle',subtitle,(32,82,1150,55),18)
    p=PAGES[0][0]
    chart(p,'Checks','provider','Passed count',(32,160,912,860),'Passed observations by source')
    chart(p,'OperatorRegister','country','Listed operators',(968,160,920,420),'Matched operator entries by region')
    grid(p,'Providers',['provider','category','checked'],(968,604,920,416),'Research coverage')
    p=PAGES[1][0]
    slicer(p,'OperatorRegister','country',(1550,16,320,100));slicer(p,'Providers','category',(1220,16,310,100))
    grid(p,'OperatorRegister',['provider','country','operator','status','home_country','registration_date','source'],(32,160,1856,465),'Regional register results')
    grid(p,'Providers',['provider','category','capabilities','scope','checked','source'],(32,650,900,370),'Source-verified product information')
    grid(p,'Features',['provider','feature','documented_value','checked','source'],(952,650,936,370),'Individual feature evidence')
    p=PAGES[2][0]
    slicer(p,'Costs','input_pln',(1540,16,330,100))
    grid(p,'Costs',['provider','stage','input_pln','documented_fee_pln','fee_pct','status','scope','source'],(32,160,1856,500),'Documented fee components (PLN equivalent)')
    grid(p,'StablecoinBooks',['provider','asset','quote','input_pln','input_eur','modeled_net_eur','roundtrip_spread_cost_pln','roundtrip_spread_bps','status'],(32,680,1856,340),'Observed USDC/EUR book simulation — excludes trading, network and bank fees')
    p=PAGES[3][0]
    slicer(p,'Checks','provider',(1550,16,320,100))
    chart(p,'Checks','provider','Median latency ms',(32,160,910,405),'Observed median request time (ms)')
    chart(p,'Checks','provider','Pass rate',(966,160,922,405),'Observed request pass rate')
    grid(p,'PriceQuality',['provider','asset','observed_at','deviation_bps','comparable_sources','age_seconds','price_time'],(32,590,1856,430),'Aggregate source comparisons')
    p=PAGES[4][0]
    slicer(p,'Liquidity','asset',(1550,16,320,100))
    chart(p,'Liquidity','provider','Median spread bps',(32,160,650,460),'Median observed spread by venue (bps)')
    grid(p,'Liquidity',['provider','asset','quote','spread_bps','bid_depth_05','ask_depth_05','depth_complete_05','buy_slippage_bps_1000'],(702,160,1186,460),'Observed order book quality')
    grid(p,'Correlation',['asset','paired_asset','coefficient','sample_days'],(32,642,650,378),'Aligned daily return correlations')
    grid(p,'MarketHistory',['asset','as_of','return_1d','return_7d','return_30d','annualized_volatility_30d','max_drawdown_30d','volume_vs_30d_median'],(702,642,1186,378),'Completed candle risk and returns')
    p=PAGES[5][0]
    slicer(p,'Funding','asset',(1550,16,320,100))
    chart(p,'Funding','provider','Mean settled funding',(32,160,650,500),'Mean observed rate per settlement')
    grid(p,'Funding',['provider','asset','instrument','settlement','settled_funding_rate','quote','source'],(700,160,1188,500),'Historical settled funding evidence')
    grid(p,'OpenInterest',['provider','asset','instrument','native_unit','open_interest_native','open_interest_usd','base_open_interest','source'],(32,680,1856,340),'Open interest with native unit and USD normalization')
    p=PAGES[6][0]
    grid(p,'OnChain',['chain','asset','start_block','end_block','end_time','transfer_count','distinct_addresses','token_volume','top10_transfer_share','example_tx'],(32,160,1856,340),'Finalized Ethereum transfer event sample')
    chart(p,'DeFi','protocol','Seven day TVL change',(32,524,690,496),'7-day change in reported TVL (%)')
    grid(p,'DeFi',['protocol','category','chain_count','tvl_change_1d','tvl_change_7d','tvl_change_1m','source'],(746,524,1142,496),'DeFi protocol observations')
    p=PAGES[7][0]
    visual(p,'case price chart','lineChart',(32,160,1856,430),{'Category':[projection('CaseCandles','time')],'Y':[projection('CaseCandles','Observed close deviation',True),projection('CaseCandles','Observed hourly low deviation',True)]},title='Historical USDC/USD deviation from parity (bps)')
    grid(p,'CaseChronology',['date','event','source'],(32,620,905,400),'Documented event chronology')
    grid(p,'CaseWindows',['end_time','start_block','end_block','transfers','gross_usdc','example_transaction'],(960,620,928,400),'Matched Ethereum transfer samples')
    p=PAGES[8][0]
    slicer(p,'Checks','status',(1550,16,320,100))
    grid(p,'Checks',['provider','kind','observed_at','http','status','elapsed_ms','records','error','source','sha256'],(32,160,1856,410),'API and research test evidence')
    grid(p,'ServiceQA',['test_id','provider','environment','steps','expected','actual','status','source'],(32,600,1856,420),'Public browser QA cases')


if __name__=='__main__':
    build()
