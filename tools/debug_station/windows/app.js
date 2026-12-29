'use strict'
const $=id=>document.getElementById(id), el=(name,txt='',cls='')=>{let n=document.createElement(name);n.textContent=txt;n.className=cls;return n}
const btn=(name,fn,style='')=>{let b=el('button',name,style);b.onclick=fn;return b}
const modes={full:'完整任务',check:'无动力检查',all:'全套模块测试',tag:'Tag 识别',tof:'ToF 测高',turn:'掉头恢复',guard:'VIO 跳变保护',change:'参数验证'}
const menus={home:['仿真控制台','M3 3H10V10H3ZM14 3H21V10H14ZM3 14H10V21H3ZM14 14H21V21H14Z'],armor:['装甲板重投影','M2 8V3H7M17 3H22V8M2 16V21H7M17 21H22V16M8 8V16M16 8V16M11 12H13'],tune:['参数工作台','M3 7H8M12 7H21M3 17H14M18 17H21M8 4H12V10H8ZM14 14H18V20H14Z'],tests:['模块测试','M8 3H16M10 3V10L4 20H20L14 10V3M8 14H16'],logs:['日志诊断','M2 12H7L10 3L14 21L17 12H22'],history:['运行记录','M3 4V10H9M3 9A9 9 0 1 1 4 17M12 7V12L16 14']}
const phases={WAIT_START:'等待输入',PREFLIGHT:'起飞前检查',ACQUIRE:'接管准备',ARMING:'仿真解锁',CLIMB:'起飞爬升',SHIFT_RIGHT:'横向激励',EXCITE:'惯性初始化',SETTLE:'姿态稳定',POSITION_REQUEST:'位置接管',HPAD_HOLD:'悬停定位',ROUTE_ENTRY:'航线接入',OUTBOUND:'前往基地板',TERMINAL_HOLD:'基地板前悬停',BOARD_HOVER:'基地板定位',BOARD_RETREAT:'退至落地区',LAND:'基地板落地',DISARM:'落地停机',BOARD_RELEASE:'释放控制',RECOVER_SAME_MAP:'原图重定位',RETURN_ACQUIRE:'复飞接管',RELAUNCH:'重新起飞',TURN_HPAD:'掉头',RETURN_ROUTE:'返航',TAG_ACQUIRE:'捕获机库 Tag',TAG_DESCEND:'Tag 引导下降',TAG_FLARE:'近地精降',PAD_CONTACT_WAIT:'等待接地',PAD_DISARM:'机库停机',COMPLETE:'阶段结束',RELEASE:'释放控制'}
const fileList=['board_camera_observations.jsonl','board_camera.log','nested_observations.jsonl','console.log','timeline.jsonl','controller.log','vio.log','feedback.jsonl','stereo.log','tag_localizer.csv','tof_observations.csv','px4.log','gazebo.log','bridge.log','vio_guard.log','continuous_audit.json','flight_audit.json','changes.diff','parameters.json']
let page='',running=false,launching=false,online=false,selected='',last={},timer,params,draft={},rows=[],loading=false,logData='',prevJob='',logSeq=0,archive=''
function toast(s){let o=$('toast');o.textContent=s;o.hidden=false;clearTimeout(timer);timer=setTimeout(()=>o.hidden=true,4800)}
async function api(op,args={}){
 let res=await fetch('api',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({op,...args})})
 if(!res.ok)throw Error('本地连接失效，请重新打开桌面入口')
 let r=await res.json();if(r.error)throw Error(r.error);return r.result
}
window.onunhandledrejection=e=>{e.preventDefault();let m=e.reason.message||String(e.reason);if($('modal').open)$('mfoot').prepend(el('span',m,'warn'));else toast(m)}
function modal(title,content,actions=[]){$('mtitle').textContent=title;$('mbody').replaceChildren(...content);$('mfoot').replaceChildren(...actions);if(!$('modal').open)$('modal').showModal()}
$('close').onclick=()=>$('modal').close()
$('guide').onclick=()=>api('guide')
for(let [k,[title,path]] of Object.entries(menus)){let b=btn('',()=>go(k));b.id='nav_'+k;b.innerHTML='<svg viewBox="0 0 24 24"><path d="'+path+'"/></svg>'+title;$('nav').append(b)}
function go(k){
 if(!menus[k])k='home';page=k
 for(let x in menus){$(x).hidden=x!==k;$('nav_'+x).classList.toggle('active',x===k)}
 $('heading').textContent=menus[k][0];$('eyebrow').textContent='WSL   /   SITL     ·     0'+(Object.keys(menus).indexOf(k)+1)
 if(k==='home'){draw(last);poll()}
 if(k==='armor')refreshArmor();if(k==='history')historyPage()
 if(k==='logs')logsPage()
 if(k==='tune'&&(!params||!Object.keys(draft).length))loadParams()
}
function fmt(n,d=1){return Number.isFinite(n)?n.toFixed(d):'—'}
function when(t){return new Date(t*1000).toLocaleString('zh-CN',{hour12:false})}
function dur(t){return Math.floor(t/60)+':'+String(t%60).padStart(2,'0')}
function pad(n){return Number.isFinite(n)?fmt(n*1000,2)+' mm':'—'}
function syncButtons(){$('downFov').disabled=running||launching;document.querySelectorAll('[data-start]').forEach(b=>b.disabled=running||launching||!online);$('stop').disabled=!running||!online;$('headless').disabled=$('viewer').disabled=running||launching;$('apply').disabled=running||!Object.keys(draft).length||!online}
async function start(mode,request){
 if(launching||running)return toast('正在运行，请先结束本轮')
 launching=true;syncButtons()
 try{let id=await api('start',{mode,down_fov:Number($('downFov').value),viewer:['full','check'].includes(mode)&&$('viewer').checked,request});archive='';selected='';running=true
 if(request){draft={};params=null}
 $('modal').close();go('home');toast('已启动 '+modes[mode]+' · '+id.slice(-13))
 }finally{launching=false;syncButtons()}
}
document.querySelectorAll('[data-start]').forEach(b=>b.onclick=()=>start(b.dataset.start))
$('stop').onclick=async()=>{await api('stop');toast('已请求停止，正在等待本轮进程退出')}
$('gotoLogs').onclick=()=>{selected=last.meta?.id;go('logs')}
$('testlog').onclick=()=>$('gotoLogs').click()
$('openRun').onclick=()=>api('folder',{id:last.meta?.id})

