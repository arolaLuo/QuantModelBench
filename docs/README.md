# QuantModelBench project website

Open [index.html](index.html) directly or run the following command from the code repository root.

```sh
python3 -m http.server 8000 --bind 127.0.0.1 --directory docs
```

Visit [localhost:8000](http://127.0.0.1:8000). The site uses relative paths, local assets and plain JavaScript. GitHub Pages can serve `/docs` from the branch containing these files. No build or API credentials are required.

For a direct link to a specific leaderboard, append `?view=factor#leaderboard`, `?view=stock#leaderboard` or `?view=process#leaderboard` to the site URL.

## Updating the leaderboard

Edit [results.js](results.js) and check the findings in [site.js](site.js). The visualizations and per-view CSV exports use the same rows. Keep the score range in the plot and scoring guide in sync if adding results outside the current 20–55 display window. Rankings are per selected metric. Equal values share a rank and the reference row stays outside the ranking.

- The [public dataset card](https://huggingface.co/datasets/ArolaLuo/QuantModelBench-public#reported-results) reports financial scores with case-bootstrap intervals and overall completion.
- [Paper Table 11](https://arxiv.org/html/2612.22068v1#A3.T11) reports task-level completed trials, denominators, Rank IC ×100, net annualized return, Sharpe ratio and maximum drawdown. The site calculates completion percentages from those counts.
- [Paper Table 6](https://arxiv.org/html/2612.22068v1#S5.T6) reports mean process scores and assessment counts. The process view uses the overall columns.
- The hero illustration in [surface.js](surface.js) is decorative. It depicts no experimental measurements or market data.

## Case explorer

Use the two task cards in [Methodology](index.html#methodology) or open [Factor Timing](index.html#factor-cases) or [Stock Selection](index.html#stock-cases) directly. The explorer groups 213 entries from the [public catalog](https://huggingface.co/datasets/ArolaLuo/QuantModelBench-public/blob/main/data/cases.jsonl) by anchor year, lookback and subset size. Each matching folder links to the corresponding public task. Keep the identifiers in [case-study-data.js](case-study-data.js) in sync with the catalog. The split diagram follows [Table 9](https://arxiv.org/html/2612.22068v1#A2.T9). It shows the initial historical window and the following 12 monthly forecasts.

Field names and masked ID examples illustrate the schema in [Section 3](https://arxiv.org/html/2612.22068v1#S3). The task archive contains Factor Timing histories based on [JKP Global Factor Data](https://jkpfactors.com/data) under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). Stock Selection requires locally supplied, licensed Parquet files. See the [data access guide](https://huggingface.co/datasets/ArolaLuo/QuantModelBench-public/blob/main/DATA_SOURCES.md).

## Case study

The [case study](index.html#case-study) covers a retrospectively selected [2005 Factor Timing case](https://huggingface.co/datasets/ArolaLuo/QuantModelBench-public/tree/main/data/factor_timing/factor-timing-225275f7d81e14e7-numeric) from [Section 5.5](https://arxiv.org/html/2612.22068v1#S5.SS5). The single-case results are separate from the aggregate leaderboard.

The financial charts and CSV use the same six series in [case-study-data.js](case-study-data.js), derived from the archived Mini-Harbor results underlying [Figure 4](https://arxiv.org/html/2612.22068v1#S5.F4). The CSV has one row per system and month, including the reference. Returns are in percent after 10 basis points per unit of turnover. Monthly returns are arithmetic means over completed attempts. Each cumulative path compounds an attempt separately before averaging across attempts. The 23 completed attempts contribute to the financial charts. The two incomplete attempts are excluded. Annual scores and Sharpe ratios repeat across each system’s 12 rows.

The [research process chart](index.html#process-scores) supplements the paper using the [released assessments](https://huggingface.co/datasets/ArolaLuo/QuantModelBench-public/blob/main/results/llm_as_judge/per_trial.csv) for `case_225275f7d81e14e7`. All 25 attempts have two valid judge passes and complete scores. The chart includes the 13 assessments flagged for human review. The judge sees the research record without hidden financial outcomes.

[case-process-data.js](case-process-data.js) stores mean credit for C01–C07 and Q01–Q29 in [rubric order](https://huggingface.co/datasets/ArolaLuo/QuantModelBench-public/blob/main/results/llm_as_judge/rubric.json). The default view averages each item across five attempts per system. The featured view uses the two public records below. [research.js](research.js) averages the seven correctness items and the 29 research practice items separately, then multiplies each mean by 100. Select a column to inspect the same check for all visible systems.

The [trajectory diagram](index.html#trajectories) follows GPT attempt 1 and GLM attempt 2 in the public catalog, each system’s highest-scoring completed submission by financial score. The five stages reproduce all 19 nodes in Figure 4c, including one shared weight search and three development errors. The diagram summarizes recorded actions and submitted code. Its validation metrics describe development on public data.

## Assets

The site pairs [Bricolage Grotesque](assets/bricolage-grotesque-OFL.txt) for headings and headline statistics with [DM Sans](assets/dm-sans-OFL.txt) for body text and controls. [JetBrains Mono](assets/jetbrains-mono-OFL.txt) aligns numeric results and code. The Latin WOFF2 files are served locally under the SIL Open Font License 1.1. Chinese text uses the device’s available Chinese sans-serif fonts.

Service and model icons come from [Lobe Icons](https://github.com/lobehub/lobe-icons), package `@lobehub/icons-static-svg` 1.107.0, under the [MIT license](assets/lobe-icons-LICENSE.txt). Brand marks belong to their respective owners.

## Financial color conventions

In the monthly heatmap and annual net-return bars, positive returns use muted red and negative returns use muted green, following A-share conventions. The decorative hero includes matching up/down candlestick accents and continues to depict no market data. The system comparison paths retain distinct hues so each model stays identifiable.
