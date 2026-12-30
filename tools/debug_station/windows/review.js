'use strict'
const releases=[
 ['1.5.0','离线日志诊断','结束后生成报告；同步曲线、证据定位与成功轮对比。'],
 ['1.4.0','主入口统一','2026-12-30　整合 SITL v2.6.0 与 Harrier V2，保留调参和历史记录。'],
 ['1.3.0','独立安装','2026-12-29　独立部署 Windows 控制台和 WSL 后端。'],
 ['1.2.0','分层重投影','2026-12-29　支持灯条、端点、重投影和搜索区独立显示。'],
 ['1.1.0','装甲板调试','2026-12-29　加入双目观测、识别参数和下视视场角切换。'],
 ['1.0.0','首版控制台','2026-12-27　仿真启动、状态监控、参数快照、回滚和日志。']
]
$('labVersion').onclick=()=>modal('Flight Lab · 版本记录',[el('p','调试中心独立编号，当前仿真程序为 SITL v2.6.0。早期版本按本机更新记录回溯编号。'),...releases.map(([v,title,note])=>block('div','releaseLine',el('strong','v'+v+'　'+title),el('p',note)))])
function block(tag,cls,...nodes){let b=el(tag,'',cls);b.append(...nodes);return b}
const titles={...phases,WITHDRAW:'保护退出',HUMAN_STOP:'人工停止',RETURN_ACQUIRE:'复飞确认',ROUTE_ENTRY:'接入航线',EXCITE:'起飞定位',PAD_CONTACT_WAIT:'等待接地'}
const tabs={Summary:'诊断概览',Plots:'飞行曲线',Compare:'成功轮对比',Raw:'原始日志'}
const reviewNames={pass:'通过',fail:'失败',stop:'已停止',unknown:'未确认'}
const stageName=n=>titles[n]||n||'启动检查'
const seconds=t=>Number.isFinite(t)?t.toFixed(3)+' s':'—'
const reviewFiles=[...new Set([...fileList,'setpoints.jsonl','truth.csv','down_tag_quality.jsonl','raw_pressure.csv','native_stereo_rx.csv','vio_local_map.csv','vio_pair_profile.csv','vio_continuity.jsonl','stereo_delivery.jsonl','continuous_result.json','control_result.json','supervisor.log','sources.json','meta.json','f04_acceptance.json'])]
for(const n of reviewFiles)$('logfile').add(new Option(n,n))
let review=null,reviewSeq=0,tab='Summary',locked=null,recordList=[],rawTime=null,plot=null,baseline=null,requestSeq=0
for(const [key,label] of Object.entries(tabs)){
 let b=btn(label,()=>showTab(key));b.id='tab'+key;$('reviewTabs').append(b)
}
function reviewLeave(){reviewSeq++;requestSeq++;review=null;plot=null;locked=null;baseline=null}
function noticeReview(text){
 $('reviewNotice').textContent=text;$('reviewNotice').hidden=false;$('reviewBody').hidden=true
 $('export').disabled=true
}
function reviewBusy(s){
 if(page!=='logs')return
 if(s.busy===locked)return
 let was=locked;locked=s.busy
 if(locked){
   reviewSeq++;requestSeq++;plot=null;review=null
   noticeReview('任务运行中，离线诊断已暂停。结束后会自动加载本轮报告。')
   for(let id of ['logRun','logStage','folder'])$(id).disabled=true
 }else if(was){selected=s.meta?.id||'';logsPage()}
}
async function logsPage(){
 reviewLeave()
 selected=selected||last.meta?.id||''
 let seq=reviewSeq
 $('logStage').value='auto'
 noticeReview('正在读取本机运行记录…')
 for(let id of ['logRun','logStage','folder'])$(id).disabled=false
 let state=await api('review_status')
 if(seq!==reviewSeq||page!=='logs')return
 reviewBusy(state)
 if(locked)return
 recordList=await api('history')
 if(seq!==reviewSeq)return
 $('logRun').replaceChildren(...recordList.map(x=>new Option(when(x.start)+'　'+modes[x.mode]+' · '+x.status,x.id)))
 if(recordList.some(x=>x.id===selected))$('logRun').value=selected
 await getReport()
}
async function getReport(){
 let seq=++reviewSeq
 requestSeq++;selected=$('logRun').value;plot=null;review=null;baseline=null
 if(!selected)return noticeReview('还没有运行记录。')
 noticeReview('正在核对本轮审计、传感器与飞控日志…')
 try{
  const r=await api('diagnose',{id:selected,stage:$('logStage').value})
  if(seq!==reviewSeq||page!=='logs')return
  review=r
  $('reviewMeta').textContent=[r.flight?(r.stage==='live'?'完整任务':'无动力预检'):modes[r.mode],r.identity[1]?'SITL '+r.identity[1]:'历史记录',r.identity[2]].filter(Boolean).join('  ·  ')
  $('reviewBody').hidden=false;$('reviewNotice').hidden=true;$('export').disabled=false
  $('tabPlots').disabled=!r.flight;$('tabCompare').disabled=!r.flight
  showTab('Summary')
 }catch(e){if(seq===reviewSeq)noticeReview(e.message)}
}
for(let id of ['logRun','logStage'])$(id).onchange=getReport
function args(){return {id:review.id,stage:review.stage}}
async function showTab(k,options={}){
 if(!review)return
 tab=k
 let ticket=++requestSeq
 for(let t in tabs){$('review'+t).hidden=t!==k;$('tab'+t).classList.toggle('on',t===k)}
 let target=$('review'+k)
 try{
  if(k==='Summary')summary()
  if(k==='Raw')await readLog(options.file||$('logfile').value,options.time??null)
  if(k==='Plots'){
    if(!plot){
      $('plotArea').textContent='正在加载曲线…'
      let data=await api('curves',args());if(ticket!==requestSeq)return
      plot=setupPlot(data.series)
    }
    if(options.key)selectGroup(options.key)
    if(Number.isFinite(options.time))focusTime(options.time)
    else paintPlots()
    $('plotTimeline').replaceChildren(...stageList())
  }
  if(k==='Compare'){
    if(!baseline){
      target.replaceChildren(el('div','正在查找同配置的成功记录…','box'))
      let b=await api('compare',args());if(ticket!==requestSeq)return
      baseline=b
    }
    comparePage()
  }
 }catch(e){if(ticket===requestSeq)toast(e.message)}
}
function stageList(){
 const row=el('div','','stageList')
 let ss=review.stages
 ss.forEach((s,i)=>{
   const fail=review.state==='fail'&&Number.isFinite(review.time)&&s.t<=review.time&&s.name===review.phase&&!ss.slice(i+1).some(x=>x.t<=review.time&&x.name===s.name)
   let b=btn('',()=>{showTab('Plots',{time:fail?review.time:s.t});$('reviewTabs').scrollIntoView({block:'nearest'})},fail?'fault':'')
   b.append(el('small',fmt(s.t,2)+' s'),el('span',stageName(s.name)))
   row.append(b)
 })
 return [block('div','row',el('h2','飞行时间线'),el('small','选择阶段定位曲线')),ss.length?row:el('p','未记录飞行阶段。','reviewMuted')]
}
async function tuneFor(q){
 $('search').value=q;$('editable').checked=false
 if(!params)await loadParams()
 $('group').value='全部分组'
 go('tune');paintParams()
}
function summary(){
 const r=review,i=r.info
 let t=el('div','','box reviewMain '+r.state)
 const head=block('div','reviewLead',el('span',reviewNames[r.state],'reviewBadge'),el('span',i.module),el('span',i.confidence))
 if(r.flight&&r.state==='fail'&&r.phase)head.append(el('span',(stageName(r.phase)===i.module?'':stageName(r.phase)+' · ')+seconds(r.time)))
 t.append(head,el('h2',i.title,'reviewTitle'),el('p',i.cause,'reviewCause'))
 if(i.chain.length)t.append(block('div','causeChain',...i.chain.map(x=>el('span',x))))
 let buttons=el('div','','buttons')
 if(r.flight&&i.chart)buttons.append(btn(r.time!=null?'查看故障曲线 →':'查看飞行曲线 →',()=>showTab('Plots',{key:i.chart,time:r.time}),'primary'))
 buttons.append(btn('定位原始日志',()=>showTab('Raw',{file:i.source,time:r.time})))
 if(i.query)buttons.append(btn('相关参数 →',()=>tuneFor(i.query)))
 t.append(block('div','reviewAction',el('b',r.state==='pass'?'复查':'建议'),el('span',i.next)),buttons)
 let ev=block('div','box reviewFacts',block('div','row',el('h2','判断依据'),el('small','点击查看来源')))
 for(let f of i.facts){
  let raw=f.file!=='电机曲线'
  let b=btn('',()=>raw?showTab('Raw',{file:f.file,time:f.time}):showTab('Plots',{key:'motors',time:f.time}),'fact')
  b.append(el('span',f.label),el('strong',f.value),el('span','↗'))
  b.title=f.file;ev.append(b)
 }
 if(!i.facts.length)ev.append(el('p','没有可量化的飞行证据。请核对原始输出。','reviewMuted'))
 let wrap=$('reviewSummary')
 wrap.replaceChildren(block('div','reviewGrid',t,ev))
 if(r.flight)wrap.append(block('article','box',...stageList()))
 if(r.modules.length){
   let cards=el('div','','healthList')
   for(let [name,grade,detail] of r.modules){
    let item=block('div','healthBox '+grade,el('b',name),el('small',detail))
    item.title=detail;cards.append(item)
   }
   wrap.append(block('article','box',block('div','row',el('h2','模块检查'),el('small','绿色：有有效记录　橙色：需复查　红色：触发退出　灰色：数据不足')),cards))
 }
 wrap.append(el('p',r.id+'　·　仅分析本机已有日志，缺失数据不作推断。','reviewMuted'))
}
function comparePage(){
 let b=baseline,box=el('article','','box')
 $('reviewCompare').replaceChildren(box)
 box.append(el('h2','同机型成功轮对比'))
 if(!b.id){box.append(el('p','没有其他符合条件的成功轮。仅匹配相同任务、仿真版本、机体、视场角、Viewer 模式与模型文件的记录。','reviewMuted'));return}
 box.append(el('p','参考：'+b.id+'　·　最近一次匹配的成功记录，可能晚于所选轮次。各轮覆盖的阶段和时长可能不同。','reviewMuted'))
 if(!review.identity[1]||!review.identity[2])box.append(el('p','旧记录未标注版本或机体名称，仅按可用的模型文件及运行信息匹配。','reviewMuted'))
 if(b.geometry)box.append(el('p','本轮和参考轮的碰撞体配置不同，接地和复飞数据需结合场景解读。','warn'))
 const table=el('table')
 function row(cells,h=false){table.append(block('tr','',...cells.map(x=>el(h?'th':'td',x))))}
 row(['指标','本轮','成功参考','本轮 − 参考'],true)
 for(const k of new Set([...Object.keys(review.metrics),...Object.keys(b.metrics)])){
  const v=review.metrics[k],u=b.metrics[k],delta=v-u
  row([k,fmt(v,2),fmt(u,2),(delta>0?'+':'')+fmt(delta,2)])
  if(Number.isFinite(delta)&&delta!==0)table.lastChild.lastChild.className='delta'
 }
 box.append(table)
 let diff=block('article','box',el('h2','配置差异'))
 diff.append(el('p',b.geometry===null?'缺少碰撞几何快照。':b.geometry?'两轮加载的碰撞体配置不同。':'两轮加载的碰撞体配置一致。'))
 if(b.params.length)diff.append(el('p','参数（参考 → 本轮）：'+b.params.map(x=>x[0]+' '+x[1]+' → '+x[2]).join('、')))
 else diff.append(el('p','可比参数未发现差异。'))
 if(b.sources.length)diff.append(block('details','',el('summary','源码与配置差异 · '+b.sources.length+' 项'),el('pre',b.sources.join('\n'))))
 diff.append(btn('打开参考轮',()=>{selected=b.id;logsPage()}))
 $('reviewCompare').append(diff)
}
async function openArmorLog(){go('logs');let n=0;while(!review&&page==='logs'&&!locked&&n++<80)await new Promise(r=>setTimeout(r,80));if(review)showTab('Raw',{file:'board_camera_observations.jsonl'})}
async function readLog(file,t){
 if(!review)return
 let seq=++logSeq,ticket=requestSeq
 rawTime=/\.(csv|jsonl)$/.test(file)?t:null
 $('logfile').value=file;$('logtext').textContent='正在读取…';$('filter').value=''
 let v=await api('log',{...args(),file,time:rawTime})
 if(ticket!==requestSeq||seq!==logSeq)return
 logData=v;paintLog()
 $('clearTime').disabled=rawTime==null
 $('logfoot').textContent=file==='f04_acceptance.json'?'来自本轮 continuous_source.tar 内的配置快照。':rawTime==null?'显示文件末尾，完整数据请打开日志目录。':'仿真时刻 '+seconds(rawTime)+' 附近 ±4 秒，最多显示距离最近的 50 行。'
}
function paintLog(){
 const q=$('filter').value.toLowerCase(),pre=$('logtext')
 pre.textContent=logData.split('\n').filter(x=>x.toLowerCase().includes(q)).join('\n')||'本轮暂无对应数据或匹配行。'
 pre.scrollTop=rawTime==null?pre.scrollHeight:0
}
$('filter').oninput=paintLog
$('logfile').onchange=()=>readLog($('logfile').value,rawTime)
$('clearTime').onclick=()=>readLog($('logfile').value,null)
$('folder').onclick=()=>{if(selected)api('folder',{id:selected,stage:$('logStage').value,root:tab==='Raw'&&['console.log','meta.json','changes.diff','parameters.json','sources.json','supervisor.log'].includes($('logfile').value)})}
$('export').onclick=async()=>{if(review){await api('export',args());toast('已导出至运行目录 · diagnosis_'+review.stage+'.json')}}