function draw(s){
 const c=$('flight'),w=c.clientWidth,h=c.clientHeight;if(!w||!h)return
 let r=window.devicePixelRatio||1;c.width=w*r;c.height=h*r
 let g=c.getContext('2d');g.scale(r,r);let pts=s.truth||[]
 const scale=Math.min((w-74)/13.6,(h-72)/3.1),X=x=>w/2+(x-18.65)*scale,Y=y=>h/2-(y-7.22)*scale
 g.fillStyle='#faf9f6';g.fillRect(0,0,w,h)
 g.strokeStyle='#e9e4dc';g.lineWidth=.75;g.font='11px Consolas';g.fillStyle='#978c82'
 for(let n=0;n<40;n++){let x=X(n),y=Y(n)
 g.beginPath();g.moveTo(x,0);g.lineTo(x,h);g.moveTo(0,y);g.lineTo(w,y);g.stroke()
 if(x>25&&x<w-15&&n%2===0)g.fillText(n+'m',x-9,h-8);if(y>18&&y<h-25)g.fillText(n+'m',6,y+4)}
 function station(x,y,name){g.strokeStyle='#b9aaa0';g.lineWidth=1.4;g.setLineDash([4,3]);g.beginPath();g.arc(X(x),Y(y),15,0,2*Math.PI);g.stroke();g.setLineDash([]);g.fillStyle='#705f5a';g.font='12px "Microsoft YaHei"';g.textAlign='center';g.fillText(name,X(x),Y(y)-24)}
 station(13.116631,7.032968,'H 机库');station(24.18,7.9667,'基地板区')
 g.textAlign='left';g.lineJoin='round';g.strokeStyle='#b64540';g.lineWidth=2.4;g.beginPath()
 for(let a of pts)g.lineTo(X(a[1]),Y(a[2]));g.stroke()
 if(pts.length){let a=pts.at(-1);for(let [size,color] of [[11,'#be514429'],[6,'white'],[4.5,'#af423e']]){g.fillStyle=color;g.beginPath();g.arc(X(a[1]),Y(a[2]),size,0,Math.PI*2);g.fill()}}
 else {g.fillStyle='#91847e';g.textAlign='center';g.fillText('等待本轮 Gazebo 真值数据',w/2,h/2)}
}
window.addEventListener('resize',()=>draw(last))
function render(s){
 let m=s.meta||{},busy=s.active,sim=['full','check'].includes(m.mode),live=s.stage==='live',a=s.ages||{},p=s.perf||{}
 let selector=$('downFov')
 if(busy&&sim){
  if(!selector.dataset.saved)selector.dataset.saved=selector.value
  selector.value=String(m.down_fov||90)
 }else if(selector.dataset.saved){
  selector.value=selector.dataset.saved;delete selector.dataset.saved
 }
 if(busy&&sim)$(m.viewer?'viewer':'headless').checked=true
 $('verdict').textContent=m.mode?modes[m.mode]+'  ·  '+(busy?(m.phase==='preflight'?'校验环境':sim?(live?'任务运行中':'无动力检查中'):m.status):m.status):'准备就绪'
 $('runid').textContent=m.id?(busy?'当前运行  ':archive?'历史记录  ':'最近记录  ')+m.id:'Gazebo  /  PX4 SITL'
 if(archive)$('runid').append(btn('返回最新',()=>{archive='';poll()}))
 $('notice').hidden=!s.failure&&!m.rollback;$('notice').textContent=(m.rollback?'已自动回滚。':'')+(s.failure?JSON.stringify(s.failure):'')
 let metric=(n,v,u='')=>{let b=el('div'),l=el('div',v+' ','value');l.append(el('small',u));b.append(el('small',n),l);return b}
 let stale=k=>busy&&(a[k]==null||a[k]>3)
 let t=s.truth?.at(-1)
 $('metrics').replaceChildren(metric('墙钟用时',dur(s.elapsed||0)),metric('仿真时刻',fmt(s.sim),'s'),metric('VIO 跟踪',stale('vio')?'—':fmt(p.hz),'Hz'),metric('IMU 接收',stale('vio')?'—':fmt(p.imu,0),'Hz'),s.pad!=null?metric('水平落点误差',fmt(s.pad*1000,2),'mm'):metric('仿真实时率',fmt(s.rtf,2),'×'))
 $('mapAge').textContent=t?(busy?'真值延迟 '+fmt(a.truth)+' s':'本轮轨迹'):'等待真值'
 $('coords').replaceChildren(...['东 E','北 N','高 U'].map((n,i)=>el('span',n+'  '+fmt(t?.[i+1],3)+' m')))
 draw(s)

 let yes=(x,on='是',off='否')=>x==null?'—':x?on:off,vec=x=>x?.map(n=>fmt(n,2)).join('  ')||'—'
 $('latest').textContent=busy?'实时 · 1 s':'末次采样'
 let pair=(k,n,v)=>{let r=el('div','','pair'),b=el('b',stale(k)?(a[k]==null?'等待数据':'数据过期'):v,stale(k)?'muted':'');b.title=b.textContent;r.append(el('span',n),b);return r}
 $('sensors').replaceChildren(pair('timeline','PX4 / Offboard',yes(s.arm==null?null:s.arm===2,'解锁','锁定')+' · '+yes(s.offboard,'接管','未接管')),pair('feed','位置 NED · m',vec(s.position)),pair('feed','速度 · m/s',s.velocity?.every(Number.isFinite)?fmt(Math.hypot(...s.velocity),2):'—'),pair('vio','惯性初始化 / BA2',[p.init,p.ba2].map(x=>yes(x,'完成','等待')).join(' / ')),pair('vio','特征点 / 地图',fmt(p.features,0)+' / '+fmt(p.map,0)),pair('feed','融合 · 位 / 速 / 高',s.fusion?.map(x=>yes(x,'开','关')).join(' / ')||'—'),pair('tag','Tag 观测',s.tag?.length?(s.tag[0]==='down'?'下视':'前视')+' · '+(s.tag[1]==='1'?'检出':'未检出'):'—'),pair('tof','ToF 测距',s.tof?.length?(s.tof[3]==='1'?fmt(+s.tof[0],3)+' m':'无效'):'—'))
 const milestones=[['无动力','DRY'],['初始化','CLIMB'],['去程','OUTBOUND'],['落地','LAND'],['重定位','RECOVER_SAME_MAP'],['复飞','RELAUNCH'],['掉头','TURN_HPAD'],['返航','RETURN_ROUTE'],['Tag 引导','TAG_ACQUIRE'],['精降','TAG_DESCEND'],['完成','PASS']]
 let index=s.final==='PASS'?10:live?milestones.findLastIndex(([n,k])=>s.stages?.some(e=>e.phase===k)):sim?0:-1
 $('flow').replaceChildren(...milestones.map(([name,k],i)=>{let l=el('div','','step '+(s.final==='PASS'||i<index||i===0&&s.dry==='PASS'?'done':i===index?'now':''));l.append(el('i',String(i+1)),name);return l}))
 $('stageName').textContent=s.final==='PASS'?'任务完成':phases[s.phase]||s.phase||(sim?'等待阶段日志':'未在执行航线')
 $('summary').textContent=sim?'无动力审计 '+(s.dry||'—')+'　·　任务审计 '+(s.final||'—')+'　·　'+(m.viewer?(s.viewer?'Viewer 已检出':'Viewer 未检出'):'无头仿真'):(m.mode?modes[m.mode]+' · '+m.status:'启动完整仿真会先执行无动力检查')
 $('testresult').textContent=(m.mode?modes[m.mode]+'   '+m.status+'\n':'')+(s.test||'暂无输出')
}
async function poll(){
 if(loading)return;loading=true
 try{
  let s=await api('status',archive?{id:archive}:{});if(archive&&s.busy){archive='';s=await api('status')}running=s.busy;online=true;$('offline').hidden=true
  $('connected').textContent='WSL 已连接';$('connected').className='ok'
  $('cpu').textContent='CPU  '+fmt(s.cpu,0)+'%';$('mem').textContent='内存  '+fmt(s.mem,0)+'%';$('space').textContent='剩余 '+fmt(s.space,0)+' GB'
  let key=s.meta?.id+s.meta?.status
  if(prevJob&&prevJob!==key){if(page==='history')historyPage();if(page==='logs'&&!selected)logsPage();if(page==='tune'&&!running&&!Object.keys(draft).length)loadParams()}
  prevJob=key;last=s;render(s)
  if(page==='logs'&&$('follow').checked)readLog()
 }catch(e){online=false;$('connected').textContent='连接中断';$('connected').className='';$('offline').hidden=false;$('offline').textContent='数据已暂停 · '+e.message}
 finally{loading=false;syncButtons()}
}
for(let [k,note] of Object.entries({all:'连续任务回归与场景断言',tag:'前视、嵌套标签与下降时序',tof:'测距投影、时效与高度辅助',guard:'位置跳变、参考系与恢复',turn:'回中、制动与恢复窗口'})){
 let card=el('div','','box'),b=btn('运行测试',()=>start(k));b.dataset.start=k;card.append(el('h2',modes[k]),el('p',note),b);$('cases').append(card)
}
for(let name of fileList)$('logfile').add(new Option(name,name))
async function logsPage(){let records=await api('history');$('logRun').replaceChildren(...records.map(x=>new Option(when(x.start)+'  '+modes[x.mode],x.id)));if(selected)$('logRun').value=selected;readLog()}
async function readLog(){
 let id=$('logRun').value,seq=++logSeq
 if(!id){$('logtext').textContent='还没有运行记录';return}
 let txt=await api('log',{id,stage:$('logStage').value,file:$('logfile').value});if(seq!==logSeq)return
 logData=txt;paintLog()
}
function paintLog(){let filter=$('filter').value.toLowerCase(),o=$('logtext');o.textContent=logData.split('\n').filter(x=>x.toLowerCase().includes(filter)).join('\n')||'本次运行暂无对应日志或匹配行。';if($('follow').checked)o.scrollTop=o.scrollHeight;$('logfoot').textContent='显示文件尾部，完整内容请打开本轮文件夹。'}
$('filter').oninput=paintLog
for(let id of ['logRun','logfile','logStage'])$(id).onchange=()=>{selected=$('logRun').value;readLog()}
for(let id of ['folder','export'])$(id).onclick=async()=>{if(!$('logRun').value)return;await api(id,{id:$('logRun').value,stage:$('logStage').value,root:id==='folder'&&['console.log','parameters.json','changes.diff'].includes($('logfile').value)});if(id==='export')toast('诊断报告已导出至运行目录')}
async function historyPage(){
 let a=await api('history');$('records').replaceChildren()
 for(let m of a){
 let r=el('tr'),title=el('td',when(m.start));title.append(el('small',m.id));r.append(title)
 for(let v of [modes[m.mode]+(m.mode==='full'?' · '+(m.down_fov||90)+'°':''),m.status,m.dry||'—',m.live||'—',pad(m.pad)])r.append(el('td',v,v==='失败'?'warn':v==='通过'?'ok':''))
 let td=el('td');td.append(btn('详情',async()=>{let s=await api('status',{id:m.id});modal(modes[m.mode]+' · '+m.status,[el('p',m.id),el('pre',JSON.stringify({...m,stages:s.stages},null,2))],[btn('运行文件',()=>api('folder',{id:m.id,root:true})),btn('查看日志',()=>{$('modal').close();selected=m.id;$('logfile').value='console.log';$('logStage').value='auto';go('logs')})])}));if(m.mode==='full')td.append(btn('重投影',()=>{if(running)return toast('本轮运行中，请结束后查看历史');archive=m.id;sampleOn=false;lastOnly=true;go('armor');poll()}),btn('轨迹',()=>{if(running)return toast('本轮运行中，请结束后查看历史轨迹');archive=m.id;go('home')}));r.append(td);$('records').append(r)
 }}
