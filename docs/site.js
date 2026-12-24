(() => {
  'use strict';
  const $ = selector => document.querySelector(selector);
  const $$ = selector => [...document.querySelectorAll(selector)];
  const t = (en, zh) => document.documentElement.lang === 'zh-CN' ? zh : en;
  const localized = $$('[data-zh]').map(el => [el, el.textContent]);
  const panel = $('#scoring');
  const views = $$('[data-view]');
  const table = $('#ranking');
  const requested = new URLSearchParams(location.search).get('view');
  let view = views.some(btn => btn.dataset.view === requested) ? requested : 'factor';
  let sortKey = view === 'process' ? 'practice' : 'score';
  let descending = true;

  const pct = ['net', 'drawdown', 'completion'];
  const fixed = value => value.toFixed(2);
  const integer = value => value.toLocaleString('en-US');
  const format = (key, value) => fixed(value).replace('-', '−') + (pct.includes(key) ? '%' : '');
  const columns = {
    score: ['Financial score', '财务分数'],
    ic: ['Rank IC ×100', 'Rank IC ×100'],
    net: ['Net ann.', '净年化收益'],
    sharpe: ['Sharpe', '夏普比率'],
    drawdown: ['Max DD', '最大回撤'],
    completion: ['Completion', '完成率'],
    practice: ['Research practice', '研究实践'],
    correctness: ['Correctness', '正确性'],
  };
  const colKeys = () => view === 'process' ? ['practice', 'correctness', 'completion']
    : ['score', 'ic', 'net', 'sharpe', 'drawdown', 'completion'];

  function rows() {
    return systems.map(system => {
      const overall = view === 'process';
      const attempts = overall ? tasks.factor.attempts + tasks.stock.attempts : tasks[view].attempts;
      const completed = overall ? system.factor.completed + system.stock.completed : system[view].completed;
      return {...system, ...system[view], attempts, completed, completion: 100 * completed / attempts};
    }).sort((a,b) => (descending ? b[sortKey]-a[sortKey] : a[sortKey]-b[sortKey]));
  }

  function plot(key, row) {
    const value = row[key];
    const label = '<span class="value">' + fixed(value) + '</span>';
    if (key !== 'score') {
      const n = key === 'practice' ? row.nPractice : row.nCorrect;
      return label + '<span class="plot bar" aria-hidden="true"><i style="width:' + value +
        '%"></i></span><span class="interval">n=' + integer(n) + '</span>';
    }
    // Zoom to a common [20,55] window for the two financial leaderboards.
    const left = x => 100*(x-20)/35;
    const range = row.low == null ? '' : '<i style="left:' + left(row.low) + '%;width:' +
      (left(row.high)-left(row.low)) + '%"></i>';
    const ci = row.low == null ? '<span class="interval spacer" aria-hidden="true"></span>' : '<span class="interval">[' + fixed(row.low) + ', ' + fixed(row.high) + ']</span>';
    return label + '<span class="plot ci" aria-hidden="true">' + range +
      '<b style="left:' + left(value) + '%"></b></span>' + ci;
  }

  function cell(key, row, reference) {
    const classes = [key, !reference && key === sortKey ? 'sorted' : ''];
    let content;
    if (['practice', 'correctness', 'score'].includes(key)) {
      content = '<div class="score-view">' + plot(key, row) + '</div>';
    } else {
      classes.push('metric');
      content = row[key] == null ? '—' : format(key,row[key]);
      if (key === 'completion' && !reference) {
        content = '<span title="' + row.completed + ' / ' + row.attempts + '">' + content + '</span>';
      }
    }
    if (reference && key === sortKey) classes.push('current-reference');
    return '<td class="' + classes.join(' ') + '">' + content + '</td>';
  }

  function drawTable() {
    const keys = colKeys();
    table.dataset.active = sortKey;
    const select = '<select class="mobile-sort" aria-label="' + t('Choose metric','切换指标') + '">' +
      keys.map(k => '<option value="' + k + '"' + (sortKey === k ? ' selected' : '') + '>' +
        (k === 'practice' ? t('Practice (Q)','研究实践') : t(...columns[k])) + '</option>').join('') + '</select>';
    const list = rows();
    const model = t('Model','模型');
    table.setAttribute('aria-label', views.find(b => b.dataset.view === view).textContent);
    table.tHead.innerHTML = '<tr><th scope="col">#</th><th scope="col">' + model +
      '</th><th class="harness" scope="col">' + t('Harness','运行框架') + '</th>' +
      keys.map(key => {
        const active = sortKey === key;
        const direction = descending ? 'descending' : 'ascending';
        const arrow = (active && !descending) ? '↑' : '↓';
        return '<th scope="col" class="' + key + '" aria-sort="' + (active ? direction : 'none') +
          '">' + (active ? select : '') + '<button data-sort="' + key + '" aria-label="' +
          t('Sort by ', '按') + t(...columns[key]) + t('', '排序') + '"><span class="column-name">' +
          t(...columns[key]) + '</span><span class="sort" aria-hidden="true">' + arrow + '</span></button></th>';
      }).join('') + '</tr>';
    let body = list.map(row => {
      const rank = list.filter(r => r[sortKey] > row[sortKey]).length + 1;
      const monoIcon = ['openai','zai'].includes(row.icon);
      return '<tr><td class="rank"><span' + (rank === 1 ? ' class="first"' : '') + '>' + rank + '</span></td>' +
        '<th scope="row"><div class="model"><img class="' + (monoIcon ? 'white' : '') +
        '" src="assets/' + row.icon + '.svg" alt=""><div>' + row.model +
        '<small>' + row.harness + '</small></div></div></th><td class="harness">' +
        row.harness + '</td>' + keys.map(k => cell(k,row,false)).join('') + '</tr>';
    }).join('');
    if (view !== 'process') {
      const ref = {...tasks[view], score:50};
      const title = view === 'factor' ? t(ref.reference,'12 个月 t 统计量') : t(ref.reference,'滚动排序 MLP');
      body += '<tr class="reference"><td class="rank">—</td><th scope="row">' + title +
        '</th><td class="harness">' + t('Reference','基准') + '</td>' +
        keys.map(k => cell(k,ref,true)).join('') + '</tr>';
    }
    table.tBodies[0].innerHTML = body;
    $('#announce').textContent = t(...columns[sortKey]) + (descending ? t(' descending','降序') : t(' ascending','升序'));
  }

  function drawBoard() {
    views.forEach(b => b.setAttribute('aria-pressed', b.dataset.view === view));
    const sep = '<i class="sep"></i>';
    const legend = '<span class="legend"><i class="whisker"></i>' +
      t('95% CI','95% 置信区间') + '<i class="ref"></i>' + t('Reference = 50','基准 = 50') + '</span>';
    if (view === 'process') {
      $('#context').innerHTML = t('Both tasks','两项任务汇总') + sep + t('Scores out of 100','满分 100') +
        sep + t('n = assessments','n 为有效评审数');
    } else {
      const task = tasks[view];
      $('#context').innerHTML = task.cases + t(' cases',' 个案例') + sep + task.attempts +
        t(' trials per system',' 次试验 / 系统') + sep + t('Higher is better','越高越好') + legend;
    }
    const findings = {
      factor: ['DeepSeek leads at 33.46. All five systems’ 95% confidence intervals fall below the 12-month t-statistic reference.',
        'DeepSeek 以 33.46 分领先。五个系统的 95% 置信区间都低于 12 个月收益 t 统计量基准。'],
      stock: ['GPT leads at 46.45. Only its interval includes 50. All five systems beat the reference on Rank IC but trail it on net annualized return.',
        'GPT 以 46.45 分领先，只有它的置信区间覆盖 50 分。五个系统的 Rank IC 都高于基准，但净年化收益都低于基准。'],
      process: ['GPT leads in research practice and correctness. Claude completes the most trials across both tasks (1,021 of 1,065).',
        'GPT 在研究实践和正确性两项上领先。Claude 在两个任务中完成的试验最多，共 1,021 次，合计尝试 1,065 次。'],
    };
    $('#finding').textContent = t(...findings[view]);
    $('#results-source').href = 'https://arxiv.org/html/2612.22068v1#' + (view === 'process' ? 'S5.T6' : 'S5.F3');
    drawTable();
  }
  views.forEach(btn => btn.addEventListener('click', () => {
    if (btn.dataset.view === view) return;
    view = btn.dataset.view;
    descending = true;
    sortKey = view === 'process' ? 'practice' : 'score';
    drawBoard();
    $('.scroll').scrollLeft = 0;
    if (location.protocol !== 'file:') {
      const url = new URL(location.href);
      url.searchParams.set('view', view);
      url.hash = 'leaderboard';
      history.replaceState(null, '', url);
    }
  }));
  table.tHead.addEventListener('change', e => {
    if (!e.target.matches('select')) return;
    sortKey = e.target.value;
    descending = true;
    drawTable();
    $('.mobile-sort').focus({preventScroll:true});
  });
  table.tHead.addEventListener('click', e => {
    const btn = e.target.closest('button');
    if (!btn) return;
    const key = btn.dataset.sort;
    descending = key !== sortKey || !descending;
    sortKey = key;
    drawTable();
    table.querySelector('[data-sort="' + key + '"]').focus({preventScroll:true});
  });

  $('#csv').addEventListener('click', () => {
    const csv = [['view','model','harness','trials','completed','completion_pct']];
    const process = view === 'process';
    csv[0].push(...(process ? ['research_practice','practice_n','correctness','correctness_n'] :
      ['financial_score','ci95_low','ci95_high','rank_ic_x100','net_annualized_pct','sharpe','max_drawdown_pct']));
    for (const r of rows()) {
      csv.push([view,r.model,r.harness,r.attempts,r.completed,fixed(r.completion),
        ...(process ? [fixed(r.practice),r.nPractice,fixed(r.correctness),r.nCorrect] :
          [r.score,r.low,r.high,r.ic,r.net,r.sharpe,r.drawdown].map(fixed))]);
    }
    if (!process) {
      const r = tasks[view];
      csv.push([view,r.reference,'Reference','','','','50.00','','',...[r.ic,r.net,r.sharpe,r.drawdown].map(fixed)]);
    }
    const contents = csv.map(row => row.join(',')).join('\r\n') + '\r\n';
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([contents],{type:'text/csv;charset=utf-8'}));
    a.download = 'QuantModelBench-' + view + '.csv';
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  });

  $('#guide').addEventListener('click', () => {
    const terms = [
      [t('Financial score (0–100)','财务分数（0–100）'),
       t('A score of 50 matches the task reference. For each case, the verifier scales and clips the differences from that reference, then averages the available metrics. Each scored case has equal weight.',
         '50 分表示与对应任务的基准持平。验证器对每个案例中各指标与基准的差值进行缩放和截断，再对可用指标取均值。所有有分数的案例等权。')],
      [t('Financial metrics','财务指标'),
       t('Rank IC ×100 measures rank correlation. Net ann. is net annualized return after trading costs. Sharpe measures return per unit of volatility. Max DD is maximum drawdown, shown as a negative percentage. Factor Timing also includes top-three hit rate and directional accuracy.',
         'Rank IC ×100 是排名相关系数乘以 100。净年化收益已扣除交易成本。夏普比率衡量单位波动率的收益。最大回撤以负百分比表示，越接近零越好。因子择时还计入前三名命中率和方向准确率。')],
      [t('Reading the table','如何读表'),
       t('The dot marks the score. The line and brackets show its 95% confidence interval from 2,000 case-bootstrap samples. The chart zooms in on 20–55. Raw metrics average completed trials with finite values. Reference metrics average base cases.',
         '圆点标出分数，线段和方括号表示按案例重采样 2,000 次所得的 95% 置信区间，图示范围为 20–55 分。原始指标取已完成试验中有限值的均值，基准指标对基础案例取均值。')],
      [t('Research process','研究过程'),
       t('GPT-6.1-sol reviews each research record in two passes without seeing hidden outcomes. Correctness covers seven checks and research practice covers 29. Scores are scaled to 100 and pooled across both tasks. Each n counts the assessments used for that mean.',
         'GPT-6.1-sol 在看不到隐藏结果的条件下进行两轮评审。正确性包含 7 项，研究实践包含 29 项，各自换算为百分制并汇总两项任务。n 是计入对应均值的评审数。')],
      [t('Completion','完成率'),
       t('The share of attempts that pass submission checks and run at all 12 monthly forecast dates. The process view pools attempts across both tasks.',
         '指通过提交检查且在 12 个逐月预测时点均成功运行的试验占比。研究过程页的完成率汇总了两项任务。')],
    ];
    if (view === 'process') terms.unshift(terms.splice(3,1)[0]);
    $('#definitions').innerHTML = terms.map(([name,def]) => '<h3>' + name + '</h3><p>' + def + '</p>').join('');
    panel.showModal();
    panel.scrollTop = 0;
  });
  panel.querySelector('button').onclick = () => panel.close();
  panel.addEventListener('click', e => {
    const rect = panel.getBoundingClientRect();
    if (e.target === panel && (e.clientX < rect.left || e.clientX > rect.right ||
        e.clientY < rect.top || e.clientY > rect.bottom)) panel.close();
  });

  // Keep the links to original images functional even without dialog support.
  const viewer = $('#figure-viewer');
  const fullImage = viewer.querySelector('.full-image');
  const figures = $$('.study-figure img').map(img => [img, img.alt]);
  for (const [img] of figures) {
    img.closest('a').addEventListener('click', e => {
      if (!viewer.showModal || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return;
      e.preventDefault();
      $('#figure-title').textContent = img.previousElementSibling.innerText.replace(/\s+/g, ' ');
      const large = img.cloneNode();
      large.removeAttribute('width');
      large.removeAttribute('height');
      fullImage.replaceChildren(large);
      viewer.showModal();
      fullImage.scrollTo(0, 0);
    });
  }
  viewer.querySelector('button').onclick = () => viewer.close();
  viewer.addEventListener('click', e => {
    if (e.target === viewer) viewer.close();
  });

  let copiedTimer;
  $('#copy-bib').onclick = async () => {
    const label = $('#copy-bib span');
    const source = $('#bibtex');
    let copied = false;
    try {
      await navigator.clipboard.writeText(source.textContent);
      copied = true;
    } catch {
      const range = document.createRange();
      range.selectNodeContents(source);
      window.getSelection().removeAllRanges();
      window.getSelection().addRange(range);
      try { copied = document.execCommand('copy'); } catch {}
      if (copied) window.getSelection().removeAllRanges();
    }
    label.textContent = copied ? t('Copied','已复制') : t('Selected · copy manually','已选中，请手动复制');
    clearTimeout(copiedTimer);
    copiedTimer = setTimeout(() => label.textContent = t('Copy','复制'), 2200);
  };

  function language(zh) {
    document.documentElement.lang = zh ? 'zh-CN' : 'en';
    for (const [el,en] of localized) el.textContent = zh ? el.dataset.zh : en;
    $('#lang span').textContent = t('中文','EN');
    $('#lang').setAttribute('aria-label', t('切换到中文','Switch to English'));
    $('#mobile-menu').setAttribute('aria-label', t('Menu','菜单'));
    panel.querySelector('button').setAttribute('aria-label',t('Close','关闭'));
    viewer.querySelector('button').setAttribute('aria-label', t('Close','关闭'));
    for (const [img, en] of figures) img.alt = zh ? img.dataset.altZh : en;
    $('.views').setAttribute('aria-label',t('Leaderboard','排行榜'));
    drawBoard();
  }
  $('#lang').onclick = () => {
    const zh = document.documentElement.lang === 'en';
    language(zh);
    try { localStorage.setItem('qmb-language', zh ? 'zh' : 'en'); } catch {}
  };
  let zh = false;
  try { zh = localStorage.getItem('qmb-language') === 'zh'; } catch {}
  language(zh);

  const menu = $('#mobile-menu');
  function toggleMenu(open) {
    menu.setAttribute('aria-expanded', open);
    menu.querySelector('use').setAttribute('href',open ? '#close' : '#menu');
    $('#nav').classList.toggle('open',open);
  }
  menu.onclick = () => toggleMenu(menu.getAttribute('aria-expanded') !== 'true');
  document.addEventListener('click', e => {
    if (!menu.contains(e.target)) toggleMenu(false);
  });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && $('#nav').classList.contains('open')) {
      toggleMenu(false);
      menu.focus();
    }
  });

  const links = $$('#nav a');
  function setSection() {
    let active = links.filter(a => $(a.hash).getBoundingClientRect().top <= 115).pop() || links[0];
    if (window.scrollY + innerHeight >= document.documentElement.scrollHeight-3) active = links.at(-1);
    for (const link of links) {
      if (link === active) link.setAttribute('aria-current','location');
      else link.removeAttribute('aria-current');
    }
  }
  window.addEventListener('scroll',setSection,{passive:true});
  window.addEventListener('resize',setSection);
  setSection();
})();