// Curves always share a simulation-time viewport; y axes stay independent.
const chartDefs={
 height:['飞行高度','m','feedback.jsonl',{truthZ:'Gazebo',cmdZ:'目标',pxZ:'PX4',evZ:'VIO'}],
 rise:['复飞相对高度','m','setpoints.jsonl',{truthZRise:'真值',cmdUpRise:'目标',pxUpRise:'PX4',tofRise:'ToF'}],
 boundaryX:['起飞区 · 东向','m','feedback.jsonl',{stereoX:'双目',truthX:'真值',edgeX:'边界'}],
 boundaryY:['起飞区 · 北向','m','feedback.jsonl',{stereoY:'双目',truthY:'真值',edgeY:'边界'}],
 path:['东向位置','m','feedback.jsonl',{truthX:'真值',cmdX:'目标',pxX:'PX4',evX:'VIO'}],
 north:['北向位置','m','feedback.jsonl',{truthY:'真值',cmdY:'目标',pxY:'PX4',evY:'VIO'}],
 motors:['电机输出','指令值','timeline.jsonl',{motor0:'M1',motor1:'M2',motor2:'M3',motor3:'M4'}],
 state:['飞控与接地','0 / 1','timeline.jsonl',{armed:'解锁',contact:'接地',offboard:'Offboard'}],
 angles:['姿态','°','feedback.jsonl',{roll:'横滚',pitch:'俯仰',yaw:'航向'}],
 speed:['速度','m/s','feedback.jsonl',{speed:'PX4 合速度'}],
 offset:['航迹偏差','m','feedback.jsonl',{routeError:'去程目标水平差',turnOffset:'掉头偏移',corridorXY:'返航水平偏差',corridorZ:'返航高度偏差'}],
 flare:['精降测高差','m','feedback.jsonl',{flareDiff:'气压与 Tag 高度差'}],
 tracking:['视觉定位','0 / 1','feedback.jsonl',{tracking_valid:'跟踪',inertial_ba2:'BA2',fusion:'位置融合'}],
 perf:['接收与跟踪频率','Hz','vio.log',{vio:'VIO',camera:'双目',imu:'IMU'}],
 features:['视觉特征点','个','vio_local_map.csv',{features:'特征点数'}],
 age:['初始化数据时龄','ms','feedback.jsonl',{imu_age_s:'IMU',pressure_age_s:'气压',stereo_age_s:'双目'}],
 dds:['辅助双目 DDS 传输','ms','stereo_delivery.jsonl',{dds:'发布至接收'}],
 delay:['双目曝光时龄','仿真 ms','stereo_delivery.jsonl',{age:'曝光至回调'}],
 pressure:['起飞相对高度','m','feedback.jsonl',{baro:'气压',stereoH:'双目',targetH:'目标'}],
 tof:['ToF 测距','m','tof_observations.csv',{tof:'有效斜距'}],
 aid:['复飞与精降测高','m','feedback.jsonl',{tof_up_m:'ToF',fused_up_m:'融合高度',bias_m:'偏差修正'}],
 tag:['AprilTag 识别','0 / 1','tag_localizer.csv',{tagfront:'前视',tagdown:'下视'}],
 tagPx:['下视重投影','px','down_tag_quality.jsonl',{tagPx:'重投影误差'}],
 tagError:['精降对中','mm','feedback.jsonl',{tagError:'水平偏差'}],
 board:['装甲板重投影','px','board_camera_observations.jsonl',{boardPx:'双目最大值'}],
 gap:['装甲板双目位置差','mm','board_camera_observations.jsonl',{gap:'双目差'}],
 rtf:['仿真实时率','×','truth.csv',{rtf:'RTF'}]
}
const colors=['#147a78','#c1493e','#4e60ae','#bc791e']
function setupPlot(data){
 let limit=Math.max(1,review.time||0,...review.stages.map(s=>s.t))
 for(let a of Object.values(data))limit=Math.max(limit,a.at(-1)?.[0]||0)
 let available=Object.keys(chartDefs).filter(k=>Object.keys(chartDefs[k][3]).some(id=>data[id]?.length))
 $('chartSelect').replaceChildren(...available.map(k=>new Option(chartDefs[k][0],k)))
 $('faultWindow').disabled=review.time==null
 const time=review.time
 let group=available.includes(review.info.chart)?review.info.chart:available[0]
 $('chartSelect').value=group||''
 return {data,limit,group,available,left:time!=null?Math.max(0,time-5):0,right:time!=null?Math.min(limit,time+3):limit,cursor:time,lock:false}
}
function selectGroup(key){
 if(plot?.available.includes(key)){plot.group=key;$('chartSelect').value=key}
}
function focusTime(t){
 if(!plot)return
 const p=plot;p.cursor=t;p.lock=true
 p.left=Math.max(0,t-5);p.right=Math.min(p.limit,t+3)
 if(p.right<=p.left){p.left=0;p.right=p.limit}
 paintPlots()
}
function wholeTime(){
 if(!plot)return
 Object.assign(plot,{left:0,right:plot.limit,cursor:null,lock:false})
 paintPlots()
}
$('wholeWindow').onclick=wholeTime
$('faultWindow').onclick=()=>focusTime(review.time)
$('chartSelect').onchange=()=>{selectGroup($('chartSelect').value);wholeTime()}
$('pointLog').onclick=()=>{if(plot?.group)showTab('Raw',{file:chartDefs[plot.group][2],time:plot.cursor??(plot.left+plot.right)/2})}
function paintPlots(){
 if(tab!=='Plots'||!plot||page!=='logs')return
 const p=plot,root=$('plotArea')
 if(!p.group){root.textContent='本阶段没有可绘制的采样。';return}
 root.replaceChildren()
 let pair=({rise:'motors',motors:'height',state:'motors',height:'motors',path:'north',north:'path',boundaryX:'angles',boundaryY:'angles',perf:'rtf',tracking:'features',board:'gap',tof:'aid',tag:'tagPx',pressure:'angles'})[p.group]||'height'
 let views=[]
 for(let k of [p.group,pair]){
  if(!p.available.includes(k))continue
  let [name,unit,file,labels]=chartDefs[k],c=el('canvas'),time=el('small'),legend=el('div','','legends')
  let header=block('div','row plotHead',block('div','',el('b',name+' · '+unit),time),legend)
  root.append(header,c)
  let lines=[]
  for(let [id,title] of Object.entries(labels)){
   if(!p.data[id])continue
   let value=el('span'),b=block('span','',el('b',title+' '),value)
   b.style.color=colors[lines.length];legend.append(b)
   lines.push({a:p.data[id],value,color:b.style.color,id})
  }
  views.push({c,time,lines,unit,k})
 }
 const render=()=>{for(let v of views)renderCanvas(v,p)}
 render()
 for(let {c} of views){
  let drag
  const ratio=e=>Math.max(0,Math.min(1,(e.clientX-c.getBoundingClientRect().left-68)/(c.clientWidth-90)))
  const shift=(x,w)=>{p.left=Math.max(0,Math.min(p.limit-w,x));p.right=p.left+w}
  c.onwheel=e=>{
   e.preventDefault()
   const r=ratio(e),w=p.right-p.left,next=Math.max(.25,Math.min(p.limit,w*Math.exp(e.deltaY*.0016)))
   shift(p.left+r*(w-next),next);render()
  }
  c.onpointerdown=e=>{drag=[e.clientX,p.left];c.setPointerCapture(e.pointerId)}
  c.onpointermove=e=>{
   if(drag){let w=p.right-p.left;shift(drag[1]-(e.clientX-drag[0])*w/(c.clientWidth-90),w)}
   if(!p.lock||drag)p.cursor=p.left+ratio(e)*(p.right-p.left)
   render()
  }
  c.onpointerup=e=>{
    if(drag&&Math.abs(e.clientX-drag[0])<4){p.cursor=p.left+ratio(e)*(p.right-p.left);p.lock=!p.lock}
    drag=null;render()
  }
  c.onpointercancel=()=>drag=null
  c.ondblclick=wholeTime
 }
 root.append(el('small','位置为 H 台配准后的 ENU 坐标；复飞高度分别从阶段起点归零。曲线按仿真秒对齐、保留分段极值。'))
}