$('refreshHistory').onclick=historyPage

async function loadParams(){
 let data=await api('catalog');params=data;draft={}
 let group=$('group').value;$('group').replaceChildren(...['全部分组',...new Set(data.items.map(x=>x.group))].map(g=>new Option(g,g)))
 if(group)$('group').value=group
 $('hint').textContent='点击参数行查看影响。受冻结校验保护的配置只供核对。'
 paintParams()
}
function mark(){let n=Object.keys(draft).length;$('dirty').textContent=n?'待应用 '+n+' 项':'与工作副本一致';syncButtons()}
function paintParams(){
 if(!params)return
 let q=$('search').value.trim().toLowerCase(),group=$('group').value
 let fragment=document.createDocumentFragment()
 params.items.forEach((x,i)=>{
 if(($('editable').checked&&!x.key)||(group!=='全部分组'&&x.group!==group)||![x.group,x.name,x.symbol,x.key,x.file,x.note].join(' ').toLowerCase().includes(q))return
 let r=el('tr','',x.key in draft?'dirty':''),name=el('td',x.name);name.title=x.symbol;name.append(el('small',x.group));r.append(name)
 let scale=x.unit.startsWith('×0.01')?100:x.unit.startsWith('×0.1 ')?10:1
 let display=v=>scale===1?v:(Number(v)/scale).toFixed(scale===100?2:1)
 for(let v of [x.default,x.value]){let td=el('td',display(v));td.title=v;r.append(td)}
 let td=el('td')
 if(x.key){let s=el('select');for(let v of x.options)s.add(new Option(display(v),v));s.value=draft[x.key]??params.values[x.key]
 s.onchange=()=>{let n=Number(s.value);if(n===params.values[x.key])delete draft[x.key];else draft[x.key]=n;r.classList.toggle('dirty',x.key in draft);mark()};td.append(s)}else td.append(el('small','只读'))
 let src=el('td');src.append(btn('L'+x.line,()=>showSource(x,i)));r.append(td,el('td',scale===1?x.unit:(x.unit.split(' ')[1]||'比值')),src)
 r.onclick=r.onmouseenter=()=>{$('hint').textContent=x.file+'  ·  '+x.symbol+'　'+x.note};fragment.append(r)
 })
 $('count').textContent=fragment.childElementCount+' / '+params.items.length+' 条记录　·　'+Object.keys(params.values).length+' 项可调'
 $('params').replaceChildren(fragment);mark()
}
async function showSource(x,index){
 let data=await api('source',{path:x.path,index}),pre=el('pre')
 data.text.split('\n').forEach((s,j)=>pre.append(el('span',String(j+1).padStart(4)+' │ '+s,j+1===data.line?'focus':'')))
 modal(x.name,[el('p',x.path),el('p',x.note),pre]);pre.querySelector('.focus')?.scrollIntoView({block:'center'})
}
$('search').oninput=paintParams;$('group').onchange=$('editable').onchange=paintParams
$('reload').onclick=()=>{if(!Object.keys(draft).length||confirm('清除当前草稿，重新读取？'))loadParams()}
function preset(values){draft={};for(let [k,v] of Object.entries(values))if(v!==params.values[k])draft[k]=v;paintParams();$('modal').close()}
$('reset').onclick=()=>preset(Object.fromEntries(params.items.filter(x=>x.key).map(x=>[x.key,+x.default])))
$('save').onclick=()=>{let name=el('input');name.type='text';name.placeholder='方案名';modal('保存参数方案',[name],[btn('保存',async()=>{params.profiles=await api('profile',{name:name.value,values:{...params.values,...draft}});$('modal').close();toast('方案已保存')},'primary')]);name.focus()}
$('profiles').onclick=()=>modal('方案库',params.profiles.length?params.profiles.map(x=>{let r=el('div','','row');r.append(el('b',x.name),btn('载入为草稿',()=>preset(x.values)));return r}):[el('p','目前还没有方案。可先选择目标值，然后点击保存方案。')])
async function preview(req){
 req.expected=params.expected
 let patch=await api('preview',{request:req})
 modal('核对变更',[el('p','备份工作副本 → 应用修改 → 运行全套模块测试。失败或停止时自动恢复。'),el('pre',patch)],[btn('取消',()=>$('modal').close()),btn('应用并验证',()=>start('change',req),'primary')])
}
$('apply').onclick=()=>preview({draft})
$('versions').onclick=()=>modal('版本回滚',params.versions.map(x=>{let r=el('div','','row');r.append(el('span',when(x.time)+'   '+x.label),btn('对比并恢复',()=>preview({version:x.id})));return r}))
let sampleOn=false,lastOnly=false,armBusy=false,armKey='',armAt=0
$('armLink').onclick=()=>go('armor')
$('armTune').onclick=async()=>{
 $('search').value='装甲板'; $('editable').checked=true
 if(!params)await loadParams()
 $('group').value='全部分组';go('tune');paintParams()
}
$('armLogs').onclick=async()=>{
 selected=last.meta?.id;go('logs');$('logfile').value='board_camera_observations.jsonl';await readLog()
}
$('sample').onclick=()=>{sampleOn=!sampleOn;lastOnly=false;armKey='';refreshArmor()}
$('lastFix').onclick=()=>{sampleOn=false;lastOnly=!lastOnly;armKey='';refreshArmor()}
// Homography from the four reprojected LED axis ends (LT, LB, RT, RB).
// The simulated front plate has 129.2 mm pitch and 8 x 55 mm lights.
function armorPlane([a,d,b,c]){
 const dx=b[0]-c[0],dy=b[1]-c[1],ex=d[0]-c[0],ey=d[1]-c[1]
 const sx=a[0]-b[0]+c[0]-d[0],sy=a[1]-b[1]+c[1]-d[1]
 const det=dx*ey-ex*dy
 if(Math.abs(det)<1e-6)return null
 const g=(sx*ey-ex*sy)/det,h=(dx*sy-sx*dy)/det
 return (x,y)=>{
  const u=x/129.2+.5,v=y/55+.5,w=1+g*u+h*v
  return a.map((z,i)=>(z*(1-u-v)+b[i]*(1+g)*u+d[i]*(1+h)*v)/w)
 }
}
let armRecord=null
const layers=[...document.querySelectorAll('.armLegend input')]
for(const layer of layers)layer.onchange=()=>paintArmorBoxes(armRecord)
$('armReset').onclick=()=>{
 for(const layer of layers)layer.checked=layer.defaultChecked
 paintArmorBoxes(armRecord)
}

