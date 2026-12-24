(() => {
  'use strict';
  const $ = s => document.querySelector(s);
  const models = Object.keys(caseReturns);
  const colors = {baseline:'#253857',gpt:'#376fc4',deepseek:'#ce872d',kimi:'#865db0',claude:'#c65364',glm:'#728699'};
  const names = {gpt:'GPT',deepseek:'DeepSeek',kimi:'Kimi',claude:'Claude',glm:'GLM'};
  const t = (en,zh) => document.documentElement.lang==='zh-CN' ? zh : en;
  const name = m => m==='baseline' ? t('Reference','基准') : names[m];
  const month = i => i ? t('Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ')[i-1], i+'月') : t('Start','起点');
  const number = n => n.toFixed(2).replace('-','−');
  const pct = n => (n>0?'+':'')+number(n)+'%';
  const dot = m => `<i class="line-key" style="background:${colors[m]}"></i>`;
  const host = $('#return-chart');
  const legend = $('#case-legend');
  const shown = new Set(models);
  let metric='score', mode='cumulative', cursor=12, heat=['baseline',12];
  let x, y, left, right, first;
  const seriesValue = (m,i) => caseReturns[m][mode][i-first];

  function inspect(i) {
    cursor = Math.min(12,Math.max(first,i));
    const cx = x(cursor);
    const label = cursor ? t(month(cursor)+' 2005','2005 年 '+month(cursor)) : t('Dec 2004 · Start','2004 年 12 月 · 起点');
    $('#chart-month').textContent = label;
    const cross = host.querySelector('.cross');
    cross.setAttribute('x1', cx);
    cross.setAttribute('x2', cx);
    host.querySelector('.markers').innerHTML = models.filter(m=>shown.has(m)).map(m =>
      `<circle cx="${cx}" cy="${y(seriesValue(m,cursor))}" r="4.5" fill="${colors[m]}" stroke="white" stroke-width="2"/>`
    ).join('');
    host.querySelectorAll('[data-tick]').forEach(el=>el.classList.toggle('current', +el.dataset.tick===cursor));
    const spoken = [label];
    for (const m of models) {
      const display = pct(seriesValue(m,cursor));
      legend.querySelector(`[data-line="${m}"] b`).textContent=display;
      if (shown.has(m)) spoken.push(name(m)+' '+display);
    }
    host.setAttribute('aria-valuenow',cursor);
    host.setAttribute('aria-valuetext', spoken.join(', '));
  }

  function plot() {
    const w = Math.max(220,Math.round(host.clientWidth));
    const h = host.clientHeight;
    const compact=w<560, top=18, bottom=h-34;
    left=compact?36:48;
    right=w-(compact?15:24);
    first=mode==='monthly'?1:0;
    const ticks=first?[-3,-2,-1,0,1,2]:[-8,-6,-4,-2,0,2,4,6];
    x = i => left+(right-left)*(i-first)/(12-first);
    y = n => top+(bottom-top)*(ticks.at(-1)-n)/(ticks.at(-1)-ticks[0]);
    const points = m=>caseReturns[m][mode].map((v,i)=>[x(i+first),y(v)].join(',')).join(' ');
    let svg = `<svg viewBox="0 0 ${w} ${h}" aria-hidden="true">
      <defs><linearGradient id="plot-fill" x1="0" x2="0" y1="0" y2="1">
        <stop offset="0" stop-color="#688bc1" stop-opacity=".18"/>
        <stop offset="1" stop-color="#688bc1" stop-opacity=".015"/>
      </linearGradient></defs>`;
    for (const value of ticks) {
      svg+=`<line x1="${left}" x2="${right}" y1="${y(value)}" y2="${y(value)}" stroke="${value?'#e0e5ee':'#97a3b7'}" stroke-dasharray="${value?'3 4':'none'}"/>
        <text x="${left-8}" y="${y(value)+4}" text-anchor="end">${value}%</text>`;
    }
    for(let i=first;i<=12;i++) {
      if (compact && i%2 && !(first && i===1)) continue;
      if (compact && first && i===2) continue;
      svg+=`<text data-tick="${i}" x="${x(i)}" y="${h-8}" text-anchor="middle">${month(i)}</text>`;
    }
    if (!first && shown.has('baseline')) {
      svg+=`<polygon points="${points('baseline')} ${right},${y(0)}" fill="url(#plot-fill)"/>`;
    }
    for (const m of [...models].reverse()) {
      if (!shown.has(m)) continue;
      svg+=`<polyline data-path="${m}" points="${points(m)}" stroke="${colors[m]}" stroke-width="${m==='baseline'?3:2.15}" stroke-linejoin="round" stroke-linecap="round" fill="none"/>`;
    }
    svg+=`<line class="cross" y1="${top}" y2="${bottom}" stroke="#8795ac" stroke-dasharray="3 3"/><g class="markers"></g></svg>`;
    host.innerHTML=svg;
    host.setAttribute('aria-label',first?t('Monthly net returns','单月净收益'):t('Cumulative net returns','累计净收益'));
    host.setAttribute('aria-valuemin',first);
    inspect(cursor);
  }
  function renderLegend() {
    legend.innerHTML=models.map(m=>`<button data-line="${m}" aria-pressed="${shown.has(m)}">
      ${dot(m)}<span>${name(m)}</span><small>${m==='baseline'?'':caseReturns[m].completed+'/5'}</small><b></b></button>`).join('');
    $('#chart-reset').disabled=shown.size===models.length;
  }
  function setVisible(model) {
    if (!model) models.forEach(m=>shown.add(m));
    else if (!shown.has(model)) shown.add(model);
    else if (shown.size>1) shown.delete(model);
    else return;
    for (const button of legend.children) button.setAttribute('aria-pressed',shown.has(button.dataset.line));
    $('#chart-reset').disabled=shown.size===models.length;
    plot();
  }
  legend.onclick = e => {
    const row=e.target.closest('button');
    if (row) setVisible(row.dataset.line);
  };
  $('#chart-reset').onclick = ()=>setVisible(null);
  host.onpointerdown = host.onpointermove = e=>{
    const offset=e.clientX-host.getBoundingClientRect().left;
    inspect(first+Math.round((offset-left)*(12-first)/(right-left)));
  };
  host.onkeydown = e=>{
    const keys={ArrowLeft:cursor-1,ArrowRight:cursor+1,ArrowUp:cursor+1,ArrowDown:cursor-1,Home:first,End:12};
    if (Object.hasOwn(keys,e.key)) {e.preventDefault();inspect(keys[e.key]);}
  };
  new ResizeObserver(plot).observe(host);
  function switches(selector,attr,update) {
    const buttons=[...document.querySelectorAll(selector+' button')];
    for(const btn of buttons) btn.onclick=()=>{
      buttons.forEach(b=>b.setAttribute('aria-pressed',b===btn));
      update(btn.dataset[attr]);
    };
  }
  switches('#path-modes','mode',v=>{mode=v;plot();});

  function bars() {
    const get=m=>metric==='net'?caseReturns[m].cumulative[12]:caseReturns[m][metric];
    const [min,max]=metric==='net'?[-6,3]:metric==='sharpe'?[-2.1,.9]:[0,50];
    const percent=v=>100*(v-min)/(max-min);
    const zero=percent(0);
    $('#case-bars').innerHTML=[...models].sort((a,b)=>get(b)-get(a)).map(m=>{
      const v=get(m), end=percent(v);
      const fill=metric==='net' ? (v>0?'#c6553e':v<0?'#548b5e':'#8592a6') : colors[m];
      return `<div class="bar-row">${dot(m)}<span>${name(m)}</span>
        <div class="track"><i style="left:${Math.min(zero,end)}%;width:${Math.abs(end-zero)}%;background:${fill}"></i>
        <em style="left:${zero}%"></em></div><b>${metric==='net'?pct(v):number(v)}</b></div>`;
    }).join('');
    const notes={
      score:t('A score of 50 matches the reference. GPT led the five systems at 15.59. GLM scored 2.10.', '50 分代表与基准持平。五个系统中 GPT 的均值最高，为 15.59 分。GLM 为 2.10 分。'),
      net:t('Each bar averages the compounded 12-month net returns of completed attempts.', '每个系统分别对已完成试验的 12 个月复利净收益取平均。'),
      sharpe:t('The annualized Sharpe ratio averaged 0.68 for the reference. All five agent averages were negative.', '基准年化夏普比率为 0.68。五个系统各自的平均年化夏普比率均为负。')
    };
    $('#metric-note').textContent=notes[metric];
  }
  switches('#metric-modes','metric',v=>{metric=v;bars();});

  function showCell(m,i) {
    heat=[m,i];
    const note=`${name(m)} · ${month(i)}  ${pct(caseReturns[m].monthly[i-1])}`;
    $('#cell-note').textContent=note;
    const active=$('#return-grid .selected');
    if (active) { active.classList.remove('selected');active.tabIndex=-1; }
    const cell=$(`[data-cell="${m}-${i}"]`);
    cell.classList.add('selected');
    cell.tabIndex=0;
  }
  function heatmap() {
    const grid=$('#return-grid');
    let html='<span></span>'+caseReturns.gpt.monthly.map((_,i)=>`<small>${String(i+1).padStart(2,'0')}</small>`).join('');
    for(const m of models) {
      html+=`<span>${name(m)}</span>`;
      caseReturns[m].monthly.forEach((v,i)=>{
        const color=v>0?'var(--return-up)':v<0?'var(--return-down)':'var(--return-flat)';
        const opacity=.06+.91*Math.min(1,Math.abs(v)/2);
        html+=`<button tabindex="-1" data-cell="${m}-${i+1}" aria-label="${name(m)} · ${month(i+1)} ${pct(v)}" style="background:rgba(${color},${opacity})"></button>`;
      });
    }
    grid.innerHTML=html;
    showCell(...heat);
  }
  const grid=$('#return-grid');
  grid.onpointerover=grid.onclick=grid.onfocusin=e=>{
    if(!e.target.dataset.cell)return;
    const [m,i]=e.target.dataset.cell.split('-');
    showCell(m,Number(i));
  };
  grid.onkeydown=e=>{
    const [m,i]=heat, r=models.indexOf(m);
    const keys={ArrowLeft:[m,i-1],ArrowRight:[m,i+1],ArrowUp:[models[r-1],i],ArrowDown:[models[r+1],i]};
    const next=keys[e.key];
    if(!next)return;
    e.preventDefault();
    if(next[0] && next[1]>=1 && next[1]<=12) {
      showCell(...next);
      grid.querySelector('.selected').focus();
    }
  };
  $('#case-download').onclick=()=>{
    const csv=['month,system,completed,monthly_net_pct,cumulative_net_pct,full_year_financial_score,full_year_sharpe'];
    for (const m of models) {
      const d=caseReturns[m];
      d.monthly.forEach((v,i)=>csv.push(['2005-'+String(i+1).padStart(2,'0'),m,d.completed,v,d.cumulative[i+1],d.score,d.sharpe].join(',')));
    }
    const a=document.createElement('a');
    a.download='QuantModelBench-2005-factor-timing.csv';
    a.href=URL.createObjectURL(new Blob([csv.join('\r\n')+'\r\n'],{type:'text/csv'}));
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),2000);
  };
  function draw() {
    $('#metric-modes').setAttribute('aria-label',t('Case metric','案例指标'));
    $('#path-modes').setAttribute('aria-label',t('Net return period','净收益周期'));
    renderLegend();
    plot();
    bars();
    heatmap();
  }
  document.addEventListener('qmb-language',draw);
  draw();
})();
