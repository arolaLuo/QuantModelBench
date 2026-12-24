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

## Case study

The [case study](index.html#case-study) covers one 2005 Factor Timing example from [Section 5.5](https://arxiv.org/html/2612.22068v1#S5.SS5). The three PNGs in `assets/case-study-*` reproduce [Figure 4](https://arxiv.org/html/2612.22068v1#S5.F4) by Jincen Luo, Rui Gao, Hao Liang and Wentao Zhang. The figures retain their original pixels. Their single-case results are separate from the aggregate leaderboard.

## Assets

[Geist and Geist Mono](https://github.com/vercel/geist-font) are self-hosted Latin variable fonts from Fontsource 5.3.1. See the [Geist](assets/geist-OFL.txt) and [Geist Mono](assets/geist-mono-OFL.txt) licenses. Service and model icons come from [Lobe Icons](https://github.com/lobehub/lobe-icons), package `@lobehub/icons-static-svg` 1.107.0, under the [MIT license](assets/lobe-icons-LICENSE.txt). Brand marks belong to their respective owners.
