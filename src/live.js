'use strict';
let initialView=location.hash.slice(1),record=null, state={history:[],providers:{},seeds:[]}, cache={}, follow=true, connected=false, pending=false, focusNode=-1;
const modeLabel={rules:'固定规则',replay:'归档复现',nvidia:'NVIDIA',deepseek:'DeepSeek'};
const statusLabel={running:'运行中',stopping:'正在停止',stopped:'已停止',done:'已完成',error:'未完成'};
const busy=r=>['running','stopping'].includes(r?.status);
const showVal=(v,format=num)=>v==null?'—':format(v);
const actualNodes=()=>record?cache.nodes:N;
const viewMetric=(i,j)=>{
 const n=actualNodes()[i];return showVal(n[['rows','mi','noise','final'][j]],[num,x=>f(x),pct,num][j])
};
const modeText=r=>modeLabel[r.mode]+' · '+r.seed;
const targetName=n=>n?node(+n.slice(-1)-1):'全局';
const topMeta=()=>review?'实验回看 · '+modeText(record):record?`UNSW-NB15 <em>/</em> ${modeText(record)}`:'UNSW-NB15 <em>/</em> 归档回放 · 100';
function toolbar(){
 if(review)return btn('returnRun','reset','返回本次结果','primary');
 if(presenter)return btn('present','screen','退出演示','primary');
 if(!local&&location.protocol==='https:')return btn('about','info','实验说明')+btn('present','screen','演示模式','primary');
 return (record?btn('archive','reset','归档回放'):btn('present','screen','演示模式'))+
 (local?btn('history','clock','实验记录'):'')+
 btn('run','terminal',busy(state.job)?'运行详情':'运行实验','primary')
}
function summarize(r){
 const nodes=[1,2,3,4].map(i=>({id:'node_'+i})), calls=[], scores={};
 let steps=[],last=r.events.at(-1)||{},feature,control,rows,rare,rounds;
 for(const e of r.events){
  if(e.summary)Object.assign(nodes.find(n=>n.id===e.node),e.summary);
  if(e.values){feature=e.feature;nodes.forEach(n=>n.mi=e.values[n.id])}
  if(e.noise!=null)Object.assign(nodes.find(n=>n.id===e.node),{noise:e.noise,confidence:e.confidence});
  if(e.call)calls.push(e.call);
  if(e.rounds!=null)rounds=e.rounds;
  if(e.counts){nodes.forEach(n=>n.final=e.counts[n.id]);({steps,control,rows,rare}=e)}
  if(e.score)scores[e.score]=e.metrics.macro_f1;
 }
 const total=k=>nodes.every(n=>n[k]!=null)?nodes.reduce((a,b)=>a+b[k],0):null;
 const input=total('rows'),original=total('rare');
 return {nodes,calls,scores,steps,last,feature,control,rows,rare,rounds,input,original}
}
function liveStats(){
 const {input,rows,rare,original,scores}=cache;
 return '<div class="stats">'+[['db','输入记录',showVal(input)],['clean','治理后记录',showVal(rows)],['shield','稀有类留存率',original&&rare!=null?pct(rare/original,1):'—'],['pulse','RF / HistGB',[showVal(scores.RF,f),showVal(scores.HistGB,f)].join(' / ')]].map(([i,k,v],j)=>`<div class="stat"><div class="row">${I(i)}${k}</div><span class="num ${j===3?'both':''}">${v}</span></div>`).join('')+'</div>';
}
function eventLine(e,i){
 return `<div class="entry"><div class="between"><b>${e.node?targetName(e.node)+' · ':''}${esc(e.message)}</b><time>${showVal(e.elapsed,x=>f(x,1))} s</time></div>${e.call?'<small>'+esc(e.call.tools.join(' · ')||e.call.tag)+' · '+num(e.call.tokens)+' tokens</small>':''}${e.score?'<small>Macro-F1　'+f(e.metrics.macro_f1)+'</small>':''}</div>`
}
function eventList(){return record.events.slice().reverse().map(eventLine).join('')||'<p>正在启动 Python 进程…</p>'}
function nodeDetail(){
 const n=cache.nodes[sel];
 const acts=cache.steps.filter(e=>!e.node||e.node===n.id);
 const caption=n.final!=null?'执行完成':n.noise!=null?'已复查':n.rows!=null?'已采集':'等待统计';
 const items=Object.entries(n.labels||{}).sort((a,b)=>b[1]-a[1]);
 const byAction=acts.map(e=>e.action);
 const note=acts.length?[...new Set(byAction)].map(k=>{
  const count=byAction.filter(v=>v===k).length;
  return (actionNames[k]||esc(k))+(count>1?' × '+count:'')
 }).join(' · '):n.noise!=null?'疑似噪声率 '+pct(n.noise)+'，平均自置信度 '+showVal(n.confidence,f)+'。':n.mi!=null?'差异最大的字段为 '+esc(cache.feature)+'，本节点归一化互信息为 '+f(n.mi)+'。':n.rows!=null?'已完成字段和记录检查，等待跨节点比较。':'本轮还没有该节点的统计数据。';
 return `<div class="inspectbody"><div class="block"><div class="between"><div class="row"><h2>${node(sel)}</h2><span class="pill orange">${caption}</span></div><div class="row turn">${ico('backNode','left','上一节点')}${ico('nextNode','right','下一节点')}</div></div>
 <div class="factsgrid">${[['攻击占比',showVal(n.attacks,pct)],['稀有样本',showVal(n.rare)],['损坏行',showVal(n.bad)],['字节守恒比',showVal(n.unit,x=>num(x)+' ×')]].map(([k,v])=>pp(k,v)).join('')}</div></div>
 <div class="block figure"><div class="chart-title">流量类别 · ${items.length?'前 '+Math.min(items.length,4)+' 类':'等待统计'}</div>
 ${items.slice(0,4).map(([label,v])=>`<div class="classbar"><span>${esc(label)}</span><span class="track"><b style="width:${100*v/items[0][1]}%"></b></span><b>${num(v)}</b></div>`).join('')}</div>
 <div class="verdict"><div class="row">${I('pulse')}${acts.length?'治理动作':'诊断进度'}</div><p>${note}</p></div>
 <button class="textbtn" data-act="nodeinfo">查看全部节点指标与证据 ${I('go')}</button></div>`
}
function liveInspect(){
 const scroll=$('.streamin')?.scrollTop;
 $('.inspector').innerHTML=`<div class="row panes"><button data-pane="0" class="${pane?'':'active'}">节点状态</button><button data-pane="1" class="${pane?'active':''}">运行日志<span>${record.events.length}</span></button>${ico('jobinfo','info','本次实验信息')}</div>`+(pane?'<div class="stream"><div class="streamin">'+eventList()+'</div></div>':nodeDetail());
 if(scroll&&pane)$('.streamin').scrollTop=scroll
}
function nodeInfo(){
 const n=cache.nodes[sel];
 showModal(node(sel)+' · 本次统计',pp('采集记录',showVal(n.rows))+pp('字段数',showVal(n.fields))+pp('缺少标准字段',esc(n.missing?.join('、')||(n.rows?'无':'—')))+pp('正常流量接收字节中位数',showVal(n.median))+pp('归一化互信息 · '+esc(cache.feature||'—'),showVal(n.mi,f))+pp('疑似噪声率',showVal(n.noise,pct))+pp('平均自置信度',showVal(n.confidence,f))+pp('保留记录',showVal(n.final))+raw(n.labels||{},'各类样本数')+operationList(n.id))
}
function operationList(id){
 return cache.steps.filter(e=>!id||!e.node||e.node===id).map(e=>raw(e,targetName(e.node)+' · '+(actionNames[e.action]||esc(e.action)))).join('')
}
function stagesLive(){
 const phase=cache.last.phase||0;
 const labels=['载入','巡检',record.mode==='rules'?'规则':'协调','执行','RF','HistGB'];
 return `<div class="milestones">${labels.map((x,i)=>`<span class="${i===phase?'now':i<phase?'complete':''}">${x}</span>`).join('')}</div>`
}
function runStrip(){
 const {last,calls}=cache;
 const info=record.status==='stopped'?'任务已中止':last.message||'等待工作进程';
 return `<div class="card player progress"><div class="runtext"><div class="row"><b class="${record.status==='error'?'red':'orange'}">${statusLabel[record.status]}</b><strong>${last.node?targetName(last.node)+' · ':''}${esc(info)}</strong></div>
 <small>${esc(record.model||modeLabel[record.mode])}　·　${calls.length} 次模型调用　·　<span class="runtime">${showVal(last.elapsed,x=>f(x,1))}</span> s ${record.unsaved?'　保存失败，请导出':''}</small></div>
 ${busy(record)?stagesLive():''}<div class="row">${busy(record)?btn('follow','cross',follow?'镜头跟随中':'跟随运行',follow?'primary':'')+btn('stop','close','停止实验'):(record.status==='done'&&hasTrace()?btn('review','play','回看过程','primary'):'')+btn('jobinfo','audit','查看结果')+btn('savejob','download','导出')}</div></div>`
}
function comparison(){
 const {input,rows,original,rare,scores}=cache;
 if(rows==null)return '';
 if(record.seed>=200){
  const count=cache.steps.filter(s=>s.action!=='no_op').length;
  return `<div class="verdict"><div class="row">无故障对照 · ${count?'发生干预':'未发生干预'}</div><p>未注入采集故障。执行了 ${count} 项干预，移除 ${num(input-rows)} 条记录，其中稀有类 ${num(original-rare)} 条。</p></div>`
 }
 const baseline=DATA.metrics.find(r=>+r.seed===record.seed&&r.method==='Raw-Merge');
 if(!baseline||scores.HistGB==null)return '';
 return `<div class="verdict"><div class="row">同场景对照 · Macro-F1</div>${['RF','HistGB'].map(name=>{
  const value=+baseline[name+'_macro_f1'];
  return pp(name+' 直接合并 → 本次',f(value)+' → '+f(scores[name])+'　'+signed(scores[name]-value))
 }).join('')}<small>直接合并取自第 ${record.seed} 号归档。</small></div>`
}
function jobReport(){
 return comparison()+pp('实验',modeText(record)+' · '+statusLabel[record.status])+pp('开始时间',esc(record.started.replace('T',' ')))+
 pp('决策来源',esc(record.model||modeLabel[record.mode]))+pp('模型调用 / 协调追问',cache.calls.length+' 次 / '+showVal(cache.rounds)+' 轮')+
 pp('输入 / 治理后',showVal(cache.input)+' / '+showVal(cache.rows))+
 pp('稀有类样本 · 治理前 / 后',showVal(cache.original)+' / '+showVal(cache.rare))+
 pp('RF Macro-F1',showVal(cache.scores.RF,f))+pp('HistGB Macro-F1',showVal(cache.scores.HistGB,f))+
 (cache.last.checks?pp('归档核对',cache.last.equal?'一致':'存在差异')+raw(cache.last,'核对详情'):'')+
 (cache.control?raw(cache.control,'治理评估'):'')+record.events.filter(e=>e.score).map(e=>raw(e.metrics,e.score+' 评估详情')).join('')
}
function liveAudit(){
 return title('本次执行审计',topMeta(),btn('savejob','download','导出实验'))+`<div class="analysisgrid liveaudit"><section class="card datapanel"><h2>实验指标</h2>${jobReport()}<h2>执行记录 · ${cache.steps.length} 项</h2>${operationList()}</section><section class="card datapanel"><h2>运行日志</h2>${eventList()}</section></div>`
}
function historyPanel(){
 const rows=state.history.map((r,i)=>`<button class="saved between" data-record="${i}"><b>${modeText(r)}</b><small>${esc(r.started.replace('T',' '))}</small><span>${statusLabel[r.status]} ${I('go')}</span></button>`).join('');
 showModal('本地实验记录',(busy(state.job)?btn('active','pulse','查看当前实验','primary'):'')+(rows||'<p>运行实验后，这里会保留本机的结果。</p>')+btn('archive','reset','打开第 100 号归档回放'));
}
function runPanel(){
 if(!local)return showModal('启动实验服务','<p>这是投影备用网页。双击「期末汇报」中的「启动 FlowTrace.cmd」，在自动打开的本地服务中选择实验模式和场景。</p>');
 if(!connected)return showModal('未连接到本地服务','<p>请检查启动窗口是否仍在运行，重新加载本页。</p>');
 if(busy(state.job)){setRecord(state.job);return}
 const opt=(id,name)=>`<option value="${id}" ${state.providers[id].ready?'':'disabled'}>${name} · ${esc(state.providers[id].model)}${state.providers[id].ready?'':'（未配置）'}</option>`;
 showModal('运行项目实验',`<div class="setup"><label>决策方式<select id="provider"><option value="replay">归档复现 · 本地重新计算</option>${opt('nvidia','NVIDIA')}${opt('deepseek','DeepSeek')}<option value="rules">固定规则 · 不调用模型</option></select></label>
 <label>UNSW-NB15 场景<select id="scenario">${state.seeds.map(s=>`<option value="${s}">${s} · ${s>=200?'无故障对照':'注入故障'}</option>`).join('')}</select></label>
 <div class="verdict"><p id="hint"></p></div><p>在本机生成四个逻辑节点，执行治理，分别训练随机森林与 HistGB，在测试集上计算指标。结果单独保存。</p>
 <div class="between">${btn('history','clock','实验记录')}${btn('start','play','开始运行','primary')}</div></div>`);
 const update=()=>{
  const m=$('#provider').value,seed=$('#scenario');
  seed.disabled=m==='replay';if(seed.disabled)seed.value=100;
  $('#hint').textContent=m==='replay'?'使用第 100 号实验的模型回复。重新执行工具、清洗和模型训练，并与归档核对，无需联网。':m==='rules'?'运行项目固定规则基线和本地置信学习，全程无需联网。':'在线调用 '+modeLabel[m]+'，会消耗 API 额度。模型接收提示词、字段与统计摘要，原始流量行保留在本机。每轮的决策和耗时可能不同。'
 };
 $('#provider').onchange=update;update()
}
function setRecord(r){
 $('#modal').close();pause();if(presenter)exitPresent();
 stopBuffer();review=false;record=r;liveAt=r?r.events.length-1:-1;cache=r?summarize(r):{};page=mode=step=sel=pane=elapsed=0;
 focusNode=-1;follow=true;
 if(reviewing())chapters();updateFlow(busy(r));
 render();window.scrollTo(0,0)
}
function refreshRun(r){
 record=r;cache=summarize(r);
 advanceLive();
 if(page===0){
  drawScene();inspect();
  $('.stats').outerHTML=hasTrace()||busy(record)?processBanner():liveStats();$('.player').outerHTML=runStrip();
  $('.topactions').innerHTML=toolbar();
 }else if(page===3)$('#content').innerHTML=liveAudit();
 renderTop();
}
async function request(op,data={}){
 const res=await fetch('/'+op,{method:'POST',headers:{'X-Replay-Session':session,'Content-Type':'application/json'},body:JSON.stringify(data)});
 if(!res.ok)throw new Error('本地服务请求失败，请刷新页面');
 return res.json()
}
async function contact(op='status',data={}){
 if(pending){if(op!=='status')setTimeout(()=>contact(op,data),180);return}
 pending=true;clearTimeout(pollTimer);
 const first=!connected;
 try{
  const res=await request(op==='history'?'status':op,data);
  connected=true;
  const changed=state.job?.status!==res.job?.status||state.job?.events.length!==res.job?.events.length;
  state=res;
  if(op==='run'||(first&&busy(res.job)&&!record))setRecord(res.job);
  else if(res.job&&record?.id===res.job.id&&changed)refreshRun(res.job);
  else if(first||changed){renderTop();if(!page)$('.topactions').innerHTML=toolbar()}
  if(first&&initialView&&!busy(res.job)){
   const i=res.history.findIndex(r=>r.mode===initialView&&r.status==='done');
   initialView='';
   if(i>=0)await loadRecord(i)
  }
  if(op==='history')historyPanel();
 }catch(e){
  if(connected||op!=='status')toast('本地请求失败，请检查服务并刷新');
  connected=false;renderTop();
 }finally{pending=false;pollTimer=setTimeout(()=>contact(),busy(state.job)?550:4000)}
}
async function loadRecord(i){
 try{const r=await request('record',{id:state.history[i].id});if(r)setRecord(r);else toast('记录不存在')}
 catch{toast('读取本地记录失败')}
}
setInterval(()=>{
 if(connected&&busy(record)&&$('.runtime'))$('.runtime').textContent=Math.max(0,Math.floor((Date.now()-Date.parse(record.started))/1000))
},1000);