function paintArmorBoxes(record){
 armRecord=record
 const canvas=$('armBoxes'),ctx=canvas.getContext('2d')
 ctx.clearRect(0,0,canvas.width,canvas.height)
 const legacy=!!record&&!record.clean
 $('armLegacy').hidden=!legacy
 for(const id of ['showObserved','showProjected','showGuess','showRoi'])$(id).closest('label').hidden=legacy
 if(!record)return
 const side=record.zoom||240
 record.eyes.forEach((eye,index)=>{
  const valid=eye.status==='ok'&&eye.observed?.length===4&&eye.projected?.length===4
  const center=eye.observed||eye.guess
  if(!center?.length)return
  const origin=[960,720].map((limit,i)=>Math.max(0,Math.min(limit-side,
   Math.trunc(center.reduce((sum,p)=>sum+p[i],0)/center.length-side/2))))
  const local=p=>p.map((x,i)=>(x-origin[i])*400/side)
  ctx.save()
  ctx.scale(2,2)
  ctx.translate(400*index,0)
  ctx.beginPath();ctx.rect(0,0,400,400);ctx.clip()
  ctx.lineJoin='round'
  function line(points,color,width,closed=false){
   ctx.beginPath()
   points.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y))
   if(closed)ctx.closePath()
   ctx.strokeStyle='#10151ba6';ctx.lineWidth=width+1.2;ctx.stroke()
   ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke()
  }
  if(!legacy&&$('showRoi').checked&&eye.roi){
   let [x,y,w,h]=eye.roi
   ctx.setLineDash([5,4])
   line([[x,y],[w,y],[w,h],[x,h]].map(local),'#cdd5de',1,true)
   ctx.setLineDash([])
  }
  if(!valid){
   if(!legacy&&$('showGuess').checked)for(const [x,y] of (eye.guess||[]).map(local)){
    for(const k of [-1,1])line([[x-4,y-k*4],[x+4,y+k*4]],'#bbc5d0',1.4)
   }
   ctx.restore()
   return
  }
  const plane=armorPlane(eye.projected)
  const measured=eye.observed.map(local)
  const length=(a,b)=>Math.hypot(b[0]-a[0],b[1]-a[1])
  const size=Math.min(1,Math.max(.38,(length(measured[0],measured[1])+length(measured[2],measured[3]))/150))
  const radius=1.4+4*size
  if(plane&&$('showPlate').checked){
   const corners=[[-75,-65],[75,-65],[75,65],[-75,65]].map(v=>local(plane(...v)))
   corners.forEach((v,i)=>{
    function stub(j){
     const end=corners[j%4], ratio=Math.min(.2,(12+10*size)/length(v,end))
     return v.map((x,k)=>x+(end[k]-x)*ratio)
    }
    line([stub(i+3),v,stub(i+1)],'#62f6b7',1.3+size*1.25)
   })
  }
  if(plane&&$('showStrip').checked)for(const [j,x] of [[0,-64.6],[2,64.6]]){
   const [a,b]=measured.slice(j,j+2)
   const len=length(a,b)
   if(len<1)continue
   const dx=(b[0]-a[0])/len,dy=(b[1]-a[1])/len
   const half=length(local(plane(x-4,0)),local(plane(x+4,0)))/2+1.4
   const cap=legacy?8:($('showObserved').checked||$('showProjected').checked?radius+2:1.4)
   const pt=([u,v],i,k)=>[u+i*cap*dx+k*half*dy,v+i*cap*dy-k*half*dx]
   line([pt(a,-1,-1),pt(a,-1,1),pt(b,1,1),pt(b,1,-1)],'#d9a7ff',.95+.72*size,true)
  }
  if(!legacy&&$('showObserved').checked)for(const [x,y] of measured){
   ctx.beginPath();ctx.arc(x,y,radius,0,Math.PI*2)
   ctx.strokeStyle='#ffcd34';ctx.lineWidth=.8+size;ctx.stroke()
  }
  if(!legacy&&$('showProjected').checked)for(const [x,y] of eye.projected.map(local)){
   const r=radius*.69
   ctx.beginPath();ctx.moveTo(x-r,y);ctx.lineTo(x+r,y)
   ctx.moveTo(x,y-r);ctx.lineTo(x,y+r)
   ctx.strokeStyle='#27f3ff';ctx.lineWidth=.9+.65*size;ctx.stroke()
  }
  ctx.restore()
 })
}

