// Public values only. Financial scores and 95% case-bootstrap intervals come from
// the companion dataset's Reported results. Raw metrics follow arXiv:2612.22068v1,
// Table 11. Process scores and sample sizes are Table 6 (Overall).
const tasks = {
  factor: {
    cases: 126, attempts: 630, reference: '12-month t-statistic',
    ic: 12.78, net: 6.85, sharpe: 1.57, drawdown: -1.74,
  },
  stock: {
    cases: 87, attempts: 435, reference: 'Rolling rank MLP',
    ic: 8.75, net: -2.98, sharpe: 0.23, drawdown: -8.48,
  },
};
const systems = [
  {
    model: 'GPT-6.1-sol-high', harness: 'Codex', icon: 'openai',
    factor: {score: 29.59, low: 26.31, high: 33.04, completed: 576, ic: 6.33, net: 3.59, sharpe: 0.73, drawdown: -4.61},
    stock:  {score: 46.45, low: 42.45, high: 50.78, completed: 415, ic: 9.91, net: -4.68, sharpe: 0.51, drawdown: -10.81},
    process: {correctness: 98.77, practice: 91.03, nCorrect: 1064, nPractice: 1057},
  },
  {
    model: 'Claude Sonnet 5.5', harness: 'Claude Code', icon: 'claude-color',
    factor: {score: 29.84, low: 26.10, high: 33.42, completed: 611, ic: 5.55, net: 2.99, sharpe: 0.59, drawdown: -4.94},
    stock:  {score: 43.45, low: 40.59, high: 46.35, completed: 410, ic: 9.34, net: -5.59, sharpe: 0.13, drawdown: -10.89},
    process: {correctness: 90.70, practice: 69.62, nCorrect: 1058, nPractice: 1045},
  },
  {
    model: 'GLM-5.3', harness: 'Codex', icon: 'zai',
    factor: {score: 31.40, low: 27.89, high: 35.09, completed: 591, ic: 6.01, net: 3.81, sharpe: 0.75, drawdown: -4.87},
    stock:  {score: 43.76, low: 40.86, high: 46.70, completed: 395, ic: 9.16, net: -5.41, sharpe: 0.22, drawdown: -11.11},
    process: {correctness: 93.22, practice: 78.60, nCorrect: 1036, nPractice: 1043},
  },
  {
    model: 'DeepSeek-v4.1-flash', harness: 'Codex', icon: 'deepseek-color',
    factor: {score: 33.46, low: 29.58, high: 37.16, completed: 550, ic: 5.73, net: 3.90, sharpe: 0.76, drawdown: -4.77},
    stock:  {score: 45.26, low: 42.16, high: 48.58, completed: 365, ic: 9.71, net: -5.34, sharpe: 0.26, drawdown: -11.16},
    process: {correctness: 92.32, practice: 78.46, nCorrect: 1037, nPractice: 1023},
  },
  {
    model: 'Kimi-k3', harness: 'Codex', icon: 'kimi-color',
    factor: {score: 30.28, low: 26.98, high: 33.90, completed: 585, ic: 5.55, net: 3.36, sharpe: 0.66, drawdown: -4.88},
    stock:  {score: 45.01, low: 42.05, high: 48.09, completed: 405, ic: 9.40, net: -5.28, sharpe: 0.29, drawdown: -11.28},
    process: {correctness: 92.95, practice: 75.67, nCorrect: 1057, nPractice: 1000},
  },
];
