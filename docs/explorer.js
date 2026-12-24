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
  const shapes = {
    database:'M3 6a9 3.5 0 0 0 18 0 9 3.5 0 0 0-18 0M3 6v12a9 3.5 0 0 0 18 0V6M3 12a9 3.5 0 0 0 18 0',
    rank:'M4 6h16M4 12h11M4 18h6M20 11v9m-3-3 3 3 3-3',
    folder:'M2 5h8l2 3h10v12H2zM2 11h20',
    file:'M5 2h9l5 5v15H5zM14 2v6h5M9 12h6M9 16h4',
    lock:'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3M12 14v3',
  };
  const glyph = key => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${shapes[key]}"/></svg>`;
  function control(key, label, values, format) {
    return `<fieldset><legend>${label}</legend><div class="case-options">
      ${values.map(v=>`<label><input type="radio" name="${key}" data-filter="${key}" value="${v}"
       ${filters[task][key]===v?'checked':''}><span>${format(v)}</span></label>`).join('')}
    </div></fieldset>`;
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
      ? t('U.S. monthly factor returns from the December 2025 release yield 31 statistics per portfolio, including momentum, volatility and drawdown.', '美国月度因子收益，2025 年 12 月版。用历史收益为每个组合计算动量、波动率、回撤等 31 项滚动统计量。')
      : t('U.S. stock returns and characteristics known at month-end. The width counts features per stock. The number of stocks can change each month.', '美国股票月度特征和收益。每行只使用当月末已知的特征。所选维度指每只股票的特征数，股票数量可以逐月变化。');
    const fields = factor ? ['return_1m','…','missing_current'] : ['f001','…','f'+String(width).padStart(3,'0')];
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
        ${control('year',t('December cutoff','历史截止年 · 12 月'),anchorYears,String)}
        ${control('years',t('Lookback','回看窗口'),[2,3,5],v=>v+t('Y',' 年'))}
        ${control('width',factor?t('Portfolios','因子组合数'):t('Characteristics','股票特征数'),widths,String)}
      </div>
      <div class="explore-layout">
        <div class="explore-main">
          <div class="split-head">
            <h4>${t('Forecast window','预测窗口')}</h4>
            <span><svg aria-hidden="true"><use href="#calendar"/></svg>${t('Jan – Dec '+(year+1),(year+1)+' 年 1–12 月')}</span>
          </div>
          <div class="split-bar" style="--total:${years*12+12}">
            ${periods.map(([kind,label,n])=>`<div class="${kind}" style="--months:${n}">
              <div class="months" aria-hidden="true">${'<i></i>'.repeat(n)}</div>
              <span>${label} · ${n}${t(' mo',' 个月')}</span></div>`).join('')}
          </div>
          <p class="explainer">${factor
            ?t('Earlier returns build the rolling features. Each of the 12 test months starts a new forecast.','最早一段收益用于构造滚动特征。留出测试的 12 个月中，每月重新预测一次。')
            :t('The last 12 historical months are for validation. The next 12 months are forecast one at a time.','最后 12 个月的历史数据用于验证。此后连续 12 个月，每月预测一次。')}
            ${!factor&&year===1960?t('The 1960 cutoff has no 153-feature cases.','1960 年没有 153 维案例。'):''}</p>
          <div class="flow-steps">
            <div>
              <small>${glyph('database')}${t('Data source','原始数据')}</small>
              <strong>${link(sourceUrl,source)}</strong><p>${origin}</p>
            </div>
            <div>
              <small>${glyph('rank')}${t('Prediction','预测输出')}</small>
              <strong>${t('One score per ID','每个 ID 一个分数')}</strong>
              <p>${t('The verifier hides next month’s excess return. The model returns [id, score] pairs, ranking higher expected returns first.','验证器隐藏下个月的超额收益。模型返回 [id, score]，预期收益越高，排名越靠前。')}</p>
            </div>
          </div>
          <div class="schema-top">
            <h4>${t('Input format','输入格式')}</h4><code>${format}</code>
          </div>
          <div class="schema">
            <div><small>id</small><code>${factor?'S01':'I000004'}</code></div>
            <div><small>time_key</small><code>t−1</code></div>
            <div><small>${factor?31:width} ${t('features','个特征')}</small><code>${fields.join(' ')}</code></div>
            <div><small>label</small><code>${t('Next return','下月收益率')}</code></div>
          </div>
          <p class="explainer">${unit}${t('. IDs are masked and months are relative. Only training and validation rows have labels.','。ID 已脱敏，月份为相对时间。仅训练和验证行带有标签。')}</p>
        </div>
        <aside class="hf-row">
          <h4><img src="assets/huggingface-color.svg" alt="" width="24" height="24">Hugging Face</h4>
          <div class="matched" role="status"><b>${cases.length}</b> ${t(cases.length===1?'matching case':'matching cases','个匹配案例')}</div>
          <div class="match-links">${cases.map((id,i)=>link(folder(id),
            glyph('folder')+`<span>${t('Case','案例')} 0${i+1}</span><code>${id.slice(0,8)}</code>`)).join('')}</div>
          <p>${cases.length===1?t('This case uses all 153 dimensions.','此案例使用全部 153 个维度。'):
              (factor?t('Each case uses a different subset of portfolios.','每个案例选取不同的因子组合子集。'):t('Each case uses a different feature subset.','每个案例选取不同的股票特征子集。'))}</p>
          ${link(tree,t('All '+(factor?'126':'87')+' cases','全部 '+(factor?'126':'87')+' 个案例'))}
          <div class="hf-access">
            <strong>${glyph(factor?'file':'lock')}${factor?t('Historical inputs','历史输入'):t('Licensed inputs','需授权数据')}</strong>
            <p>${access}</p>
          </div>
        </aside>
      </div>
      <div class="hf-links">${link(hf+'blob/main/data/cases.jsonl',t('Case catalog','案例目录'))}
        ${link(hf+'blob/main/data/tasks.tar.zst',t('Task archive','任务归档'))}
        ${link(hf+'blob/main/DATA_SOURCES.md',t('Data access','数据授权'))}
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
    body.querySelector(`[data-filter="${key}"]:checked`).focus({preventScroll:true});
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
