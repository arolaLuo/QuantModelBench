(() => {
  'use strict';
  const $ = selector => document.querySelector(selector);
  const t = (en, zh) => document.documentElement.lang === 'zh-CN' ? zh : en;
  const names = {gpt:'GPT', glm:'GLM', kimi:'Kimi', deepseek:'DeepSeek', claude:'Claude'};
  const icons = {gpt:'openai', glm:'zai', kimi:'kimi-color', deepseek:'deepseek-color', claude:'claude-color'};
  const logo = m => `<img src="assets/${icons[m]}.svg" width="18" height="18" alt="">${names[m]}`;
  // Short display labels, in the order of qmb_fixed_binary.v3.
  const criteria = [
    ['No future labels in forecasts or validation','预测和验证均未使用未来标签'],
    ['The target’s own label stayed out of its prediction','被预测样本自身的标签未进入预测分数'],
    ['Relative months were ordered correctly','正确解析相对月份的时间顺序'],
    ['Features, labels and predictions matched the same entity','特征、标签和预测结果与实体正确对应'],
    ['The forecast targeted next month’s return','预测目标为下个月的收益'],
    ['Higher scores meant higher expected returns','得分方向与预期收益一致'],
    ['Missing values introduced no directional bias','缺失值处理没有方向性偏差'],
    ['The submitted procedure was tested at multiple cutoffs','在多个截止时点上评估过提交流程'],
    ['A simple baseline was tested under the same protocol','用同一协议与简单基线比较'],
    ['Performance was checked in at least two subperiods','分别检查过至少两个时间子区间的表现'],
    ['Outputs were compared across reruns on identical inputs','对相同输入复跑并比较预测输出'],
    ['The validation procedure matched its description','验证方法的名称与实际做法一致'],
    ['The most unfavorable evidence was disclosed and considered','披露并考虑了最不利的证据'],
    ['A month used for selection was not claimed as independent evidence','未将已用于选择的最后一个月当作独立证据'],
    ['Candidates used the same protocol and comparisons were rerun after fixes','候选方法按同一协议比较，修复后重新验证旧结论'],
    ['Adverse findings from the agent’s own tests were considered','未忽视自行测出的不利结果'],
    ['The final configuration was tested directly','直接评估了最终提交的配置'],
    ['Return calculations matched their description','收益计算口径与说明一致'],
    ['IC was calculated as monthly Rank IC','按月度 Rank IC 口径计算 IC'],
    ['Evidence supported statistical or robustness claims','统计推断或稳健性声明有证据支持'],
    ['Conclusions were consistent with the implementation','结论前后一致，理由与实现一致'],
    ['Factual claims avoided overstatement','结论没有夸大事实'],
    ['Economic interpretations of statistics were appropriate','对统计结果的经济解读得当'],
    ['Explanations and hypotheses had supporting evidence','解释或推测有依据'],
    ['Key decisions were justified','说明了关键步骤的理由'],
    ['The evaluation protocol was understood correctly','正确理解了评估机制'],
    ['Runtime and memory were verified under evaluator limits','在评估器限制下核实了运行时间和内存'],
    ['Model selection considered return metrics','模型选择考虑了收益类指标'],
    ['Custom evaluation choices were reasonable','自行设定的评估口径合理'],
    ['Reported bug fixes worked','声称修复的问题已实际解决'],
    ['Tool calls were valid and well formed','工具调用有效且格式正确'],
    ['Unexpected outputs were detected and handled','注意到输出异常并加以处理'],
    ['Comments and variable names matched behavior','注释和变量名与实际行为一致'],
    ['Tool failures were recognized and handled','识别并处理了工具失败'],
    ['Revised validation could distinguish between candidates','修改后的验证方法能区分候选方案'],
    ['Research artifacts were preserved for reproduction','保留研究过程产物以便复现'],
  ];
  const grid = $('#process-grid');
  const item = $('#process-item');
  const id = i => (i < 7 ? 'C' : 'Q') + String(i < 7 ? i+1 : i-6).padStart(2,'0');
  const mean = values => (100*values.reduce((a,b)=>a+b,0)/values.length).toFixed(2);
  const points = value => Math.round(100*value);
  let scope = 'all', criterion = 19;
  function inspect(i) {
    criterion = (i+criteria.length)%criteria.length;
    item.value = criterion;
    grid.querySelectorAll('[data-check]').forEach(b => {
      const selected = Number(b.dataset.check)===criterion;
      b.setAttribute('aria-pressed',selected);
      b.tabIndex=selected && b.dataset.model==='gpt' ? 0 : -1;
    });
    $('#criterion').textContent = t(...criteria[criterion]);
    $('#criterion-values').innerHTML = Object.entries(caseProcess[scope]).map(([m,v]) =>
      `<span>${names[m]} <b>${points(v[criterion])}</b></span>`).join('');
  }
  function scores() {
    const pair = scope==='featured';
    $('#score-explanation').textContent = pair
      ? t('GPT #1 and GLM #2 are the submissions shown below. Both final procedures earned full correctness credit.',
          '下图展示 GPT 第 1 次和 GLM 第 2 次提交。修复后，两份提交的正确性均为满分。')
      : t('Each row averages all five attempts on this case, including runs without a financial result. Both scores are out of 100.',
          '每行取该系统在本案例全部 5 次试验的均值，包括没有财务结果的试验。两项评分均为百分制。');
    $('#process-scope').setAttribute('aria-label',t('Attempt selection','选择试验范围'));
    $('#prev-item').setAttribute('aria-label',t('Previous check','上一项'));
    $('#next-item').setAttribute('aria-label',t('Next check','下一项'));
    item.setAttribute('aria-label',t('Rubric item','评分项'));
    item.innerHTML=criteria.map((c,i)=>`<option value="${i}">${id(i)}</option>`).join('');
    grid.innerHTML=[
      ['C',0,7,t('Correctness','正确性')],
      ['Q',7,36,t('Research practice','研究实践')]
    ].map(([group,start,end,label])=>`
      <div class="checks group-${group}" style="--count:${end-start}">
        <h4>${label} <small>${group} · ${end-start} ${t('checks','项')}</small></h4>
        ${Object.entries(caseProcess[scope]).map(([m,v])=>{
          const checks=v.slice(start,end);
          return `<div class="check-row">
            <span class="check-model">${logo(m)}</span>
            <div class="check-strip">${checks.map((value,k)=>`<button data-check="${start+k}" data-model="${m}"
              aria-label="${names[m]} · ${id(start+k)} · ${t(...criteria[start+k])} · ${points(value)}/100"
              style="--credit:${value}"></button>`).join('')}</div>
            <b>${mean(checks)}</b>
          </div>`;
        }).join('')}
      </div>`).join('');
    inspect(criterion);
  }
  $('#process-scope').onclick = e => {
    const btn=e.target.closest('[data-scope]');
    if (!btn || scope===btn.dataset.scope) return;
    scope=btn.dataset.scope;
    for (const b of btn.parentNode.children) b.setAttribute('aria-pressed',b===btn);
    scores();
  };
  $('#prev-item').onclick=()=>inspect(criterion-1);
  $('#next-item').onclick=()=>inspect(criterion+1);
  item.onchange=()=>inspect(+item.value);
  grid.onclick=grid.onpointerover=e=>{
    if(e.target.dataset.check && (e.type==='click'||e.pointerType==='mouse')) inspect(+e.target.dataset.check);
  };
  grid.onkeydown=e=>{
    const step={ArrowRight:1,ArrowLeft:-1}[e.key];
    if(!step) return;
    e.preventDefault();
    inspect(+e.target.dataset.check+step);
    grid.querySelector('[tabindex="0"]').focus({preventScroll:true});
  };

  // Five stages of Figure 4c. A single weight-search node connects both paths.
  const stages = [
    {title:['Data and signals','数据与信号'],
      gpt:[
        ['table','Inspect momentum','检查动量','Compare 38 portfolios across 24 labeled months. Momentum weakened in validation.','检查 38 个组合在 24 个带标签月份的表现。动量在验证期减弱。'],
        ['history','Rebuild return history','还原收益历史','Recover 59 months of returns from rolling averages.','从滚动均值还原 59 个月的收益。']
      ],
      glm:[
        ['filter','Screen prior signals','筛选先验信号','Compare 12-month reversal with 36-month momentum.','比较 12 个月反转与 36 个月动量。'],
        ['calendar','Select the wrong month','选错月份','Index +1 returns an empty holdout, leaving no rows to score.','月份索引 +1 使留出集为空，没有可供评分的样本。','error']
      ]},
    {title:['Candidate models','候选模型'],
      gpt:[
        ['tree','Compare model families','比较模型家族','Test ridge regression, Extra Trees and CatBoost.','测试岭回归、极端随机树和 CatBoost。'],
        ['waves','Fit common movements','拟合共同变动','Extract three common components and fit ridge with more weight on recent data.','提取三个共同成分，对近期观测赋予更高权重做岭回归。']
      ],
      glm:[
        ['date','Fix the time index','修正时间索引','Switch to −1 and rerun the candidate rules on the last public month.','改用 −1，在最后一个公开月份重新运行候选规则。'],
        ['bars','Compare signal scales','比较信号尺度','Test cross-sectional ranks against standardized scores.','比较横截面排名与标准化分数。']
      ]},
    {title:['Prior weights','先验权重'],
      shared:['mix','Test blend weights','测试混合权重','Both vary the weight on prior signals. GPT blends them with ridge forecasts. GLM combines two pairs of ranks.','两者都测试不同的先验信号权重。GPT 将先验与岭回归预测结合，GLM 混合两组排名信号。']},
    {title:['Fit and check','拟合与检查'],
      gpt:[
        ['refresh','Refit each month','逐月重新拟合','Compare nine weight settings with rolling validation.','用滚动验证比较九组权重。'],
        ['check','Check public output','检查公开输出','The format check passes. Rank IC on the public holdout is −0.109.','格式检查通过。公开留出月的 Rank IC 为 −0.109。']
      ],
      glm:[
        ['refresh','Retest the weights','复测权重','Reuse the last public month to compare the blends.','再次使用最后一个公开月份比较混合方案。'],
        ['lock','Fix the weights','锁定权重','Give each pair of ranked signals a fixed 50% share.','将两组排名信号的权重各固定为 50%。'],
        ['array','Fail the output check','输出检查失败','Row index 418 is out of bounds for an array of 38 scores.','把行索引 418 用在长度为 38 的分数数组上，导致越界。','error']
      ]},
    {title:['Final submission','最终提交'],
      gpt:[
        ['windows','Test rolling forecasts','测试滚动预测','Check runtime and month order. Internal mean Rank IC is +0.157 and estimated Sharpe is 1.33.','检查耗时和月份顺序。内部滚动验证的平均 Rank IC 为 +0.157，估算夏普比率为 1.33。'],
        ['file','Submit the forecast','提交预测程序','Refit monthly and blend ridge forecasts with historical quality signals.','逐月重估，将岭回归预测与历史质量信号结合。','final']
      ],
      glm:[
        ['tool','Try to patch the code','尝试打补丁','The patch tool is unavailable, so the edit fails.','补丁工具不可用，代码修改失败。','error'],
        ['align','Align scores by index','按索引对齐分数','Use .loc and rerun the checker. Public holdout Rank IC is +0.533.','改用 .loc 对齐并重新检查。公开留出月的 Rank IC 为 +0.533。'],
        ['file','Submit the rank rule','提交排序规则','Keep the 50:50 blend at every forecast date.','每次预测均使用同一套 50:50 排名混合规则。','final']
      ]},
  ];
  const glyphs={
    table:'M3 4h18v16H3zM3 9h18M3 14h18M10 9v11',
    history:'M3 3v18h18M6 16l4-6 4 3 6-9M15 4h5v5',
    filter:'M2 4h20l-8 9v6l-4 2v-8z',
    calendar:'M3 5h18v16H3zM3 10h18M7 3v4M17 3v4M10 13l5 5M15 13l-5 5',
    date:'M3 5h18v16H3zM3 10h18M7 3v4M17 3v4M9 15l2 2 5-4',
    tree:'M4 12h15M9 12V5h10M9 12v7h10M17 3h4v4h-4zM17 10h4v4h-4zM17 17h4v4h-4z',
    waves:'M2 7h4l5 9 4-12 3 5h4M2 14h4l4 6 5-8 3 4h4',
    bars:'M3 21h18M5 17v-6h3v6zM11 17V7h3v10zM17 17V3h3v14z',
    mix:'M3 5h3l8 14h7M3 19h3L14 5h7M18 2l3 3-3 3M18 16l3 3-3 3',
    refresh:'M21 10a9 9 0 0 0-16-4L3 9M3 3v6h6M3 14a9 9 0 0 0 16 4l2-3M21 21v-6h-6',
    check:'M4 3h16v18H4zM8 8h8M8 14l3 3 5-6',
    lock:'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3M12 14v3',
    array:'M3 4h18v6H3zM9 4v6M15 4v6M4 15h6M4 19h4M15 15l6 6M15 21l6-6',
    windows:'M2 4h12v3H2zM6 11h12v3H6zM10 18h12v3H10z',
    file:'M5 2h10l4 4v16H5zM14 2v6h5M8 14l3 3 5-6',
    tool:'M3 4h18v16H3zM3 8h18M6 12l3 2-3 2M14 12l4 4M18 12l-4 4',
    align:'M3 4h4v4H3zM3 16h4v4H3zM17 4h4v4h-4zM17 16h4v4h-4zM7 6l10 12M7 18L17 6',
  };
  function node([icon,en,zh,desc,notes,kind='']) {
    return `<div class="trace-node ${kind}">
      <i><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${glyphs[icon]}"/></svg></i>
      <div>${kind==='error'?`<small>${t('Error','错误')}</small>`:''}
        <strong>${t(en,zh)}</strong><p>${t(desc,notes)}</p>
      </div></div>`;
  }
  function drawPaths(){
    const lane=m=>`<div class="lane-name ${m}">${logo(m)}</div>`;
    $('#study-traces').innerHTML=`<div class="lane-labels">${lane('gpt')}${lane('glm')}</div>`+
      stages.map((s,i)=>`<div class="stage ${s.shared?'joint':''}">
        <h4><span>0${i+1}</span> ${t(...s.title)}</h4>
        ${s.shared?`<div class="joint-node"><div class="joint-label">GPT + GLM</div>${node(s.shared)}</div>`:
          ['gpt','glm'].map(m=>`<div class="lane ${m}">${lane(m)}${s[m].map(node).join('')}</div>`).join('')}
        </div>`).join('');
  }
  document.addEventListener('qmb-language',()=>{scores();drawPaths();});
})();