async function refreshArmor(){
 if(page!=='armor'||armBusy||document.hidden)return
 let delay=sampleOn||!last.active||lastOnly?1200:Math.max(100,Math.floor(1000/(params?.values?.armor_VIEW_HZ||5)))
 if(armKey&&performance.now()-armAt<delay)return
 armAt=performance.now()
 armBusy=true
 let id=archive||last.meta?.id, key=[id,sampleOn,lastOnly].join(':')
 try{
  $('sample').textContent=sampleOn?'退出示例':'查看示例'
  $('lastFix').textContent=lastOnly?'跟随本轮':'最近有效帧'
  if(key!==armKey){
   paintArmorBoxes(null);$('armImage').hidden=true;$('armEmpty').hidden=false;$('armMetrics').replaceChildren()
   $('armTime').textContent='';$('armRun').textContent=id||'';armKey=key
  }
  if(!sampleOn && !id){$('armState').textContent='等待定位';return}
  let s=sampleOn?await api('armor_sample'):await api('projection',{id,last_valid:lastOnly})
  if(key!==[archive||last.meta?.id,sampleOn,lastOnly].join(':'))return
  if(!s){
   $('armState').textContent=last.active?'等待板前定位':'暂无重投影'
   $('armEmpty').textContent=lastOnly?'这一轮尚无有效双目帧':last.active?'进入板前定位阶段后自动刷新':'选择有装甲板记录的完整任务，或查看示例'
   $('armEmpty').hidden=false;paintArmorBoxes(null);$('armImage').hidden=true;$('armMetrics').replaceChildren();$('armTime').textContent=''
   return
  }
  let ok=!!s.result
  $('armState').textContent=(s.sample?'仿真示例':s.validOnly?'最近有效帧':!last.active||s.age>1.5?'保留帧':'实时')+' · '+(ok?'双目定位成功':'未通过定位检查')
  $('armRun').textContent=s.sample?'OGRE · 悬停样本 · 非实时':s.id+'  /  '+(s.hinted?'跟踪提示':'全区搜索')+'  /  下视 '+(last.meta?.down_fov||90)+'°'
  $('armTime').textContent=s.sample?'':fmt(s.exposure_us/1e6,3)+' s  ·  '+fmt(s.age,1)+' 秒前'
  $('armImage').src='data:image/jpeg;base64,'+s.frame
  await $('armImage').decode()
  if(key!==[archive||last.meta?.id,sampleOn,lastOnly].join(':'))return
  paintArmorBoxes(s)
  $('armImage').hidden=false;$('armEmpty').hidden=true
  let metrics=$('armMetrics');metrics.replaceChildren()
  for(let [name,val] of [['左目 RMS',fmt(s.eyes[0].rms,3)+' px'],['右目 RMS',fmt(s.eyes[1].rms,3)+' px'],['左右位置差',pad(s.result?.eye_gap_m)],['图案相关度 L / R',s.eyes.map(e=>fmt(e.score,2)).join(' / ')],['双目耗时',fmt(s.solve_ms,2)+' ms']]){
   let item=el('div');item.append(el('small',name),el('strong',val));metrics.append(item)
  }
 }catch(e){$('armState').textContent='预览不可用 · '+e.message;paintArmorBoxes(null);$('armImage').hidden=true}
 finally{armBusy=false}
}
setInterval(refreshArmor,100)

async function init(){
 let v=new URLSearchParams(location.search).get('view')
 let shortcut=['check','full'].includes(v)
 if(shortcut)history.replaceState(null,'',location.pathname+'?view=home')
 go(shortcut?'home':v);setInterval(poll,1000)
 if(page!=='home')await poll()
 if(shortcut){while(loading)await new Promise(r=>setTimeout(r,100));if(online&&!running)await start(v)}
}
init()
