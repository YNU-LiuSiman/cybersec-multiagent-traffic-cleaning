'use strict';
// Project the recorded sequence onto a 100 s teaching clock. Original event order is retained.
const stages=['本地诊断','汇总上报','协调研判','追问复查','下发计划','执行治理','训练评估'];
const toolLabel={schema_profile:'字段结构',row_health:'损坏记录',conservation_check:'字节守恒',label_histogram:'类别分布',quantile_profile:'流量分位数',feature_label_mi:'特征互信息',confident_learning:'标签置信度'};
const panelTitles=['节点在本地检查什么？','哪些信息可以离开节点？','同一字段在四个节点上表现如何？','排除可疑字段后，哪些标签仍然可疑？','协调器如何把判断交给执行器？','执行器如何修复数据？','治理后，模型识别效果如何？'];
let liveAt=-1, releaseAt=0, revealTimer;
let review=false,story=[],cursor=0,durations=[],flow;
const sourceEvents=()=>record?record.events:DATA.trace;
const reviewing=()=>!record||review;
const hasTrace=()=>sourceEvents().some(e=>e.kind);
const idxOf=n=>/^node_[1-4]$/.test(n)?+n.at(-1)-1:-1;
const actionLabel=k=>actionNames[k]||'治理动作';
function stageOf(e){
 if(e.phase>=4)return 6;
 if(['validate','plan'].includes(e.kind))return 4;
 if(e.phase===3)return 5;
 if(e.kind==='upload')return 1;
 if(['query','reply'].includes(e.kind)||e.phase===2&&e.kind==='tool')return 3;
 if(e.phase===2)return 2;
 return 0
}
function chapters(){
 const events=sourceEvents();
 let prev=0;
 story=events.map((e,index)=>{
  const stage=e.phase===-1?prev:Math.max(prev,stageOf(e));prev=stage;
  let weight=({infra:.46,diagnose:.8,tool:.55,report:2,upload:5,compare:5,decide:4,query:1.5,reply:2.5,validate:3,plan:5,accepted:2,applied:2,merge:1.5,merged:2,agent:0,response:0,apply:0})[e.kind]??1;
  if(e.phase===0)weight=0;
  if(e.phase===6)weight=3;
  if(e.phase===2&&e.kind==='tool')weight=1;
  if(e.kind==='decide'&&stage===3)weight=2;
  return {e,index,stage,weight}
 }).filter(c=>c.weight>0);
 const sums=stages.map((_,i)=>story.filter(c=>c.stage===i).reduce((a,c)=>a+c.weight,0));
 const weights=[27,7,11,19,7,19,10].map((w,i)=>sums[i]?w:0);
 let time=0;durations=stages.map(()=>null);
 for(const c of story){
  c.at=Math.round(time*1e6)/1e6;
  durations[c.stage]??=c.at;
  time+=100*weights[c.stage]*c.weight/(sums[c.stage]*weights.reduce((a,b)=>a+b,0))
 }
 cursor=0
}
function updateFlow(autocam=false){
 const events=sourceEvents(),cue=reviewing()?story[cursor]:null;
 const last=cue?.index??(liveAt>=0?liveAt:events.length-1),seen=events.slice(0,last+1);
 const e=seen.at(-1)||{message:'启动实验',phase:0};
 const stage=cue?.stage??seen.reduce((v,item)=>Math.max(v,stageOf(item)),0);
 const target=idxOf(e.node),kind=e.kind||'';
 const reports=seen.filter(x=>x.summary),queries=seen.filter(x=>x.kind==='query'),answers=seen.filter(x=>x.kind==='reply');
 const applied=seen.filter(x=>x.kind==='applied');
 const count=seen.find(x=>x.kind==='accepted')?.count??seen.find(x=>x.kind==='plan')?.actions?.length;
 const nodeStep=target>=0&&stage===0,ask=['query','reply'].includes(kind)||kind==='tool'&&stage===3;
 const rules=record?.mode==='rules';
 const active=e.phase<0||e.phase>=4?[]:nodeStep?[target]:stage===1?[0,1,2,3,4]:ask?[4,target]:stage===5||rules?[5]:stage>=2?[4]:[];
 let route=kind==='plan'?'plan':kind==='upload'?'upload':kind==='reply'?'reply':kind==='query'?'query':'';
 if(!reviewing()&&!busy(record)&&!buffering())route='';
 const feature=seen.find(x=>x.feature)?.feature;
 const desc={upload:'四份报告与统计摘要一起送往协调器，原始样本留在本地。',compare:'对照相同类别的正常流量，比较各节点字段与标签的关联。',decide:'协调器根据现有证据决定是否还需复查。',validate:'检查操作类型、目标、参数和证据。未通过校验的计划不会下发。',plan:'协调智能体 → Python 执行器',accepted:'执行器再次校验计划，将动作排成固定顺序。',merge:'排除隔离节点，将其余分区合并为训练集。',merged:'治理已结束，接下来用相同测试集评估两种分类器。'};
 const unit=target<0?'':node(target);
 const headline=kind==='query'?'协调器 → '+unit+' · '+(toolLabel[e.tool]||'请求补充证据'):
 kind==='reply'?unit+' → 协调器 · '+(e.noise==null?'复查摘要':('疑似噪声 '+pct(e.noise))):
 kind==='applied'||kind==='apply'?'执行器 · '+(unit||'全部节点')+' · '+actionLabel(e.action):
 kind==='plan'?'协调器 → 执行器 · '+e.actions.length+' 项动作':
 kind==='upload'?'四个节点 → 协调智能体':
 (unit?unit+' · ':'')+e.message;
 const detail=kind==='infra'?'输入 '+num(e.rows_in)+' 条，去除 '+e.headers+' 行重复表头，保留 '+num(e.rows_out)+' 条。':
 kind==='report'?reportLine(e.summary):kind==='query'?'第 '+e.round+' 轮追问，工具在目标节点的隔离沙箱中运行。':
 kind==='reply'?'仅返回工具摘要，协调器据此重新判断。':
 kind==='applied'?outcome(e):desc[kind]||[
 '四个节点依次调用本地工具，完成各自的诊断报告。','仅共享摘要和诊断报告。','跨节点比较统计差异。','复查结果返回协调器，供下一次决策使用。','通过校验后提交执行器。','Python 按白名单及固定顺序执行动作。','评估治理后的训练集，记录十分类 Macro-F1。'][stage];
 flow={e,last,seen,stage,target,kind,active,route,headline,detail,reports,queries,answers,applied,count,feature,rules,scanning:nodeStep||kind==='tool'};
 step=stage;
 if(autocam){
  if(target>=0)sel=target;
  focusNode=-1;
  if(nodeStep&&!['infra','profile'].includes(kind))focusNode=target;
  if(stage===2&&!rules&&kind==='decide')focusNode=4;
  if(stage===5&&!['merge','merged'].includes(kind))focusNode=5;
  if(!record&&stage===2)sel=3
 }
}
function reportLine(n){
 const issues=[];
 if(n.missing?.length)issues.push('缺少 '+n.missing.length+' 个标准字段');
 if(n.bad)issues.push(num(n.bad)+' 条损坏记录');
 if(n.unit>10)issues.push('字节守恒比 '+num(n.unit)+' ×');
 if(n.rare)issues.push('含 '+num(n.rare)+' 条稀有样本');
 return num(n.rows)+' 条记录，'+(issues.join('，')||n.classes+' 类流量，未发现损坏行')+'。'
}
function outcome(e){
 if(e.rows_removed!=null)return '移除 '+num(e.rows_removed)+' 条记录';
 if(e.rows_excluded!=null)return '隔离 '+num(e.rows_excluded)+' 条记录';
 if(e.factor!=null)return '换算倍率 × '+e.factor;
 return ({no_op:'保留节点数据',rename_columns:'按映射表统一字段名',drop_column:'从各分区移除指定字段'})[e.action]||'执行完成'
}
function processBanner(){
 const {stage,headline,detail,rules}=flow;
 return `<div class="stats processline"><div class="stageflag">${I(['db','net','compare','pulse','audit','clean','shield'][stage])}${rules&&stage===2?'固定规则':stages[stage]}</div><div><strong>${esc(headline)}</strong><p>${esc(detail)}</p></div>${buffering()?`<button class="catchup" data-act="sync">逐步展示 · 余 ${record.events.length-1-liveAt} 步<br><b>同步最新 →</b></button>`:''}</div>`
}
// Show brief handoffs even if a polling response contains a whole series of tool calls.
function buffering(){return !reviewing()&&liveAt>=0&&liveAt<record.events.length-1}
function stopBuffer(){
 clearTimeout(revealTimer);liveAt=-1;releaseAt=0
}
function advanceLive(){
 clearTimeout(revealTimer);
 if(reviewing())return;
 if(!hasTrace()||['error','stopped','stopping'].includes(record.status)){
  liveAt=record.events.length-1;releaseAt=0
 }
 const waits={diagnose:480,report:720,upload:1800,compare:1500,decide:850,query:890,reply:930,validate:850,plan:1800,accepted:850,applied:730,merge:750,merged:850};
 const now=performance.now();
 while(liveAt<record.events.length-1&&now>=releaseAt){
  const e=record.events[++liveAt];
  const ms=waits[e.kind]??(e.kind==='tool'&&e.phase===1?130:0);
  releaseAt=now+ms
 }
 updateFlow(follow&&(busy(record)||buffering()));
 if(!busy(record)&&follow&&!buffering())focusNode=-1;
 if(buffering())revealTimer=setTimeout(()=>{
  advanceLive();
  if(page===0){drawScene();inspect();$('.stats').outerHTML=processBanner()}
 },Math.max(16,releaseAt-now+5))
}
function nodeTelemetry(i){
 const n=actualNodes()[i],id=n.id;
 if(!hasTrace())return [['输入记录',showVal(n.rows)],['损坏记录',showVal(n.bad)],['字节守恒比',showVal(n.unit,x=>num(x)+' ×')],['疑似噪声',showVal(n.noise,pct)],['治理后记录',showVal(n.final)]];
 const localEvents=flow.seen.filter(x=>x.node===id);
 const infra=localEvents.find(x=>x.kind==='infra');
 const report=localEvents.find(x=>x.summary)?.summary;
 const checked=key=>report||localEvents.some(x=>x.tool===key);
 const answers=flow.answers.findLast(x=>x.node===id);
 const facts=[['输入记录',showVal(report?.rows??infra?.rows_out)],['损坏记录',showVal(checked('row_health')?n.bad:null)],['字节守恒比',showVal(checked('conservation_check')?n.unit:null,x=>num(x)+' ×')]];
 if(flow.stage<3){
  const labels=checked('label_histogram')&&(report||sourceEvents().find(x=>x.summary?.id===id)?.summary);
  facts.push(['稀有样本',showVal(labels?.rare)],['调用工具',localEvents.filter(x=>x.kind==='tool').length+' 次'])
 }else facts.push(['疑似噪声',showVal(answers?.noise,pct)],['治理后记录',showVal(flow.seen.some(x=>x.kind==='merged')?n.final:null)]);
 return facts
}
function focusRole(i){
 pause();mode=0;focusNode=i;pane=0;
 if(busy(record)){follow=false;$('.progress').outerHTML=runStrip()}
 drawScene();inspect()
}
function roleInfo(i){
 const {reports,answers,queries,applied,count,rules,stage}=flow;
 return i===4?[[rules?'决策方式':'节点报告',rules?'固定规则':reports.length+' / 4'],['已发出追问',queries.length+' 次'],['已返回摘要',answers.length+' 份'],['通过校验',count==null?'—':count+' 项']]:
 [['执行方式','Python'],['已接收动作',stage>=5?showVal(count):'—'],['已执行',applied.length+' 项'],['合并记录',showVal(flow.seen.find(x=>x.rows!=null)?.rows)]]
}
function statusText(i){
 const {e,seen,target,stage,kind,reports,active,applied,count,rules}=flow;
 if(i===4)return rules?'未启用':stage<1?'等待报告':stage===1?'接收摘要':stage===2?'比较证据':stage===3?'追问与复核':stage===4?'校验计划':'已提交';
 if(i===5)return rules&&stage<5?'固定规则':stage<4?'等待计划':stage===4?'待接收':stage===5&&kind!=='merged'?applied.length+' / '+(count??'—')+' 项':'已完成';
 if(i===target&&stage===0&&kind!=='report')return kind==='tool'?(toolLabel[e.tool]||'工具运行'):kind==='infra'?'基础清理':'本地诊断';
 if(i===target&&stage===3&&active.includes(i)&&kind!=='reply')return '复查中';
 const answer=flow.answers.findLast(x=>idxOf(x.node)===i);
 if(stage>=5&&seen.some(x=>x.kind==='merged'))return showVal(actualNodes()[i].final)+' 条';
 if(answer?.noise!=null)return pct(answer.noise);
 if(reports.some(x=>idxOf(x.node)===i))return stage===0?'报告就绪':stage===1?'上报摘要':showVal(actualNodes()[i].rows)+' 条';
 const x=seen.find(x=>x.kind==='infra'&&idxOf(x.node)===i);
 return x?num(x.rows_out)+' 条':'等待处理'
}
function flowLog(){
 const events=sourceEvents();
 return `<div class="stream"><div class="streamin">${events.map((e,i)=>{
 const name=(e.node?targetName(e.node)+' · ':'')+(e.action?actionLabel(e.action)+' · ':'')+e.message;
 return `<button class="eventrow ${i===flow.last?'here':''}" data-event="${i}"><small>${String(i+1).padStart(2,'0')}</small><span>${esc(name)}</span>${I('right')}</button>`
 }).join('')}</div></div>`
}
function eventModal(i){
 const e=sourceEvents()[i];
 showModal('步骤 '+(i+1)+' · '+esc(e.message),raw(e,'查看事件字段')+(reviewing()?btn('jump','play','定位至相关步骤','primary'):''));
 if(reviewing())$('#modal [data-act=jump]').onclick=()=>{
  $('#modal').close();const c=story.find(c=>c.index>=i)||story.at(-1);pane=0;seek(c.at,true)
 };
 $('#modal details').open=true
}
function processPanel(){
 const {stage,e,kind,target,reports,seen,last,queries,answers,applied,count,feature,rules}=flow;
 const n=actualNodes();
 const targetId=target>=0?target:sel;
 const tag=(t)=>`<span class="pill orange">${t}</span>`;
 const list=rows=>`<div class="flowrows">${rows.join('')}</div>`;
 const row=(a,b,on=false,key='')=>`<${key?'button':'div'} ${key} class="procrow ${on?'current':''}"><span>${a}</span><b>${b}</b></${key?'button':'div'}>`;
 const byNode=f=>list(n.map((v,i)=>row(node(i),f(v,i),target===i,'data-node="'+i+'"')));
 let title='',note='',result='',body='',badge='';
 if(!reviewing()&&['error','stopped'].includes(record.status)){
  title=record.status==='error'?'实验未完成':'实验已停止';
  note=record.status==='error'?esc(e.message):'保留已完成的步骤，可在事件记录中核对。';
  body=list([row('已生成报告',reports.length),row('已返回摘要',answers.length),row('已完成动作',applied.length)]);
  result='本次未生成完整评估结果。'
 }else if(focusNode>=4&&(!flow.active.includes(focusNode)||!reviewing()&&!follow)){
  title=focusNode===4?'协调智能体':'确定性执行器';
  note=focusNode===4?'读取四份节点报告和统计摘要，可请求补充检查，最后给出治理计划。':'在本地校验计划、按固定顺序执行动作，记录每项操作并合并数据。';
  body=list(roleInfo(focusNode).map(([k,v])=>row(k,v)));
  result=focusNode===4?'模型负责判断。原始记录只由本地工具访问。':'执行器运行 Python 白名单动作，不需要调用模型。'
 }else if(stage===0){
  const infra=seen.filter(x=>x.kind==='infra');
  if(kind==='infra'||!e.kind){
   title='先清理四个数据分区';badge=infra.length+' / 4';
   note='各节点先清除重复表头、规范字段名和数值格式，再进入独立沙箱。';
   body=byNode((v,i)=>{const x=infra.find(t=>idxOf(t.node)===i);return x?num(x.rows_in)+' → '+num(x.rows_out):'待处理'});
   const headers=infra.reduce((a,b)=>a+b.headers,0);
   result=infra.length?'已去除 '+headers+' 行重复表头。字段异常和损坏记录将在后续诊断中核对。':'正在加载训练数据并生成场景。'
  }else{
   const done=seen.filter(x=>x.node===e.node&&x.kind==='tool'),summary=e.summary;
   title=node(targetId)+' · '+(rules?'本地统计':'沙箱诊断');badge=reports.length+' / 4 份';
   note=rules?'固定规则模式采集节点统计，不调用节点智能体。':'节点智能体调用本地工具。程序会补齐未采集的必需统计项。';
   body=`<div class="toolgrid">${Object.entries(toolLabel).filter(([k])=>!['confident_learning'].includes(k)||done.some(x=>x.tool===k)).map(([k,v])=>{
    const checked=done.some(x=>x.tool===k),current=e.tool===k;
    return `<div class="${current?'doing':checked?'checked':''}">${I(current?'pulse':checked?'check':'clock')}${v}</div>`
   }).join('')}</div>`;
   result=summary?reportLine(summary):'本节点已调用 '+done.length+' 次工具。报告生成后先暂存，等其他节点完成。';
   if(e.parsed===false)result='节点报告解析失败。使用已采集的工具摘要。'
  }
 }else if(stage===1){
  title='统一上报诊断摘要';badge=reports.length+' 份';
  note='节点智能体依次完成诊断。程序将四份报告与本地工具统计一起交给协调端。';
  body=byNode((v,i)=>reports.some(x=>idxOf(x.node)===i)?'诊断报告 + 统计摘要':'未收到');
  result='跨节点比较只使用汇总数据。原始流量记录不会进入模型请求。'
 }else if(stage===2){
  title=rules?'固定阈值比较':'协调器比较证据';
  note=rules?'固定规则使用整表分位数和预设阈值。':'先比较正常流量的分位数，再对照字段与标签的关联和稀有类别分布。';
  const med=kind==='compare'&&n.every(v=>v.median!=null);
  body='<b>'+(med?'正常流量接收字节中位数':'归一化互信息')+'</b>'+byNode(v=>med?num(v.median):showVal(v.mi,f));
  result=med?'最大中位数 '+num(Math.max(...n.map(v=>v.median)))+'。结合字节守恒关系，核对是否存在单位偏差。':feature?'对比字段 '+esc(feature)+'。单个节点上的高关联需要进一步核查。':'按本地工具返回值核对异常。'
 }else if(stage===3){
  const q=queries.at(-1);badge=queries.length+' 次请求';
  title=kind==='reply'?'复查摘要返回':kind==='decide'?'综合复查证据':'协调器追问';
  note=q?('第 '+q.round+' 轮 · '+targetName(q.node)+' · '+esc(toolLabel[q.tool]||q.tool)):'检查返回的证据。';
  body=byNode((v,i)=>{
   const a=answers.findLast(x=>idxOf(x.node)===i);
   return a?(a.noise==null?'已回复':'疑似噪声 '+pct(a.noise)):target===i?'本地复查中':'等待复查'
  });
  const opts=q?.options;
  const excluded=Array.isArray(opts?.exclude_cols)?opts.exclude_cols:[];
  const exempt=Array.isArray(opts?.exempt_classes)?opts.exempt_classes:[];
  result=excluded.length?'排除 '+esc(excluded.join('、'))+'，豁免 '+exempt.length+' 个类别后重新检查标签。':'协调器通过 query_node 请求本地工具，只接收统计结果。';
  if(!record&&answers.length===4)result='节点 04 疑似噪声率达 21.11%。节点 01 集中了稀有样本，不能仅凭 10.86% 判定错标。'
 }else if(stage===4){
  title=kind==='plan'?'签发治理计划':'校验治理计划';
  note='协调器生成 JSON 计划。每条动作都要有证据，并满足动作类型及参数约束。';
  body=list([['目标节点','范围检查'],['动作类型','白名单'],['参数与字段','格式检查'],['证据引用','不能为空']].map(a=>row(...a)));
  result=kind==='plan'?'通过校验，共 '+count+' 项动作。执行器接收计划后会独立复核。':'校验失败时请求修正。无有效计划时，本次实验停止。'
 }else if(stage===5){
  title='Python 执行器';badge=applied.length+' / '+(count??'—')+' 项';
  note='复核计划后，按固定顺序逐项执行，并记录每项操作的影响。';
  const actions=record?cache.steps:DATA.steps;
  const start=Math.max(0,Math.min(applied.length-3,actions.length-5));
  const rows=(actions.length?actions:applied).slice(start,start+5).map((v,j)=>{
   const i=j+start;
   return row(String(i+1).padStart(2,'0')+'　'+actionLabel(v.action),targetName(v.node),i===e.index-1,actions.length?'data-outcome="'+i+'"':'')
  });
  body=list(rows.length?rows:[row('计划复核','已通过')]);
  result=kind==='merged'?'已合并 '+num(e.rows)+' 条记录，保留 '+num(e.rare)+' 条稀有样本。':kind==='applied'?targetName(e.node)+' · '+outcome(e):esc(flow.detail)
 }else{
  title='下游分类评估';badge=e.phase===6?'已完成':'评估中';
  note='治理后的数据用于训练，在独立测试集上评估两种分类器。';
  const merged=seen.find(x=>x.rows!=null);
  const score=key=>{const x=seen.find(v=>v.score===key);return showVal(x?.f1??x?.metrics?.macro_f1,f)};
  body=list([row('治理后记录',showVal(merged?.rows)),row('稀有类保留',showVal(merged?.rare)),row('RF Macro-F1',score('RF'),e.phase===4),row('HistGB Macro-F1',score('HistGB'),e.phase===5)]);
  result=record?'详细评估与执行记录可在本次实验审计中查看。':'本次随机森林 Macro-F1 从直接合并的 0.4837 提升至 0.5149。'
 }
 const link=reviewing()?`<button class="textbtn" data-event="${last}">查看对应事件 ${I('go')}</button>`:`<button class="textbtn" data-act="jobinfo">查看实验结果 ${I('go')}</button>`;
 return `<div class="inspectbody processbody"><div class="block"><div class="between"><h2>${title}</h2>${badge?tag(badge):''}</div><p>${note}</p></div><div class="block">${body}</div><div class="verdict"><div class="row">${I('pulse')}${stage===6?'评估结果':'当前证据'}</div><p>${result}</p></div>${link}</div>`
}
function inspect(){
 const el=$('.inspector');if(!el)return;
 const head=`<div class="row panes procnav">${['处理过程','节点详情','事件记录'].map((x,i)=>`<button data-pane="${i}" class="${i===pane?'active':''}">${x}</button>`).join('')}${ico(record?'jobinfo':'about','info','数据来源')}</div>`;
 if(record&&!hasTrace()&&!busy(record)){liveInspect();return}
 const old=el.querySelector('.streamin')?.scrollTop;
 el.innerHTML=head+(pane===0?processPanel():pane===1?(record?nodeDetail():`<div class="inspectbody">${facts()}</div>`):flowLog());
 if(pane===2){
  const list=el.querySelector('.streamin'),here=list.querySelector('.here');
  list.scrollTop=old??(here?Math.max(0,here.offsetTop-100):0)
 }
 if(pane===1&&!record)bindDonut()
}
