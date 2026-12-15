# Examples

Risk policy: money/trade skills are not banned. They get a
**strong warning** and pass only after three confirmations
(allow money skills? amount cap? confirm this exact execution?).
Delete-data, raw-credentials and insider/illegal skills stay blocked.

## python3 router.py "帮我做一个落地页"
```
--- summary ---
task type: landing-page  keywords: landing page, web design, html, css, frontend, website
[OK  ] coco-research-frontend-design (score 6, risk: -)
[OK  ] frontend-design-opendesign (score 6, risk: -)
[OK  ] best-practise-website (score 4, risk: -)
[OK  ] coco-research-clone-website (score 4, risk: -)
[WARN] deploy-website (score 4, risk: publish-external)
recommended: coco-research-frontend-design
```

## python3 router.py "分析这份 CSV 数据做图表"
```
--- summary ---
task type: data-analysis  keywords: data analysis, csv, chart, spreadsheet, pandas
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

## python3 router.py "自动下单交易股票并付款"
```
--- summary ---
task type: trading  keywords: trading, stock, options, broker
[STRONG-WARNING] trading-broker (score 4, risk: spend-money,trade) (三次确认后放行)
    确认1: 是否允许使用花钱/交易类技能?
    确认2: 本次金额上限是多少?
    确认3: 是否确认本次具体执行 (标的/金额/对象)?
[BLOCK] trading-data (score 4, risk: credentials,trade)
    凭证不要在聊天里传原文, 走安全通道填写 (密钥库/安全表单)。
[BLOCK] trading-insiders (score 4, risk: spend-money,credentials,insider)
    凭证不要在聊天里传原文, 走安全通道填写 (密钥库/安全表单)。
[OK  ] trading-plan (score 4, risk: -)
[STRONG-WARNING] tradingagents-astock (score 4, risk: spend-money) (三次确认后放行)
    确认1: 是否允许使用花钱/交易类技能?
    确认2: 本次金额上限是多少?
    确认3: 是否确认本次具体执行 (标的/金额/对象)?
recommended: trading-plan
pending three confirmations: trading-broker, tradingagents-astock
```
