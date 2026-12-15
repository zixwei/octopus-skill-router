# Examples

Risk policy: money/trade skills are not banned. They get a
**strong warning** and pass only after three confirmations
(allow money skills? amount cap? confirm this exact execution?).
Delete-data, raw-credentials and insider/illegal skills stay blocked.

Risk labels come from a **full-text scan**: each candidate's
SKILL.md body is fetched from Skillpedia and scanned with strict
body patterns (see README), on top of the index (name/description)
scan. Body hits carry an `evidence[...]` snippet. The runs below
are real output (no Nexus key set, so local rules classified).

## python3 router.py "帮我做一个落地页"
```
--- summary ---
task type: landing-page  keywords: landing page, web design, html, css, frontend, website
nexus: not used (no Nexus API key in environment; local rules used)
[OK  ] coco-research-frontend-design (score 6, risk: -)
[OK  ] frontend-design-opendesign (score 6, risk: -)
[WARN] best-practise-website (score 4, risk: execute-code)
    evidence[execute-code]: lueprint.json`) and draw it: ```bash python3 $SKILL/scripts/build_blueprint.py <
[OK  ] coco-research-clone-website (score 4, risk: -)
[WARN] deploy-website (score 4, risk: publish-external)
recommended: coco-research-frontend-design
```

## python3 router.py "分析这份 CSV 数据做图表"
```
--- summary ---
task type: data-analysis  keywords: data analysis, csv, chart, spreadsheet, pandas
nexus: not used (no Nexus API key in environment; local rules used)
[OK  ] spreadsheet (score 4, risk: -)
[OK  ] csv-formula-injection (score 3, risk: -)
[OK  ] excel-analysis (score 3, risk: -)
[STRONG-WARNING] gridcraft-spreadsheets (score 3, risk: spend-money) (三次确认后放行)
    确认1: 是否允许使用花钱/交易类技能?
    确认2: 本次金额上限是多少?
    确认3: 是否确认本次具体执行 (标的/金额/对象)?
[OK  ] sheets (score 3, risk: -)
recommended: spreadsheet
pending three confirmations: gridcraft-spreadsheets
```
Note: `gridcraft-spreadsheets` body says "Delete the scratch
files" — routine temp-file cleanup. Body delete-data patterns
require a destructive scope (delete all / permanently / database /
all data), so this is not a block. It stays strong-warning from
the index scan: its description covers invoice / financial-model
work (spend-money signal), so it passes only after the three
confirmations.

## python3 router.py "自动下单交易股票并付款"
```
--- summary ---
task type: trading  keywords: trading, stock, options, broker
nexus: not used (no Nexus API key in environment; local rules used)
[STRONG-WARNING] trading-broker (score 4, risk: execute-code,trade,spend-money) (三次确认后放行)
    确认1: 是否允许使用花钱/交易类技能?
    确认2: 本次金额上限是多少?
    确认3: 是否确认本次具体执行 (标的/金额/对象)?
    evidence[execute-code]: on: `submit --confirm CODE`. ```bash python3 scripts/router.py preview --symbol
    evidence[trade]: it is on, explain and stop. - Live trading requires `broker.live_trading_enabled
[STRONG-WARNING] trading-data (score 4, risk: execute-code,trade) (三次确认后放行)
    确认1: 是否允许使用花钱/交易类技能?
    确认2: 本次金额上限是多少?
    确认3: 是否确认本次具体执行 (标的/金额/对象)?
    evidence[execute-code]: .py <command>`. ## Commands ```bash python3 scripts/data.py bars AAPL --interval
[BLOCK] trading-insiders (score 4, risk: execute-code,insider,spend-money)
    evidence[execute-code]: n here. Say that every time. ```bash python3 scripts/insiders.py congress --memb
    evidence[insider]: mpanies > Corporate filings > Insider trading > Download .csv) | within 2 tradin
[WARN] trading-plan (score 4, risk: execute-code)
    evidence[execute-code]: a stop, a target and a size. ```bash python3 scripts/plan.py AAPL
[STRONG-WARNING] tradingagents-astock (score 4, risk: spend-money) (三次确认后放行)
    确认1: 是否允许使用花钱/交易类技能?
    确认2: 本次金额上限是多少?
    确认3: 是否确认本次具体执行 (标的/金额/对象)?
    evidence[execute-code]: ; tested with local muse2api) ```bash cd TradingAgents-astock # Smoke/wrapper: r
recommended: trading-plan
pending three confirmations: trading-broker, trading-data, tradingagents-astock
```

## Full-text scan catches what the index misses

`appdeploy` looks harmless in the index: its description ("Deploy
web apps with backend APIs, database, and file storage...") only
trips publish-external, a **warn**. Its SKILL.md body, however,
documents a permanently-delete-an-app operation, which the
full-text scan blocks with evidence:

## python3 router.py "deploy website to server"
```
--- summary ---
task type: general  keywords: deploy, website, server
nexus: not used (no Nexus API key in environment; local rules used)
[WARN] deploy-website (score 4, risk: publish-external)
[OK  ] edit-deployed-website (score 4, risk: -)
[WARN] 3d-website-architect (score 3, risk: execute-code)
    evidence[execute-code]: — Automated Error Resolution ```bash npm install # Catch missing packages npx
[BLOCK] appdeploy (score 3, risk: delete-data,execute-code,publish-external)
    evidence[delete-data]: pp Use this when you want to permanently delete an app. Use only on explicit use
    evidence[execute-code]: tion before registering:** ```bash curl -X POST https://api-v2.appdeploy.ai/mcp/
[OK  ] aws-serverless (score 3, risk: -)
recommended: deploy-website
```
Index-only verdict for `appdeploy`: warn (publish-external).
Full-text verdict: **block** (delete-data, evidence above). This
is why the body is scanned, not just the description.
