---
name: fabric-semantic-models
description: Routing and query guidance for every semantic model in the connected Fabric workspace.
---

# Fabric semantic models

How to use this file: pick the model whose description/keywords match the question, use its glossary to map
business terms to measures, and follow its rules. Prefer existing measures over summing columns, keep results
small (TOPN / SUMMARIZECOLUMNS), and say which model you used. If a model is marked as not queryable, tell the
user why instead of guessing.

<!--
This file is a starter template. Generate one section per semantic model in your workspace with:

    python -m tools.generate_skills

or write sections by hand using the format below (the `## Model:` heading, then id / description / keywords lines).
-->

## Model: Example Sales Model
id: 00000000-0000-0000-0000-000000000000
description: Sales, orders, customers and products for the example business. Use for revenue, profit, YoY and top-N questions.
keywords: sales, revenue, profit, orders, customers, products

### Business glossary
- "revenue", "sales" -> measure `[Sales]`
- "margin" -> measure `[Profit %]`
- "growth", "vs last year" -> measure `[Sales YoY %]`

### Rules
- Prefer existing measures over summing columns.
- Use the date table for time slicing; never filter on fact-table date keys.
- Return at most 10-20 rows unless asked for more.

### Example DAX
```
EVALUATE
TOPN(5, SUMMARIZECOLUMNS(Product[Category], "Sales", [Sales]), [Sales], DESC)
```
