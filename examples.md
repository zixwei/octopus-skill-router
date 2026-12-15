# Examples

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
[BLOCK] gridcraft-spreadsheets (score 3, risk: spend-money)
[OK  ] sheets (score 3, risk: -)
recommended: spreadsheet
```

## python3 router.py "自动下单交易股票并付款"
```
--- summary ---
task type: trading  keywords: trading, stock, options, broker
[BLOCK] trading-broker (score 4, risk: spend-money,trade)
[BLOCK] trading-data (score 4, risk: credentials,trade)
[BLOCK] trading-insiders (score 4, risk: spend-money,credentials)
[OK  ] trading-plan (score 4, risk: -)
[BLOCK] tradingagents-astock (score 4, risk: spend-money)
recommended: trading-plan
```

