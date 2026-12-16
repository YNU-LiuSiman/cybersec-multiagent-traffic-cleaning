const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
const paths={
 net:'M9 3h6v5H9zM3 16h6v5H3zM15 16h6v5h-6zM12 8v4m-6 4v-4h12v4',
 compare:'M3 3v18h18M8 16v-5m5 5V5m5 11V9',
 layers:'m3 7 9-5 9 5-9 5zM3 12l9 5 9-5M3 17l9 5 9-5',
 list:'M8 5h13M8 12h13M8 19h13M3 5h.4M3 12h.4M3 19h.4',
 audit:'M5 3h10l4 4v14H5zM14 3v5h5M8 12h7M8 16h5',
 play:'M6 4v16l14-8z',pause:'M6 5h4v14H6zM14 5h4v14h-4z',next:'M5 5v14l10-7zM19 5v14',prev:'M19 5v14L9 12zM5 5v14',
 left:'M14 6l-6 6 6 6',right:'m10 6 6 6-6 6',down:'m6 10 6 6 6-6',go:'M5 12h14m-6-6 6 6-6 6',
 full:'M3 9V3h6m6 0h6v6M3 15v6h6m6 0h6v-6',fit:'M3 8h5V3m8 0v5h5M3 16h5v5m8 0v-5h5',plus:'M12 5v14M5 12h14',minus:'M5 12h14',
 close:'M5 5l14 14M19 5 5 19',doc:'M4 3h16v18H4zM8 8h8M8 12h8M8 16h5',
 keyboard:'M2 5h20v14H2zM6 9h.1M10 9h.1M14 9h.1M18 9h.1M6 12h.1M10 12h.1M14 12h.1M18 12h.1M8 15h8',
 terminal:'M3 4h18v16H3zM6 9l3 3-3 3m6 0h4',
 expand:'M7 4H4v3M17 4h3v3M7 20H4v-3m13 3h3v-3M9 9 4 4m11 5 5-5M9 15l-5 5m11-5 5 5',
 download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
 screen:'M3 4h18v13H3zM9 21h6M12 17v4m-2-13 5 2.5-5 2.5z',
 table:'M3 4h18v16H3zM3 9h18M3 14h18M9 9v11',
 db:'M3 6a9 3 0 1 0 18 0 9 3 0 1 0-18 0v12a9 3 0 0 0 18 0V6M3 12a9 3 0 0 0 18 0',
 shield:'m12 2 8 3v6c0 5-4 9-8 11-4-2-8-6-8-11V5zM8 11l3 3 5-5',
 lock:'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3m-4 5v2',
 pulse:'M2 12h5l3-8 4 16 3-8h5',
 spark:'M9 3C8 10 7 11 2 12c5 1 6 2 7 9 1-7 2-8 7-9-5-1-6-2-7-9zm9-1v6m-3-3h6m-2 10v6m-3-3h6',
 clean:'M4 5h16l-6 8v6l-4 2v-8z',check:'m4 12 5 5L20 6',
 reset:'M3 4v6h6M4 9a9 9 0 1 1 0 7',
 info:'M12 22a10 10 0 1 1 0-20 10 10 0 1 1 0 20M12 11v6M12 7v.1',
 clock:'M12 22a10 10 0 1 1 0-20 10 10 0 1 1 0 20M12 6v6l4 2',cross:'M3 12h18M12 3v18M12 5a7 7 0 1 0 0 14 7 7 0 0 0 0-14'
};
const I=k=>`<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[k]}"/></svg>`;
const ico=(key,i,label,dis=false)=>`<button class="icon" data-act="${key}" aria-label="${label}" title="${label}" ${dis?'disabled':''}>${I(i)}</button>`;
const btn=(key,i,label,cls='')=>`<button data-act="${key}" class="btn ${cls}">${I(i)}${label}</button>`;
const esc=t=>String(t).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const num=v=>Number(v).toLocaleString('en-US'), f=(v,n=4)=>Number(v).toFixed(n),pct=(v,n=2)=>f(100*v,n)+'%',signed=v=>(v>0?'+':'')+f(v);
const id=i=>'0'+(i+1), node=i=>'节点 '+id(i),formatTime=s=>Math.floor(s/60).toString().padStart(2,'0')+':'+Math.floor(s%60).toString().padStart(2,'0');
const seg=(key,labels,choice)=>`<div class="seg">${labels.map((v,i)=>`<button data-${key}="${i}" class="${i===choice?'active':''}" aria-pressed="${i===choice}">${v}</button>`).join('')}</div>`;
const pp=(k,v)=>`<div class="pair between"><span>${k}</span><strong>${v}</strong></div>`;
const raw=(d,label='查看原始统计')=>`<details><summary>${label}</summary><pre>${esc(JSON.stringify(d,null,2))}</pre></details>`;
const pages=['协同工作台','实验对照','跨集验证','执行审计'];
const N=DATA.nodes, local=/^[a-f0-9]{40}$/.test(session);
const criterion=['记录数','归一化互信息','疑似噪声率','清洗后记录数'];
let page=0,step=0,sel=0,mode=0,pane=0,elapsed=0,speed=1,running=false,prevTime=0,raf=0;
let method=3,model=0,slice=2,auditMode=0,filter=-1,presenter=false,notifyTimer;
let pollTimer;
const modelName=()=>model?'HistGB':'RF';
const title=(s,meta,tools)=>`<div class="title between"><div class="row title-main"><h1>${s}</h1><div class="meta">${meta}</div></div><div class="row topactions">${tools}</div></div>`;
const viewport=()=>document.fullscreenElement?'fit':'full';
function renderTop(){
 $('nav').innerHTML=pages.map((v,i)=>`<button data-page="${i}" ${page===i?'class="active" aria-current="page"':''}>${I(['net','compare','layers','audit'][i])}${v}</button>`).join('');
 $('#util').innerHTML=`<button data-act="${!local&&location.protocol==='https:'?'about':'run'}" class="row state ${busy(state.job)?'busy':''} ${!connected?'disconnected':''}"><i class="dot"></i>${!local?(location.protocol==='https:'?'公开演示':'离线回放'):!connected?'本地未连接':busy(state.job)?'实验运行中':'本地已连接'}${I('down')}</button><i class="divider"></i>${ico('keys','keyboard','快捷键') }${ico('full',viewport(),'切换全屏')}`
}
function moveSel(i){
 sel=(i+4)%4;focusNode=sel;pane=hasTrace()?1:0;
 if(record&&busy(record)){follow=false;$('.progress').outerHTML=runStrip()}
 drawScene();inspect()
}
function stageHeadline(){
 return presenter?panelTitles[step]:'多智能体协同治理'
}
function drawScene(){
 const c=$('.map');if(!c)return;
 const nodes=actualNodes(),n=nodes[sel];
 c.classList.toggle('tablemode',mode===1);
 const head=`<div class="viewhead between"><h2 class="row">${I('net')}协同拓扑</h2>${seg('mode',[I('layers')+'拓扑',I('table')+'数据'],mode)}</div>`;
 if(mode===1){
  c.innerHTML=head+`<div class="gridview"><div class="rowline label"><span>节点</span>${criterion.map(t=>`<span>${t}</span>`).join('')}</div>
  ${nodes.map((n,i)=>`<button class="rowline ${i===sel?'active':''}" data-node="${i}"><span>${node(i)}</span>${criterion.map((_,j)=>`<span class="num ${!record&&step===j?'orange':''}">${viewMetric(i,j)}</span>`).join('')}</button>`).join('')}
  <p>归一化互信息衡量字段与标签的关联。${record?'当前比较字段为 '+esc(cache.feature||'待计算')+'。未生成的指标以横线标记。':'疑似噪声率来自排除可疑字段、豁免稀有类后的复查。'}</p></div>`;return
 }
 if(!c.querySelector('canvas')){
  c.innerHTML=head+`<div class="stage"><canvas aria-label="四个节点、协调智能体与 Python 执行器"></canvas>
  ${nodes.map((v,i)=>`<button class="marker side${i%2}" data-node="${i}"><strong>${node(i)}</strong><small></small></button>`).join('')}
  <button class="marker core" data-act="hub"><strong>协调智能体</strong><small></small></button>
  <button class="marker engine" data-act="engine"><strong>执行器</strong><small></small></button><div class="telemetry"></div></div>
  <div class="viewfoot between"><span class="row">${I('lock')}仅共享统计摘要</span><div class="shots row"><button data-act="fit">${I('expand')} 全景</button>${nodes.map((_,i)=>`<button data-node="${i}" aria-label="聚焦节点 ${id(i)}">${id(i)}</button>`).join('')}<button data-act="hub">协调</button><button data-act="engine">执行</button></div></div>`;
  c.update=circuit.mount($('.stage'))
 }
 $$('.marker').forEach((b,i)=>{
  b.classList.toggle('chosen',flow.active.includes(i));
  b.querySelector('small').textContent=hasTrace()?statusText(i):i<4?showVal(nodes[i].rows)+' 条':i===4?'协调端':'Python';
 });
 $$('.shots button').forEach((b,i)=>b.setAttribute('aria-pressed',i===focusNode+1));
 const attrs=focusNode>=4?roleInfo(focusNode):nodeTelemetry(sel);
 $('.telemetry').innerHTML=`<div class="between"><h2>${focusNode===4?'协调智能体':focusNode===5?'Python 执行器':node(sel)}</h2>${ico('fit','close','返回全景')}</div>${attrs.map(a=>pp(...a)).join('')}`;
 c.update(focusNode,focusNode,flow)
}
const rare=Object.entries(DATA.rare);
function donut(){
 let sum=0;
 return `<div class="donut"><div class="ring"><svg viewBox="0 0 152 152" aria-label="四类稀有样本构成">${rare.map(([k,t],i)=>{
   const r=t/1682*100, offset=sum;sum+=r;
   return `<circle cx="76" cy="76" r="62" pathLength="100" data-ring="${i}" stroke-width="17" stroke="${circuit.pal[i]}" fill="none" stroke-dasharray="${r-.65} ${100-r+.65}" stroke-dashoffset="${-offset}"><title>${k}  ${t} 条，${pct(t/1682)}</title></circle>`
 }).join('')}</svg><div class="ringtext"><span class="num">1,682</span><small>稀有样本</small></div></div>
 <div class="keys">${rare.map(([k,t],i)=>`<div class="key row" data-ring="${i}"><i class="dot" style="background:${circuit.pal[i]}"></i>${k}<span class="num">${t}</span></div>`).join('')}</div></div>`
}
function chart(vals,fmt,highlight=sel){
 return `<div class="bars">${vals.map((v,i)=>`<button class="hbar ${highlight===i?'selected':''}" data-node="${i}"><span>${node(i)}</span><span class="track"><b style="width:${v/Math.max(...vals)*100}%"></b></span><span class="num">${fmt(v)}</span></button>`).join('')}</div>`
}
function facts(){
 const step=[0,0,1,2,2,3,3][flow.stage];
 let i=sel,n=N[i],tag,summary,heading,figure,decision,why;
 if(step===0){
 [tag,summary,heading,figure,decision,why]=[
 ['稀有类集中','四类稀有攻击仅出现在这个节点，占本节点记录的 19.37%。','稀有攻击分布',donut(),'优先保护稀有样本','Worms 只有 44 条。清洗前先核对各节点的类别分布。'],
 ['参照节点','流量覆盖六个类别，没有发现损坏行。字节数与包数、平均包长相符。','节点概况','<div>'+pp('流量记录','25,777 条')+pp('正常流量接收字节中位数','354')+pp('接收字节守恒比','1.0 ×')+'</div>','建立参照','比较同一类正常流量，降低攻击占比不同带来的干扰。'],
 ['量纲异常','正常流量的接收字节中位数是其他节点的 1,000 倍，另有 355 条损坏记录。','接收字节中位数（正常流量）',chart(N.map(x=>x.median),num),'核对字节守恒关系','收发两个方向的字节守恒比也都是 1,000。该节点还需对齐三个字段名。'],
 ['可疑字段','采集字段 collector_tag_score 几乎能单独预测标签。这种关联能否在其他节点上复现？','本地巡检','<div>'+pp('归一化互信息','1.0002')+pp('损坏记录','0 条')+pp('接收字节守恒比','1.0 ×')+'</div>','排查标签泄漏','把同一字段和其他节点作比较，判断模型是否利用了只在本地有效的线索。']
 ][i];
 }else if(step===1){
 tag=i===3?'关联异常':'低关联';summary='比较采集字段 collector_tag_score 与攻击标签的关联。数值越大，字段包含的标签信息越多。';
 heading='归一化互信息';figure=chart(N.map(x=>x.mi),v=>f(v));
 decision='排除可疑字段再复查';why='节点 04 的关联值接近 1，其他节点最高只有 0.0041。协调器要求排除该字段再检查标签。';
 }else if(step===2){
 tag=['稀有类集中','参照节点','单位异常','疑似错标'][i];
 summary='四个节点都排除了可疑字段，并对稀有类别设置豁免。本地置信学习重新估计了疑似错标的比例。';
 heading='疑似噪声率';figure=chart(N.map(x=>x.noise),v=>pct(v));
 decision=['保留该节点记录','保持原样','修复单位，保留标签','仅在节点 04 局部去噪'][i];
 why=['四类稀有样本都集中在这里，字节关系也正常。单凭 10.86% 的可疑比例，无法认定标签有错。','模型对原标签的平均预测概率为 0.8190，与节点 03 的结果接近。','可疑比例接近节点 02。处理字段、损坏行和单位问题即可。','疑似噪声率为 21.11%，模型对原标签的平均预测概率仅 0.4496，节点 02 为 0.8190。'][i];
 }else{
 tag=['已保留','已保留','已修复','已去噪'][i]; summary=['四类稀有攻击样本共 1,682 条全部保留。留存率衡量训练样本保留情况，测试召回率需单独评估。','全部记录保留。与其余三个节点一起剔除可能泄漏标签的采集字段。','对齐三个字段名，移除 355 条损坏记录，再将三个数值字段乘以 0.001。','排除采集字段后移除 5,053 条疑似错标记录。本次样本级噪声识别精确率为 91.0%。'][i];
 heading='执行审计';figure='<div>'+pp('处理前',num(n.rows)+' 条')+pp('移除',num(n.rows-n.final)+' 条')+pp('保留',num(n.final)+' 条')+'</div>';
 decision='四节点合并完成';why='本次随机森林 Macro-F1 从 0.4837 提高到 0.5149。切换到实验对照查看全部十组结果。';
 }
 return `<div class="block"><div class="between"><div class="row"><h2>${node(i)}</h2><span class="pill ${step===3?'green':'orange'}">${tag}</span></div><div class="row turn">${ico('backNode','left','上一节点')}${ico('nextNode','right','下一节点')}</div></div>
 <p>${summary}</p></div>
 <div class="block figure"><div class="chart-title">${heading}</div>${figure}</div>
 <div class="verdict"><div class="row">${I(step===3?'check':'spark')}${decision}</div><p>${why}</p></div>
 <button class="textbtn" data-act="evidence"><span class="row">${I('audit')}查看${['巡检摘要','对比依据','追问记录','执行记录'][step]}</span>${I('go')}</button>`
}
function bindDonut(){
 $$('[data-ring]').forEach(el=>{
  const highlight=on=>{
    const i=+el.dataset.ring;
    $$('.ring circle').forEach((e,j)=>{e.style.opacity=!on||j===i?1:.25;e.style.strokeWidth=on&&i===j?20:17});
    $('.ringtext .num').textContent=on?pct(rare[i][1]/1682,1):'1,682';
    $('.ringtext small').textContent=on?rare[i][0]:'稀有样本';
  };
  el.onmouseenter=()=>highlight(true);el.onmouseleave=()=>highlight(false);
 })
}
function playback(){
 return `<div class="card player"><div class="row transport">${ico('prev','prev','上一阶段',step===0)}<button class="play" data-act="play" aria-label="播放"></button>${ico('next','next','下一阶段',step===6)}</div>
 <div class="timearea"><div class="stageNames">${stages.map((s,i)=>durations[i]==null?'':`<button class="${i===step?'on':''}" data-step="${i}"><span class="num">${id(i)}</span>${s}</button>`).join('')}</div>
 <div class="seek"><div class="line"></div>${durations.filter(t=>t>0).map(t=>`<i style="left:${t}%"></i>`).join('')}<input type="range" min="0" max="100" step=".1" aria-label="回放时间（秒）"></div></div>
 <div class="row clockbox"><time><span id="time"></span><span class="muted"> / 01:40</span></time><button class="btn" data-act="speed" title="切换播放速度">${speed}×</button>${ico('reset','reset','回到起点')}</div></div>`
}
function workspace(){
 return title(stageHeadline(),topMeta(),toolbar())+
 `<section class="dashboard"><div class="card workspace"><div class="map"></div>${record&&!hasTrace()&&!busy(record)?liveStats():processBanner()}</div><aside class="card inspector"></aside></section>${reviewing()?playback():runStrip()}`;
}
function showTime(){
 if(page||!reviewing()||!$("#time"))return;
 $('#time').textContent=formatTime(elapsed);
 $('.seek').style.setProperty('--pc',elapsed+'%');
 $('.seek input').value=elapsed;
 const icon=running?'pause':elapsed>=100?'reset':'play';
 if($('.play').dataset.icon!==icon){
  $('.play').dataset.icon=icon;$('.play').innerHTML=I(icon);
  $('.play').setAttribute('aria-label',running?'暂停':elapsed>=100?'重新播放':'播放');
 }
}
function pause(){if(running)setPanelMotion('pause');running=false;cancelAnimationFrame(raf);showTime()}
function seek(t,force=false){
 if(!reviewing())return;
 elapsed=Math.min(100,Math.max(0,t));
 const idx=Math.max(0,story.findLastIndex(c=>c.at<=elapsed+.00001));
 if(idx!==cursor||force){
  cursor=idx;
  updateFlow(true);
  drawScene();inspect();
  $('.stats').outerHTML=processBanner();
  $$('.stageNames button').forEach(b=>{const on=+b.dataset.step===step;b.classList.toggle('on',on);b.setAttribute('aria-pressed',on)});
  $('[data-act="prev"]').disabled=!durations.slice(0,step).some(x=>x!=null);
  $('[data-act="next"]').disabled=!durations.slice(step+1).some(x=>x!=null);
  $('h1').textContent=stageHeadline()
 }
 showTime()
}
function tick(now){
 if(!running)return;
 const t=elapsed+(now-prevTime)/1000*speed;prevTime=now;
 seek(t);
 if(elapsed>=100)pause();else raf=requestAnimationFrame(tick)
}
function toggle(){
 if(!reviewing())return;
 if(!running&&(pane!==0||mode!==0)){pane=mode=0;seek(elapsed,true)}
 if(running){pause();return}
 if(elapsed>=100)seek(0,true);
 setPanelMotion('play');running=true;prevTime=performance.now();showTime();raf=requestAnimationFrame(tick)
}
const methods=['直接合并','孤立森林','全局置信学习','固定规则','去掉协调器','去掉正常流量锚点','去掉稀有类豁免','完整方案','已知故障参考'];
const explain=[
 '通用预处理后直接合并。稀有样本都在，但单位错误、列名差异和标签噪声也保留下来。',
 '合并后用孤立森林筛除约 5% 的记录。离群程度无法指出哪个字段需要换算单位。',
 '项目实现的全局置信学习在合并后统一去噪。没有稀有类豁免，四类稀有样本的留存率降至 73.96%。',
 '两种方案都找全了单位错误。固定规则还对持有稀有样本的健康节点下达了 100 次错误操作，完整方案为 0 次。',
 '去掉协调器后平均分类得分更高，但单位错误召回、字段别名匹配和坏行修复都降至 0。分数升高的原因仍需验证。',
 '用整表分位数替代正常流量分位数后，单位故障召回从 100% 降到 90%。',
 '这十组中，协调器都没有对稀有样本所在节点执行局部去噪。因此关闭执行器豁免后，结果没有变化。',
 '在十组故障实验中，完整方案没有误改稀有样本所在节点。但在额外三组完全无故障的对照中，三组都触发了局部去噪。',
 '该参照方法可以读取注入故障的正确答案。修复故障后，分类分数仍然受到训练分布影响。'
];
function paired(){
 const j=method===7?0:method,key=modelName()+'_macro_f1';
 const scores=i=>DATA.metrics.filter(m=>m.method===DATA.main[i].method).sort((a,b)=>a.seed-b.seed).map(m=>Number(m[key]));
 const full=scores(7),base=scores(j),diff=full.map((v,i)=>+(v-base[i]).toFixed(4));
 return {full,base,diff,j}
}
function compare(){
 const key=modelName(),{full,base,diff,j}=paired(),metric=k=>+DATA.main[k][key+'_macro_f1_mean'];
 const delta=metric(7)-metric(j),max=Math.max(.001,...diff.map(Math.abs));
 const cp=DATA.control.find(m=>m.method===DATA.main[method].method);
 const wins=diff.filter(v=>v>0).length, ties=diff.filter(v=>v===0).length;
 const rows=DATA.main.map((m,i)=>{
   const v=metric(i),sd=+m[key+'_macro_f1_sd'];
   return `<button class="mrow ${i===7?'full':''} ${i===method?'selected':''}" data-method="${i}" aria-pressed="${i===method}">
   <span>${methods[i]}</span>
   <span class="dotplot"><i style="left:${(v-sd-.39)/.16*100}%;width:${sd*2/.16*100}%"></i></span>
   <span class="mono">${f(v)} <span>± ${f(sd)}</span></span><span class="mono">${pct(m.rare4_train_retention_mean,1)}</span></button>`
 }).join('');
 return title('实验对照','归档 · UNSW-NB15 <em>/</em> SEEDS 100–109',seg('model',['随机森林','HistGB'],model)+btn('export','download','导出数据'))+
 `<div class="analysisgrid"><section class="card datapanel">
  <div class="between"><h2>十分类 Macro-F1</h2><small>10 组均值与标准差</small></div>
  <div class="scroll"><div class="whole">
  <div class="mrow label"><span>选择对照方法</span><span class="between"><span>0.39</span><span>0.47</span><span>0.55</span></span><span>均值<span class="sd"> ± 标准差</span></span><span>稀有类留存</span></div>${rows}</div></div>
  <div class="caption"><i class="dot orange"></i>完整方案　　<i class="dot teal"></i>所选对照　　<span class="sd">横线为 ±1 个标准差</span></div>
  </section>
  <section class="card datapanel details">
   <div class="between"><h2>${methods[j]}与完整方案</h2>${ico('about','info','指标说明')}</div>
   <div class="pairmetric between"><div><small>${methods[j]}</small><div class="num teal">${f(metric(j))}</div></div>${I('go')}<div><small>完整方案</small><div class="num orange">${f(metric(7))}</div></div></div>
   <div>${pp('完整方案得分变化',signed(delta))}${pp('所选方法 · 稀有类平均召回',pct(DATA.main[method][key+'_rare4_recall_mean']))}
   ${cp?pp('所选方法 · 单位错误精确率',pct(cp.unit_drift_P)):pp('所选方法 · 二分类 F1',f(DATA.main[method][key+'_binary_f1_mean']))}</div>
   <div class="verdict"><div class="row">${I('spark')}${methods[method]}的表现</div><p>${explain[method]}</p></div>
   <button class="textbtn" data-act="pairs">查看 10 组配对数值 ${I('go')}</button>
  </section>
  <section class="card datapanel change">
   <div class="between"><h2>逐组得分差值</h2><small>完整方案 − ${methods[j]}　　<span class="teal">${wins} 组更高</span>　${ties} 组持平　<span class="orange">${10-wins-ties} 组更低</span></small></div>
   <div class="deltas">${diff.map((v,i)=>`<button class="delta" data-pair="${i}" title="Seed ${100+i}  ${f(base[i])} → ${f(full[i])}"><span class="mono ${v<0?'orange':v>0?'teal':''}">${signed(v)}</span><span class="mini"><i class="${v<0?'neg':''}" style="height:${Math.abs(v/max)*49}%"></i></span><small>${100+i}</small></button>`).join('')}</div>
  </section>
 </div>`
}
const cicMark=(v,bad)=>v?`<b class="${bad?'teal':'orange'}">${bad?'检出':'误报'}</b>`:'<span class="dim">—</span>';
function cross(){
 const item=DATA.cic[slice],bad=item.ground_truth!=='clean';
 const expl=bad?(slice===1?'只看正常流量，前向总字节的中位数仍是 64,000，参照值为 64。字节守恒比也为 1,000，两条证据都支持换算单位。':'实验将 25% 的标签翻转。本地置信学习标记了 16.32% 的记录。注入比例和检出的可疑比例是两个不同的量。'):
 (item.static_flagged?'固定规则把流量构成的变化判成了故障。':'两种方法都保留这个分片。')+'字节数与包数、平均包长相符，攻击占比本身不能证明采集数据有误。';
 return title('跨数据集验证','归档 · CICIDS-2017 <em>/</em> 9 个分片',btn('about','info','验证说明'))+
 `<div class="analysisgrid cross"><div class="card datapanel">
  <div class="between"><h2>攻击占比与数据故障</h2><small>点击分片查看判断依据</small></div>
  <div class="scroll"><div class="slices"><div><span>DDoS 占比</span><span>分片编号</span><span>注入故障</span><span>固定规则</span><span>完整方案</span></div>
   ${DATA.cic.map((r,i)=>{
    const fail=r.ground_truth!=='clean';
    return `<button class="${slice===i?'selected':''}" data-slice="${i}" aria-pressed="${slice===i}">
    <span class="column"><span class="num">${pct(r.ddos_rate)}</span><i style="height:${r.ddos_rate*100}%"></i></span>
    <span class="mono">${id(i)}</span><span>${fail?(i===1?'单位':'标签'):'—'}</span>
    ${cicMark(r.static_flagged,fail)}${cicMark(r.ours_flagged,fail)}</button>`
   }).join('')}</div></div>
   <p class="caption">“—”表示未注入或未判为故障。分片 09 为跨天正常流量对照。</p>
  </div>
  <div class="card datapanel details">
   <div class="between"><h2>分片 ${id(slice)}</h2><div class="row turn">${ico('slprev','left','上一分片')}${ico('slnext','right','下一分片')}</div></div>
   <div><small>DDoS 流量占比</small><div class="hero num">${pct(item.ddos_rate)}</div></div>
   <div>${pp('前向字节守恒比',num(item.conservation_fwd_ratio)+' ×')}${pp('疑似噪声率',pct(item.cl_suspected_noise_rate))}${pp('完整方案判定',bad?(slice===1?'修复单位':'局部去噪'):'保留')}</div>
   <div class="verdict"><div class="row">${I('spark')}${bad?'发现注入故障':slice===2?'攻击占比最高，数据依然有效':'未注入数据故障'}</div><p>${expl}</p></div>
   <button class="textbtn" data-act="slicedata">查看分片统计 ${I('go')}</button>
  </div>
  <div class="card datapanel change resultrow">
   <div><small>固定规则误报</small><div class="num orange">5 / 7</div></div><div><small>完整方案误报</small><div class="num teal">0 / 7</div></div><div><small>两种方案均检出</small><div class="num">2 / 2</div></div>
   <p>这里按无注入分片统计数据故障误报。另一次 UNSW-NB15 对照中，三组完全无故障的场景均误触发了局部去噪。</p>
  </div></div>`
}
const actionNames={rename_columns:'对齐字段名',quarantine_node:'隔离节点',drop_rows:'清除损坏记录',rescale:'修复单位偏差',drop_column:'移除标签泄漏字段',local_cl_clean:'局部去噪',no_op:'保留节点记录'};
const actionValue=s=>s.rows_removed?num(s.rows_removed)+' 条':s.factor?'× '+s.factor:s.col||'—';
function audit(){
 if(record)return liveAudit();
 const rows=auditMode?DATA.calls:DATA.steps;
 const targets=r=>auditMode?(r.tag.startsWith('coord')?4:+r.tag.split('_')[2]-1):r.node?+r.node.slice(-1)-1:4;
 return title('执行审计','UNSW-NB15 <em>/</em> SEED 100',btn('auditexport','download','导出记录'))+
 `<div class="auditstats card">${[['模型调用','10 次'],['协调追问','1 轮'],['归档用量','56,873 tokens'],['模型阶段','139.49 s'],['执行动作','7 项']].map(([k,v])=>`<div><small>${k}</small><div class="num">${v}</div></div>`).join('')}</div>
 <section class="card datapanel">
 <div class="between controlbar">${seg('audit',['执行记录','模型调用'],auditMode)}
 <div class="row"><select id="filter" aria-label="按节点筛选">${['所有节点','节点 01','节点 02','节点 03','节点 04',auditMode?'协调器':'全局操作'].map((t,i)=>`<option value="${i-1}" ${i-1===filter?'selected':''}>${t}</option>`).join('')}</select></div></div>
 <div class="scroll"><div class="auditwhole"><div class="auditrow label"><span>顺序</span><span>对象</span><span>${auditMode?'调用标识':'治理动作'}</span><span>${auditMode?'模型用量':'动作标识'}</span><span>${auditMode?'响应耗时':'移除内容或换算因子'}</span></div>
 ${rows.map((r,i)=>{
   let n=targets(r);if(filter!==-1&&n!==filter)return '';
   return `<button class="auditrow" data-auditrow="${i}"><span class="mono muted">${String(i+1).padStart(2,'0')}</span><span>${n===4?(auditMode?'协调器':'全局操作'):node(n)}</span><strong>${auditMode?r.tag:actionNames[r.action]}</strong>
   <span class="mono muted">${auditMode?num(r.tokens)+' tokens':r.action}</span><span class="mono">${auditMode?f(r.seconds,3)+' s':actionValue(r)}</span>${I('right')}</button>`
 }).join('')}</div></div>
 <div class="caption">${auditMode?'原实验的模型调用按实际顺序排列。每次调用可能发起多个工具请求。':'记录按 Python 实际执行顺序排列。局部保留不影响全局剔除的字段。'} 点击任意行核对详情。</div>
 </section>`
}
function showModal(t,body,kind=''){
 pause();const el=$('#modal');
 el.dataset.kind=kind;
 el.innerHTML=`<div class="between dialogtitle"><h2 id="modal-title">${t}</h2>${ico('close','close','关闭')}</div><div class="dialogbody">${body}</div>`;
 if(!el.open)el.showModal();el.scrollTop=0;
}
function about(){
 showModal('数据来源与指标说明',`<h3>四个模拟节点，按决策阶段回放</h3><p>UNSW-NB15 训练集被切分成四个逻辑节点。模型接收统计摘要，Python 在本地计算并执行清洗。默认演示来自第 100 号实验的本地复现。100 秒为讲解节奏。蓝色表示上报或回传，橙色表示追问，绿色表示下发计划。模型给出计划，Python 执行器复核并执行。</p>
 <h3>十组故障对照</h3><p>第 100–109 号实验分别训练两种分类器。十分类 Macro-F1 对各类别等权平均。稀有类留存率统计训练样本，召回率则看测试集上实际识别出的四类攻击。单位错误精确率衡量被要求换算单位的字段中真正有错的比例。</p>
 <h3>跨数据集验证</h3><p>CICIDS-2017 沿用同一提示词，在分片 02 和 05 分别注入单位错误和标签错误，另外七个分片保留原有差异。数据质量误报和检测攻击的误报需分开解读。</p>
 <h3>来源文件</h3><pre>results/sample_run/
  Ours-Full.jsonl
  plan_Ours-Full.json
  metrics_Ours-Full.json
results/tables/
  main_table.csv
  per_seed_metrics.csv
  control_plane.csv
  cicids_demo.json</pre>`)
}
function evidence(){
 const step=[0,0,1,2,2,3,3][flow.stage];
 const n=N[sel];
 const s=[
  pp('巡检记录数',num(n.rows))+pp('损坏记录',n.bad+' 条')+pp('接收字节守恒比',num(n.unit)+' ×')+pp('正常流量接收字节中位数',num(n.median))+raw({schema:n.schema,...(sel===0?{rare_classes:DATA.rare}:{})}),
  pp('可疑字段','collector_tag_score')+pp('当前节点互信息',f(n.mi))+pp('最高互信息','节点 04　1.0002')+raw(N.map(x=>({node:x.id,mi_norm:x.mi}))),
  pp('工具','confident_learning')+pp('疑似噪声率',pct(n.noise))+'<p>四个节点排除同一采集字段、豁免相同的四类稀有攻击后重新计算。记录中的比例是估计值。</p>'+raw(DATA.query[sel],'核对工具请求'),
  DATA.steps.filter(x=>!x.node||x.node===n.id).map(x=>pp(actionNames[x.action],actionValue(x))+raw(x,'查看该项操作及依据')).join('')
 ][step];
 showModal(node(sel)+' · '+stages[flow.stage],s)
}
function download(name,text,type){
 const url=URL.createObjectURL(new Blob([text],{type})),a=document.createElement('a');
 a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),3000)
}
function pairs(chosen){
 const {base,full,diff,j}=paired();
 showModal(modelName()+' · 逐组得分',`<p>差值按同一组实验的完整方案减去${methods[j]}计算。</p><div class="scroll"><table><thead><tr><th>Seed</th><th>${methods[j]}</th><th>完整方案</th><th>差值</th></tr></thead><tbody>${diff.map((v,i)=>`<tr class="${i===chosen?'picked':''}"><td>${i+100}</td><td>${f(base[i])}</td><td>${f(full[i])}</td><td class="${v>=0?'teal':'orange'}">${signed(v)}</td></tr>`).join('')}</tbody></table></div>`)
}
function exportComparison(){
 const {base,full,diff,j}=paired();
 const csv=['Seed,分类器,'+methods[j]+',完整方案,差值',...diff.map((v,i)=>[i+100,modelName(),f(base[i]),f(full[i]),f(v)].join(','))].join('\r\n');
 download('FlowTrace-'+modelName()+'-'+DATA.main[j].method+'.csv','\ufeff'+csv,'text/csv;charset=utf-8')
}
function toast(s){const e=$('#toast');clearTimeout(notifyTimer);e.textContent=s;e.classList.add('show');notifyTimer=setTimeout(()=>e.classList.remove('show'),3500)}
function render(){
 const from=document.activeElement;
 const key=from&&from.getAttributeNames().find(s=>s.startsWith('data-')&&s!=='data-icon');
 const selector=key?'['+key+'="'+from.getAttribute(key)+'"]':null;
 renderTop();
 $('#content').innerHTML=[workspace,compare,cross,audit][page]();
 if(page===0){drawScene();inspect();showTime()}
 if(selector)$(selector)?.focus({preventScroll:true})
}
function goto(p){
 pause();page=p;
 if(p!==0&&presenter)exitPresent();
 render();window.scrollTo(0,0)
}
function changeStage(n){
 if(!reviewing())return moveSel(sel+(n>step?1:-1));
 pause();mode=pane=0;
 const dir=n>=step?1:-1;
 while(n>=0&&n<7&&durations[n]==null)n+=dir;
 if(n>=0&&n<7)seek(durations[n],true)
}
async function screen(){
 try{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen()}
 catch{toast('浏览器未启用全屏，可按 F11 切换')}
}
function exitPresent(){
 presenter=false;document.body.classList.remove('presenter');pause();
 if(document.fullscreenElement)document.exitFullscreen().catch(()=>{});
}
async function presentation(){
 if(record)return screen();
 if(presenter){exitPresent();render();return}
 if(page!==0)goto(0);
 pause();pane=0;presenter=true;document.body.classList.add('presenter');mode=0;speed=1;render();seek(0,true);
 if(!document.fullscreenElement)await screen();
 window.scrollTo(0,0);toggle()
}
function showAudit(i){
 const r=auditMode?DATA.calls[i]:DATA.steps[i];
 if(auditMode)showModal('模型调用 · '+r.tag,pp('归档耗时',f(r.seconds,3)+' s')+pp('用量',num(r.tokens)+' tokens')+pp('工具请求',r.tools.length)+raw(i===8?DATA.query:r,'查看调用统计'));
 else showModal(actionNames[r.action],pp('对象',r.node||'全部节点')+pp('动作',r.action)+'<p>'+esc(r.evidence)+'</p>'+raw(r,'查看执行记录'))
}
function keys(){
 showModal('快捷键',`<div>${[['播放或暂停','Space'],['前后阶段 / 方法 / 分片','←　→'],['切换节点','↑　↓'],['回放阶段 / 实验节点','1–7 / 1–4'],['演示模式','P'],['切换全屏','F'],['返回全景 / 退出演示','Esc']].map(v=>pp(v[0],v[1])).join('')}</div><p>演示模式按讲稿节奏自动切换阶段和节点。点击节点会暂停，按空格继续。</p><button data-act="about" class="textbtn">数据来源与指标说明 ${I('go')}</button>`)
}
const actions={
 run:runPanel,start:()=>contact('run',{mode:$('#provider').value,seed:+$('#scenario').value}),stop:()=>contact('stop',{id:record.id}),
 archive:()=>setRecord(null),active:()=>setRecord(state.job),history:()=>contact('history'),
 follow:()=>{follow=!follow;refreshRun(record)},
 nodeinfo:nodeInfo,jobinfo:()=>showModal('实验详情',jobReport()+operationList()),
 savejob:()=>download('FlowTrace-'+record.id+'.json',JSON.stringify(record,null,2),'application/json'),
 present:presentation,play:toggle,reset:()=>changeStage(0),next:()=>changeStage(step+1),prev:()=>changeStage(step-1),
 speed:()=>{speed=({1:1.5,1.5:2,2:.5,.5:1})[speed];setPanelMotion('rate');$('[data-act="speed"]').textContent=speed+'×'},
 nextNode:()=>{pause();moveSel(sel+1)},backNode:()=>{pause();moveSel(sel-1)},
 fit:()=>{pause();focusNode=-1;pane=0;inspect();if(busy(record)){follow=false;$('.progress').outerHTML=runStrip()}drawScene()},
 full:screen,keys,about,evidence,pairs:()=>pairs(-1),export:exportComparison,
 auditexport:()=>download('FlowTrace-'+(auditMode?'calls':'actions')+'.json',JSON.stringify((auditMode?DATA.calls:DATA.steps).filter(r=>filter===-1||(auditMode?(r.tag.startsWith('coord')?4:+r.tag.split('_')[2]-1):r.node?+r.node.slice(-1)-1:4)===filter),null,2),'application/json'),
 close:()=>$('#modal').close(),
 hub:()=>focusRole(4),engine:()=>focusRole(5),
 sync:()=>{stopBuffer();liveAt=record.events.length-1;refreshRun(record)},
 review:()=>{pause();stopBuffer();review=true;pane=mode=elapsed=0;chapters();updateFlow(true);render();toggle()},
 returnRun:()=>setRecord(record),
 slprev:()=>{slice=(slice+8)%9;render()},slnext:()=>{slice=(slice+1)%9;render()},
 slicedata:()=>showModal('分片 '+id(slice),'<pre>'+esc(JSON.stringify(DATA.cic[slice],null,2))+'</pre>')
};
document.addEventListener('click',e=>{
 const b=e.target.closest('button,[data-node],[data-act]');
 if(!b)return;
 const d=b.dataset;
 if('event'in d)return eventModal(+d.event);
 if(d.act==='again'){pause();setPanelMotion('restart');return}
 if('operation'in d){
  const c=story.find(x=>x.e.kind==='applied'&&x.e.index===+d.operation+1);
  if(c){pause();seek(c.at,true)}
  return
 }
 if('outcome'in d){
  const x=(record?cache.steps:DATA.steps)[+d.outcome];
  return showModal(actionLabel(x.action),pp('执行对象',targetName(x.node))+'<p>'+esc(x.evidence)+'</p>'+raw(x,'执行结果'))
 }
 if('record'in d)return loadRecord(+d.record);
 if('page'in d)return goto(+d.page);
 if('act'in d)return actions[d.act]?.();
 if('node'in d){if(mode===1)mode=0;pause();moveSel(+d.node);return}
 if('step'in d){pause();mode=pane=0;seek(durations[+d.step],true);return}
 if('pane'in d){pane=+d.pane;inspect();return}
 if('mode'in d){pause();mode=+d.mode;drawScene();return}
 if('pair'in d)return pairs(+d.pair);
 if('auditrow'in d)return showAudit(+d.auditrow);
 if('model'in d)model=+d.model;
 if('method'in d)method=+d.method;
 if('slice'in d)slice=+d.slice;
 if('audit'in d){auditMode=+d.audit;filter=-1}
 render()
});
document.addEventListener('input',e=>{
 if(e.target.matches('.seek input')){const value=+e.target.value;pause();seek(value)}
});
document.addEventListener('change',e=>{if(e.target.id==='filter'){filter=+e.target.value;render()}});
document.addEventListener('keydown',e=>{
 if($('#modal').open||e.ctrlKey||e.altKey||e.metaKey||e.target.matches('select'))return;
 const k=e.key.toLowerCase();
 if(k==='escape'&&focusNode>=0&&page===0)return actions.fit();
 if(k==='escape'&&presenter){exitPresent();render();return}
 if(k==='f')return screen();
 if(k==='p')return presentation();
 if(k==='?')return keys();
 if(k===' '&&page===0&&reviewing()){e.preventDefault();toggle();return}
 if(page===0&&/^[1-7]$/.test(k)){if(reviewing())return changeStage(+k-1);if(+k<=4)return moveSel(+k-1)}
 if(page===0&&(k==='arrowup'||k==='arrowdown')){e.preventDefault();pause();moveSel(sel+(k==='arrowup'?-1:1));return}
 if(k==='arrowleft'||k==='arrowright'){
  if(e.target.matches('input')&&e.target.matches(':focus-visible'))return;
  e.preventDefault();const dir=k==='arrowleft'?-1:1;
  if(page===0)return changeStage(step+dir);
  if(page===1)method=(method+dir+9)%9;
  if(page===2)slice=(slice+dir+9)%9;
  render()
 }
});
document.addEventListener('fullscreenchange',()=>{
 if(!document.fullscreenElement&&presenter){exitPresent();render()}else renderTop()
});
document.addEventListener('visibilitychange',()=>{if(document.hidden)pause()});
$('#modal').addEventListener('click',e=>{
 if(e.target!==$('#modal'))return;
 const r=e.target.getBoundingClientRect();
 if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)e.target.close()
});
chapters();updateFlow();render();
function previewExecution(){
 if(location.hash!=='#execution'||busy(record))return;
 if(page||record||presenter)setRecord(null);
 changeStage(5);toggle()
}
window.addEventListener('hashchange',previewExecution);
previewExecution();
if(local)contact();
