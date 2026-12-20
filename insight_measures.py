"""Text measures for the four CMI report pages and scheduled benchmark filters."""
from pathlib import Path

INSIGHTS = {
    'MarketHistory': ('Market takeaway', '''VAR Available = FILTER(VALUES(MarketHistory[asset]), NOT ISBLANK([Thirty day return]))
VAR Lowest = TOPN(1, Available, [Thirty day return], ASC, MarketHistory[asset], ASC)
VAR LowestAsset = MAXX(Lowest, MarketHistory[asset])
VAR LowestReturn = MINX(Lowest, [Thirty day return])
VAR RiskAssets = FILTER(VALUES(MarketHistory[asset]), NOT ISBLANK([Thirty day volatility]))
VAR HighestRisk = TOPN(1, RiskAssets, [Thirty day volatility], DESC, MarketHistory[asset], ASC)
VAR RiskAsset = MAXX(HighestRisk, MarketHistory[asset])
VAR Risk = MAXX(HighestRisk, [Thirty day volatility])
RETURN
    IF(ISEMPTY(Available), "No completed 30-day market observations are available.",
        LowestAsset & " has the lowest 30-day return (" & FORMAT(LowestReturn, "0.0%", "en-US") & "). " &
        IF(ISEMPTY(RiskAssets), "Volatility is unavailable.", RiskAsset & " has the highest annualized volatility (" & FORMAT(Risk, "0.0%", "en-US") & ")."))'''),
    'Checks': ('API takeaway', '''VAR Attempts = [Request count]
VAR SuccessRate = [Pass rate]
VAR BySource = ADDCOLUMNS(VALUES(Checks[provider]), "@Attempts", [Request count], "@PassRate", [Pass rate])
VAR FailedSources = FILTER(BySource, [@Attempts] > 0 && [@PassRate] < 1)
VAR Lowest = TOPN(1, FailedSources, [@PassRate], ASC, Checks[provider], ASC)
VAR LowestSource = MAXX(Lowest, Checks[provider])
VAR LowestRate = MINX(Lowest, [@PassRate])
RETURN
    IF(Attempts = 0, "The formal cloud benchmark has no collected attempts yet.",
        FORMAT(SuccessRate, "0.0%", "en-US") & " of " & FORMAT(Attempts, "#,0", "en-US") & " observed checks passed. " &
        IF(ISEMPTY(FailedSources), "Every observed source passed its checks.", LowestSource & " had the lowest observed pass rate (" & FORMAT(LowestRate, "0.0%", "en-US") & ")."))'''),
    'Costs': ('Cost takeaway', '''VAR Amount = IF(HASONEVALUE(Costs[input_pln]), SELECTEDVALUE(Costs[input_pln]),
    IF(CONTAINS(VALUES(Costs[input_pln]), Costs[input_pln], 1000), 1000, MIN(Costs[input_pln])))
VAR Comparable = FILTER(Costs, Costs[input_pln] = Amount && Costs[stage] = "EUR SEPA withdrawal" && NOT ISBLANK(Costs[documented_fee_pln]))
VAR Low = TOPN(1, Comparable, Costs[documented_fee_pln], ASC, Costs[provider], ASC)
VAR High = TOPN(1, Comparable, Costs[documented_fee_pln], DESC, Costs[provider], ASC)
VAR LowFee = MINX(Low, Costs[documented_fee_pln])
VAR HighFee = MAXX(High, Costs[documented_fee_pln])
RETURN
    IF(ISEMPTY(Comparable), "No comparable published EUR SEPA withdrawal fee is available for this selection.",
        "PLN " & FORMAT(Amount, "#,0", "en-US") & " scenario: published EUR SEPA withdrawal fees " &
        IF(COUNTROWS(Comparable) = 1, "are PLN " & FORMAT(LowFee, "0.00", "en-US") & " at " & MAXX(Low, Costs[provider]) & ".",
            "range from PLN " & FORMAT(LowFee, "0.00", "en-US") & " (" & MAXX(Low, Costs[provider]) & ") to PLN " & FORMAT(HighFee, "0.00", "en-US") & " (" & MAXX(High, Costs[provider]) & ")."))'''),
    'CaseCandles': ('Stablecoin takeaway', '''VAR WorstDeviation = [Observed hourly low deviation]
VAR Transfers = MAX(OnChain[transfer_count])
VAR Historical = IF(ISBLANK(WorstDeviation), "No historical USDC low is available.",
    "Historical USDC low: $" & FORMAT(1 + WorstDeviation / 10000, "0.000", "en-US") & ".")
VAR CurrentWindow = IF(ISBLANK(Transfers), " No finalized transfer sample is available.",
    " The latest finalized block sample recorded " & FORMAT(Transfers, "#,0", "en-US") & " USDC transfers.")
RETURN Historical & CurrentWindow'''),
}


def measure_lines(name, expression, format_string=None):
    lines=[f"\tmeasure '{name}' = ```"]
    lines.extend('\t\t'+line for line in expression.splitlines())
    lines.append('\t\t```')
    if format_string:
        lines.append('\t\tformatString: '+format_string)
    lines.append('')
    return lines


def benchmark_selection(field):
    return f'List.Combine(List.Transform(List.Select(Raw[history], each List.Contains(try Raw[benchmark][selected_runs] otherwise {{}}, _[run])), each _[{field}]))'


def update_existing_model(model):
    folder=Path(model)/'definition'/'tables'
    for table,(name,expression) in INSIGHTS.items():
        path=folder/f'{table}.tmdl'; text=path.read_text(encoding='utf-8')
        if f"measure '{name}'" not in text:
            index=text.index('\n\tcolumn ')
            text=text[:index]+'\n'+ '\n'.join(measure_lines(name,expression))+'\n'+text[index:]
        if table=='Checks':
            text=text.replace("measure 'Request count' = COUNTROWS(Checks)","measure 'Request count' = COALESCE(COUNTROWS(Checks), 0)")
            text=text.replace("measure 'Passed count' = CALCULATE(COUNTROWS(Checks), Checks[status] = \"passed\")","measure 'Passed count' = COALESCE(CALCULATE(COUNTROWS(Checks), Checks[status] = \"passed\"), 0)")
            text=text.replace('List.Combine(List.Transform(Raw[history], each _[checks]))',benchmark_selection('checks'))
        path.write_text(text,encoding='utf-8')
    path=folder/'PriceQuality.tmdl'; text=path.read_text(encoding='utf-8')
    text=text.replace('List.Combine(List.Transform(Raw[history], each _[price_quality]))',benchmark_selection('price_quality'))
    path.write_text(text,encoding='utf-8')


if __name__ == '__main__':
    update_existing_model(Path(__file__).parent/'report'/'Crypto Market Intelligence.SemanticModel')