function renderCanvas({c,time,lines,unit,k},p){
 const w=c.clientWidth,h=c.clientHeight,r=window.devicePixelRatio||1
 if(w<110)return
 if(c.width!==Math.round(w*r)||c.height!==Math.round(h*r)){c.width=Math.round(w*r);c.height=Math.round(h*r)}
 let g=c.getContext('2d');g.setTransform(r,0,0,r,0,0);g.clearRect(0,0,w,h)
 let l=p.left,z=p.right,span=Math.max(z-l,.0001)
 let x=t=>68+(w-90)*(t-l)/span
 let lo=Infinity,hi=-Infinity
 for(let line of lines){
   line.visible=line.a.filter(([t])=>t>=l&&t<=z)
   for(let [,v] of line.visible){lo=Math.min(lo,v);hi=Math.max(hi,v)}
 }
 if(!isFinite(lo)){lo=0;hi=1;g.fillStyle='#796e69';g.textAlign='center';g.fillText('此时间段无采样',w/2,h/2)}
 if(unit==='0 / 1'){lo=0;hi=1}
 if(lo===hi){lo-=.1;hi+=.1}
 let y=v=>14+(h-46)*(hi-v)/(hi-lo),digits=hi-lo<.02?4:hi-lo<2?3:hi-lo<35?1:0
 g.font='11px Consolas, monospace';g.lineWidth=1;g.textAlign='right'
 for(let j=0;j<=4;j++){
   let v=lo+(hi-lo)*j/4
   g.fillStyle='#857979';g.fillText(fmt(v,digits),60,y(v)+4)
   g.fillStyle='#eae7e3';g.fillRect(68,y(v),w-90,1)
 }
 g.textAlign='center'
 for(let j=0;j<=6;j++){
  let t=l+span*j/6;g.fillStyle='#8b807f';g.fillText(fmt(t,span<8?2:1),x(t),h-10)
 }
 if(review.time!=null&&review.time>=l&&review.time<=z){
   let a=Math.max(l,review.time-.3),b=Math.min(z,review.time+.3)
   g.fillStyle='#be3d3217';g.fillRect(x(a),7,x(b)-x(a),h-32)
   g.fillStyle='#b0423b';g.fillRect(x(review.time),5,1.5,h-31)
 }
 let cursor=p.cursor??z
 if(cursor<l||cursor>z)cursor=(l+z)/2
 const current=review.stages.filter(o=>o.t<=cursor).at(-1)
 time.textContent='　'+seconds(cursor)+'  '+(current?stageName(current.name):'')
 g.fillStyle='#5e54537a';g.fillRect(x(cursor),4,1,h-28)
 for(let {a,visible,value,color,id} of lines){
  g.beginPath();g.lineWidth=1.7;g.strokeStyle=color;g.lineJoin='round'
  let prev=null,best=null,dist=Infinity
  let gap=['perf','rtf','state','tracking'].includes(k)?2.2:.52
  for(let [t,v] of visible){
   if(prev==null||t-prev[0]>gap)g.moveTo(x(t),y(v))
   else{if(unit==='0 / 1')g.lineTo(x(t),y(prev[1]));g.lineTo(x(t),y(v))}
   if(Math.abs(t-cursor)<dist){dist=Math.abs(t-cursor);best=[t,v]}
   prev=[t,v]
  }
  g.stroke()
  if(visible.length===1){g.fillStyle=color;g.fillRect(x(visible[0][0])-2,y(visible[0][1])-2,4,4)}
  if(best&&dist<gap){
   g.fillStyle=color;g.beginPath();g.arc(x(best[0]),y(best[1]),3,0,2*Math.PI);g.fill()
   value.textContent=fmt(best[1],unit==='m'?4:unit==='0 / 1'||unit==='指令值'?0:2)
  }else value.textContent='—'
 }
}
window.addEventListener('resize',paintPlots)
