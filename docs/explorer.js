(() => {
  'use strict';
  const panel = document.getElementById('case-explorer');
  const body = document.getElementById('explorer-panel');
  const title = document.getElementById('explorer-title');
  const buttons = [...document.querySelectorAll('.explorer-trigger')];
  const hf = 'https://huggingface.co/datasets/ArolaLuo/QuantModelBench-public/';
  const external = '<svg><use href="#external"/></svg>';
  const link = (href, text) => `<a class="inline" href="${href}" target="_blank" rel="noopener">${text}${external}</a>`;
  const t = (en, zh) => document.documentElement.lang === 'zh-CN' ? zh : en;
  const filters = {
    factor: {year:2004, years:5, width:38},
    stock: {year:2022, years:5, width:38},
  };
  let task;
  function select(key, label, values, format) {
    return `<label><span>${label}</span><select data-filter="${key}">${values.map(v =>
      `<option value="${v}" ${filters[task][key] === v ? 'selected' : ''}>${format(v)}</option>`
    ).join('')}</select></label>`;
  }

  function draw() {
    if (!task) return;
    const factor = task === 'factor';
    const catalog = caseCatalog[task];
    const anchorYears = [...new Set(Object.keys(catalog).map(k => Number(k.split('/')[0])))];
    const active = filters[task];
    const {year, years} = active;
    const widths = [38,76,153].filter(w => catalog[`${year}/${years}/${w}`]);
    if (!widths.includes(active.width)) active.width = widths.at(-1);
    const width = active.width;
    const cases = catalog[`${year}/${years}/${width}`];
    const path = factor ? 'factor_timing' : 'stock_selection';
    const tree = hf + 'tree/main/data/' + path;
    const name = factor ? t('Factor Timing','因子择时') : t('Stock Selection','多因子选股');
    const source = factor ? 'JKP Global Factor Data' : 'WRDS · CRSP–Compustat';
    const sourceUrl = factor ? 'https://jkpfactors.com/data' : 'https://wrds-www.wharton.upenn.edu/';
    const origin = factor
      ? t('U.S. monthly factor returns, December 2025 release. We compute 31 trailing statistics for each portfolio, including momentum, volatility and drawdown.', '美国月度因子收益，2025 年 12 月版。用历史收益为每个组合计算动量、波动率、回撤等 31 项滚动统计量。')
      : t('Monthly U.S. stock characteristics and returns. Each row uses only features known at month-end. The width counts features per stock. The stock count varies each month.', '美国股票月度特征和收益。每行只使用当月末已知的特征。所选维度指每只股票的特征数，股票数量可以逐月变化。');
    const fields = factor ? ['return_1m','volatility_12m','…','t_stat_12m'] : ['f001','f002','…','f'+String(width).padStart(3,'0')];
    const unit = factor ? t('One row per portfolio-month','每行对应一个组合在某个月的观测值') : t('One row per stock-month','每行对应一只股票在某个月的观测值');
    const format = factor ? 'payload.json' : 'train.parquet · validation.parquet';
    const access = factor
      ? t('The task archive includes historical inputs under CC BY-NC 4.0. Case folders contain instructions, settings, trajectories and baseline results.', '任务归档提供 CC BY-NC 4.0 许可的历史输入。各案例目录含说明、设置、轨迹和基线结果。')
      : t('The public archive includes file descriptors. Researchers supply licensed Parquet files locally. Public trajectories contain event metadata only.', '公开归档提供文件描述。使用者需在本地提供获授权的 Parquet 文件。公开轨迹仅包含事件元数据。');
    const [train,valid] = factor ? (years === 2 ? [6,6] : [12,12]) : [years*12-12,12];
    const periods = [
      ['warmup',t('Warm-up','特征预热'),years*12-train-valid],
      ['train',t('Train','训练'),train],
      ['valid',t('Validate','验证'),valid],
      ['test',t('Held out','留出测试'),12],
    ].filter(([, , n])=>n>0);
    const folder = id => tree + '/' + path.replace('_','-') + '-' + id + '-numeric';
    title.textContent = name + t(' cases','案例');
    body.innerHTML = `
      <div class="explore-controls">
        ${select('year',t('History ends','历史截止月'),anchorYears,y => y+'-12')}
        ${select('years',t('Lookback','回看窗口'),[2,3,5],v => v+t(' years',' 年'))}
        ${select('width',factor ? t('Portfolios','组合数') : t('Characteristics','特征数'),widths,String)}
        <div class="matched" role="status"><b>${cases.length}</b>${t(cases.length===1?'matching case':'matching cases','个匹配案例')}</div>
      </div>
      <div class="flow-steps">
        <div><small>01 / ${t('Raw source','原始数据')}</small>
          <strong>${link(sourceUrl,source)}</strong><p>${origin}</p></div>
        <div><small>02 / ${t('Input format','输入格式')}</small>
          <strong>${format}</strong><p>${unit} · ${factor ? 31 : width} ${t('features','个特征')}</p>
          <div class="schema">${['id','time_key',...fields,'label'].map(f=>`<code>${f}</code>`).join('')}</div>
          <p class="explainer">${t('Masked ID','匿名 ID')} · ${factor?'S01':'I000004'} &nbsp; ${t('Relative month','相对月份')} · t−1</p></div>
        <div><small>03 / ${t('Prediction','预测输出')}</small>
          <strong>${t('One score per ID','每个 ID 一个分数')}</strong>
          <p>${t('The label is next month’s excess return. At prediction time the verifier hides it. The model returns one row per ID, with higher scores ranked first.', '标签是下个月的超额收益。预测时验证器隐藏标签，模型为每个 ID 返回一行，得分越高排名越靠前。')}</p>
          <code>fit_and_predict(…) → [id, score]</code></div>
      </div>
      <div class="split-head"><h4>${t('Forecast window','预测窗口')} · ${year+1}</h4><span>${t('12 monthly forecasts','连续 12 次月度预测')}</span></div>
      <div class="split-bar" style="--total:${years*12+12}">${periods.map(([kind,label,n])=>`<div class="${kind}" style="--months:${n}"><span>${label} · ${n}${t(' mo',' 个月')}</span></div>`).join('')}</div>
      <p class="explainer">${factor ? t('The first months supply the return history for rolling features. Training and validation use only months with labels.', '最早一段收益用于构造滚动特征。训练和验证只使用带标签的月份。') : t('Each lookback ends with 12 months for validation. A longer lookback extends the training set.', '历史数据的最后 12 个月用于验证。延长回看窗口会增加训练月份。')}
        ${!factor && year===1960 ? t('The 1960 anchor has no 153-feature cases.', '1960 年的案例没有 153 维版本。') : ''}</p>
      <div class="hf-row">
        <div><h4><img src="assets/huggingface-color.svg" alt="" width="20" height="20">Hugging Face</h4><p>${access}</p>
          <p class="explainer">${cases.length===1 ? t('This case uses the full panel.','此案例使用全部 153 个维度。') : (factor ? t('Each case uses a different subset of portfolios.','每个案例选取的因子组合子集不同。') : t('Each case uses a different subset of characteristics.','每个案例选取的股票特征子集不同。'))}</p></div>
        <div class="match-links">${cases.map((id,i)=>link(folder(id),t('Case ','案例 ')+(i+1)+' · '+id.slice(0,6))).join('')}</div>
      </div>
      <div class="hf-links">${link(tree,t('All '+name+' cases','全部'+name+'案例'))}
        ${link(hf+'blob/main/data/tasks.tar.zst',t('Task archive','任务归档'))}
        ${link(hf+'blob/main/DATA_SOURCES.md',t('Data access','数据授权'))}
        ${link(hf+'blob/main/data/cases.jsonl',t('Case catalog','案例目录'))}
        ${link('https://arxiv.org/html/2612.22068v1#S3',t('Dataset construction','数据构造'))}
      </div>`;
  }
  function toggle(next) {
    const previous = task;
    task = next === task ? null : next;
    panel.hidden = !task;
    for (const btn of buttons) btn.setAttribute('aria-expanded', btn.dataset.explorerOpen === task);
    if (!task) {
      const btn = buttons.find(b=>b.dataset.explorerOpen===previous);
      btn.focus({preventScroll:true});
      btn.closest('article').scrollIntoView({block:'nearest'});
      return;
    }
    draw();
    const btn = buttons.find(b=>b.dataset.explorerOpen===task);
    btn.closest('article').after(panel);
    title.focus({preventScroll:true});
    if (panel.getBoundingClientRect().bottom > innerHeight || panel.getBoundingClientRect().top < 70) {
      panel.scrollIntoView({block:panel.offsetHeight + 100 < innerHeight ? 'nearest' : 'start'});
    }
  }
  buttons.forEach(btn => btn.onclick = () => toggle(btn.dataset.explorerOpen));
  document.getElementById('close-explorer').onclick = () => toggle(null);
  body.onchange = e => {
    const key = e.target.dataset.filter;
    if (!key) return;
    filters[task][key] = Number(e.target.value);
    draw();
    body.querySelector(`[data-filter="${key}"]`).focus({preventScroll:true});
  };
  panel.onkeydown = e => { if (e.key === 'Escape') toggle(null); };
  document.addEventListener('qmb-language', draw);
  function openLinkedTask() {
    const match = location.hash.match(/^#(factor|stock)-cases$/);
    if (match && match[1] !== task) toggle(match[1]);
  }
  window.addEventListener('hashchange',openLinkedTask);
  window.addEventListener('load',openLinkedTask);
})();
