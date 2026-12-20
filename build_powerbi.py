"""Generate a reproducible PBIP report using the cloud JSON feed."""
import hashlib
import json
import uuid
from insight_measures import INSIGHTS, measure_lines, benchmark_selection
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
    'Checks': (benchmark_selection('checks'),fields('provider kind source observed_at run status error sha256','elapsed_ms','http records')),
    'PriceQuality': (benchmark_selection('price_quality'),fields('provider asset source observed_at price_time timestamp_kind','deviation_bps age_seconds','comparable_sources')),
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
    'Checks': {'Request count':('COALESCE(COUNTROWS(Checks), 0)','0'), 'Passed count':('COALESCE(CALCULATE(COUNTROWS(Checks), Checks[status] = "passed"), 0)','0'),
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
        if table in INSIGHTS:
            parts += measure_lines(*INSIGHTS[table])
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
    from redesign_powerbi import build_dashboard
    build_dashboard(REPORT)


if __name__=='__main__':
    build()
