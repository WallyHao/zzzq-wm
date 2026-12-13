const $=s=>document.querySelector(s), modal=$('dialog'), main=$('main')
const stage=$('#stage'), dock=$('#dock')
let panelAction=''
function collapse(){
 delete stage.dataset.side
 dock.inert=true
 panelAction=''
 document.querySelectorAll('aside [aria-expanded]').forEach(b=>b.removeAttribute('aria-expanded'))
}
const paths={
 search:'M20 20l-5-5 M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0',
 grid:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 power:'M12 2v10 M6 5a9 9 0 1 0 12 0',
 wifi:'M2 8q10-9 20 0 M5 12q7-6 14 0 M8 16q4-3 8 0 M12 20h.1',
 audio:'M3 9h4l5-5v16l-5-5H3z M16 8q4 4 0 8 M19 5q6 7 0 14',
 bt:'M5 6l13 11-6 5V2l6 5L5 18',
 battery:'M2 6h18v12H2z M23 10v4 M6 10h9v4H6z',
 cpu:'M2 13h5l3-10 4 18 3-8h5',
 camera:'M2 7h5l2-3h6l2 3h5v13H2z M16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
 keys:'M2 5h20v14H2z M6 10h.1 M10 10h.1 M14 10h.1 M18 10h.1 M8 15h8',
 clip:'M9 5H5v16h14V5h-4 M9 3h6v4H9z M9 12h6 M9 16h4',
 lock:'M5 10h14v11H5z M8 10V7a4 4 0 1 1 8 0v3',
 proxy:'M12 2l9 4v5q0 7-9 11-9-4-9-11V6z M9 12l2 2 4-5',
 term:'M4 5l7 7-7 7 M13 19h7',
 window:'M3 4h18v16H3z M3 9h18'
}
const icon=k=>paths[k]?'<svg viewBox="0 0 24 24"><path d="'+paths[k]+'"/></svg>':''
const btn=(a,title,body,cls='')=>'<button class="'+cls+'" data-act="'+a+'" title="'+title+'" aria-label="'+title+'">'+body+'</button>'
const row=(a,k,t,v='')=>btn(a,t,icon(k)+t+'<span>'+v+'</span>','row')
const panel=(...items)=>'<section>'+items.join('')+'</section>'
const tool=(a,t,k=a)=>btn(a,t,icon(k))
const pad=n=>String(n).padStart(2,'0')
const apps=['Foot','Neovim','Firefox','Yazi']
const spaces=[[],[1,0],[2,1,0],[3],[]]
let ws=0,focus=0,volume=62,record=false,timer
const devices={wifi:'Yggdrasil_5G',bt:'AirPods Pro',audio:'内置扬声器',battery:'平衡',proxy:'规则'}
const command={apps:'应用启动',windows:'窗口切换',clip:'剪贴板',keys:'快捷键'}
const shortcuts={g:['signal','壁纸特效开关'],d:['apps','启动应用'],v:['clip','剪贴板'],w:['windows','窗口切换'],c:['control','控制中心'],p:['power','电源菜单'],l:['lock','锁屏'],o:['grid','工作区总览'],s:['camera','截屏与录制'],f:['full','窗口最大化'],q:['close','关闭窗口'],a:['art','原图 / 主题映射'],'?':['keys','快捷键']}
function rails(){
 $('#left').innerHTML=btn('apps','启动应用 · D','<svg viewBox="0 0 64 44"><path fill-rule="evenodd" d="M5 5H38L18 29H30L23 39H0L21 15H2ZM42 5H63L55 29L62 39H49L46 35L44 39H26ZM46 15L40 28H45L51 15Z"/></svg>','brand')+
 panel(...spaces.map((s,i)=>btn('ws'+i,'工作区 '+(i+1),pad(i+1),'space '+(s.length?'busy ':'')+(i===ws?'active':''))))+
 panel(tool('grid','工作区总览 · O'),tool('apps','搜索 · D','search'),tool('keys','快捷键 · ?'))
 $('#right').innerHTML=btn('date','日历与天气','','clock')+
 panel(tool('wifi','网络'),tool('bt','蓝牙'),tool('audio','音频'),tool('proxy','Mihomo'),btn('battery','电池与性能',icon('battery')+'86%','meter'))+
 panel(tool('cpu','系统监控'),tool('camera',record?'结束录制':'截屏与录制'),tool('power','电源菜单'))
 if(record)$('[data-act=camera]').style.color='var(--base08)'
 clock()
}
function clock(){
 const d=new Date()
 $('.clock').innerHTML=pad(d.getHours())+'<span>'+pad(d.getMinutes())+'</span><small>'+pad(d.getMonth()+1)+'/'+pad(d.getDate())+'</small>'
}
setInterval(clock,1000)
const content=[
 '<em>❯</em> fastfetch\n\n<em>wallyhao @ huginn</em>\n─────────────────────\nOS     NixOS 26.11\nWM     Qtile / Wayland\nShell  zsh\nTheme  ZZZQ · Aria\n\n<em>❯</em> ▍',
 '<em>  1   # 智能布局预览</em>\n  2   <strong>def</strong> layout(windows):\n  3       count = len(windows)\n  4       <strong>if</strong> count == 1:\n  5           return fill()\n  6       <strong>if</strong> count == 2:\n  7           return split(0.5)\n  8       return tile(windows)\n  9   ▍',
 '<em>●  github.com / WallyHao</em>\n\nYggdrasil\n━━━━━━━━━━━━━━━━━━\n\nPersonal NixOS configuration\n\n<strong>▸ hosts</strong>\n<strong>▸ modules</strong>\n<strong>▸ software</strong>\n  flake.nix',
 '<em>~/Workspace</em>\n\n  ▸ quill-nixos-config\n  ▸ yggdrasil-nixos-config\n<strong>  ▸ zzzq-wm</strong>']
let full=false
function draw(){
 rails()
 const list=spaces[ws]
 main.className=full||list.length<2?'':list.length===3?'multi three':'multi'
 main.innerHTML=list.map((app,i)=>full&&i!==focus?'':'<article aria-label="'+apps[app]+'" data-act="focus'+i+'" class="'+(i===focus?'focus':'')+'"><pre>'+content[app]+'</pre></article>').join('')
}
function toast(t){
 const o=$('output');o.textContent=t;o.className='show';clearTimeout(timer);timer=setTimeout(()=>o.className='',1800)
}
function show(title,sub,body){
 const side=['COMMAND','OVERVIEW'].includes(sub)?'start':'end'
 const slot=$('#'+side)
 if(dock.parentElement!==slot)slot.append(dock)
 dock.inert=false
 dock.innerHTML='<h2 id="heading">'+title+'<small>'+sub+'</small>'+btn('dismiss','收起','ESC ×')+'</h2>'+body
 stage.dataset.side=side
 dock.scrollTop=0
 document.querySelectorAll('aside [data-act]').forEach(b=>{
  if(b.dataset.act===panelAction)b.setAttribute('aria-expanded','true')
  else b.removeAttribute('aria-expanded')
 })
}
function search(mode){
 show(command[mode],'COMMAND','<input type="search" placeholder="搜索'+command[mode]+'…" aria-label="搜索"><div id="results"></div>')
 let items=[]
 if(mode==='apps')items=[...apps.map((a,i)=>['new'+i,i?'window':'term',a,['终端','编辑器','浏览器','文件管理器'][i]]),['windows','window','窗口切换','W'],['clip','clip','剪贴板','V'],['keys','keys','快捷键','?'],['control','wifi','控制中心','C']]
 if(mode==='windows')spaces.forEach((s,w)=>s.forEach((app,i)=>items.push(['go'+w+i,'window',apps[app],'WS '+pad(w+1)])))
 if(mode==='clip')items=['~/Workspace/zzzq-wm','#cde31c','https://github.com/maosensen/zzzUI','nix flake check'].map(t=>['paste','clip',t,'模拟粘贴'])
 if(mode==='keys')items=Object.entries(shortcuts).map(([k,[a,t]])=>[a,'keys',t,k.toUpperCase()])
 if(mode==='keys')items.push(['grid','grid','切换工作区','1–5'],['windows','window','切换焦点','← ↑ ↓ →'])
 const input=dock.querySelector('input')
 input.oninput=()=>$('#results').innerHTML=items.filter(i=>i.slice(2).join(' ').toLowerCase().includes(input.value.toLowerCase())).map(i=>row(...i)).join('')||'<p>无匹配结果</p>'
 input.oninput();input.focus({preventScroll:true})
}
const groups={
 wifi:['网络','Yggdrasil_5G','Guest','以太网','断开'],
 bt:['蓝牙','AirPods Pro','Keychron K3','断开'],
 audio:['声音输出','内置扬声器','AirPods Pro','HDMI'],
 battery:['电池 86%','节能','平衡','性能'],
 proxy:['Mihomo','规则','全局','直连','关闭']}
let mic=true
function control(current){
 show('控制中心','CONTROL','<label class="row">'+icon('audio')+'音量<input type="range" value="'+volume+'" oninput="volume=this.value;this.nextElementSibling.textContent=volume+\'%\'"><span>'+volume+'%</span></label>'+
 row('mic','audio','麦克风',mic?'开启':'静音')+
 Object.entries(groups).map(([k,[t,...options]])=>'<details '+(current===k?'open':'')+'><summary>'+icon(k)+t+'<span>'+devices[k]+'</span></summary>'+options.map((o,i)=>row('set-'+k+'-'+i,'',o,o===devices[k]?'●':'')).join('')+'</details>').join('')+
 row('cpu','cpu','资源监控','CPU 12%'))
}
function calendar(offset=0){
 const now=new Date(),d=new Date(now.getFullYear(),now.getMonth()+offset,1)
 const n=new Date(d.getFullYear(),d.getMonth()+1,0).getDate()
 show('日历','CALENDAR',row('date','','上海 · 多云  18°C','模拟天气')+'<header>'+btn('month'+(offset-1),'上月','‹')+d.getFullYear()+' / '+pad(d.getMonth()+1)+btn('month'+(offset+1),'下月','›')+'</header><div class="calendar">'+[...'一二三四五六日',...Array((d.getDay()+6)%7).fill(''),...Array.from({length:n},(_,i)=>i+1)].map(v=>'<b class="'+(!offset&&v===now.getDate()?'active':'')+'">'+v+'</b>').join('')+'</div>')
}
function act(a){
 if(a.startsWith('focus')){focus=+a.at(-1);document.querySelectorAll('article').forEach(el=>el.classList.toggle('focus',el.dataset.act===a));return}
 if(!/^(set-|mic$|month|ask)/.test(a))panelAction=a
 if(command[a])return search(a)
 if(a==='grid')return show('工作区','OVERVIEW','<div class="grid">'+spaces.map((s,i)=>btn('ws'+i,'切换工作区','<b>'+pad(i+1)+'</b>'+(s.map(j=>apps[j]).join(' · ')||'空闲'),ws===i?'active':'')).join('')+'</div>')
 if(a==='date')return calendar()
 if(a.startsWith('month'))return calendar(Number(a.slice(5)))
 if(a==='mic'){mic=!mic;return control()}
 if(a.startsWith('set-')){const [,k,i]=a.split('-');devices[k]=groups[k][+i+1];return control(k)}
 if(a==='control'||groups[a])return control(a)
 if(a==='cpu')return show('资源监控','HUGINN / DEMO',['CPU · 12%','GPU · 08%','RAM · 42%','下行 18.4 MB/s · 上行 2.1 MB/s'].map((v,i)=>row('control','cpu',v,'▰'.repeat([2,1,5,3][i]))).join(''))
 if(a==='camera')return show('屏幕捕捉','CAPTURE',row('shot','camera','区域截图')+row('shot','window','全屏截图')+row('rec','camera',record?'停止录制':'开始录屏'))
 if(a==='power')return show('会话','SESSION',row('lock','lock','锁屏','L')+['睡眠','注销','重新启动','关机'].map((v,i)=>row('ask'+i,'power',v)).join(''))
 if(a.startsWith('ask'))return show('确认'+['睡眠','注销','重新启动','关机'][a.at(-1)]+'？','DEMO',row('confirm','power','确认模拟操作')+row('dismiss','','取消'))
 if(a==='lock'){
 collapse();modal.innerHTML='<b>'+new Date().toTimeString().slice(0,5)+'</b><p>WALLYHAO　 /　 HUGINN</p>'+btn('dismiss','解锁','点击解锁 · 预览')
 if(!modal.open)modal.showModal();return
 }
 collapse()
 if(modal.open)modal.close()
 if(a==='dismiss')return
 if(a==='signal'){document.body.classList.remove('raw');return toast(document.body.classList.toggle('quiet')?'壁纸特效已关闭':'壁纸特效已开启')}
 if(a==='art')return toast(document.body.classList.toggle('raw')?'爱芮 · 官方原图':'ZZZQ · Base16')
 if(a==='paste'||a==='confirm'||a==='shot')return toast('模拟操作完成')
 if(a==='rec'){record=!record;rails();return toast(record?'模拟录制中':'模拟录制结束')}
 const list=spaces[ws]

 if(a.startsWith('ws')){ws=+a.at(-1);focus=0}
 if(a.startsWith('go')){ws=+a[2];focus=+a[3]}
 if(a.startsWith('new')){
 if(list.length===4)return toast('蓝图每个工作区最多预览四窗')
 list.push(+a.at(-1));focus=list.length-1
 }
 if(a==='close'){list.splice(focus,1);focus=0}
 full=a==='full'&&!full&&list.length>0
 draw()
}
document.onclick=e=>{
 const b=e.target.closest('[data-act]')
 if(!b)return
 if(b.closest('aside')&&b.dataset.act===panelAction&&stage.dataset.side)collapse()
 else act(b.dataset.act)
}
document.onkeydown=e=>{
 if(e.ctrlKey||e.metaKey||e.altKey)return
 if(modal.open)return
 if(stage.dataset.side){
 if(e.key==='Escape'){collapse();return}
 if(e.target.type==='search'&&e.key==='Enter')$('#results button')?.click()
 if(dock.contains(e.target)&&$('#results')&&['ArrowUp','ArrowDown'].includes(e.key)){
 e.preventDefault();const rows=Array.from(document.querySelectorAll('#results button'))
 rows[(rows.indexOf(e.target)+(e.key==='ArrowDown'?1:-1)+rows.length)%rows.length]?.focus()
 }
 if(e.target.type==='search'||e.target.type==='range'||e.key.startsWith('Arrow'))return
 if(shortcuts[e.key.toLowerCase()]?.[0]===panelAction){collapse();return}
 }
 const k=e.key.toLowerCase()
 if(shortcuts[k])act(shortcuts[k][0])
 else if(/^[1-5]$/.test(k))act('ws'+(k-1))
 else if(e.key.startsWith('Arrow')&&spaces[ws].length){
 const n=spaces[ws].length;focus=(focus+n+(['ArrowLeft','ArrowUp'].includes(e.key)?-1:1))%n
 if(full)draw();else act('focus'+focus)
 }
}
draw()

// Stable positions prevent reshuffling when the workspace changes.
function decorate(){
 let seed=73
 const rand=()=>((seed=seed*16807%2147483647)/2147483647)
 const layer=$('#signal')
 for(let i=0;i<106;i++){
  const dot=document.createElement('i')
  dot.style.cssText=`left:${rand()*100}%;top:${rand()*100}%;opacity:${.18+rand()*.58};--size:${1+rand()**3*3}px;--period:${10+rand()*10}s;--delay:-${rand()*20}s`
  layer.append(dot)
 }
 for(const [x,y,w] of [[8,26,6],[12,27,2],[21,55,3],[19,56,7],[26,56,1],[32,35,4],[38,76,2],[40,76.6,4],[65,23,5],[68,22.3,3],[79,63,6],[80,64,2],[74,82,5],[10,86,2],[15,14,2],[87,38,4]]){
  const line=document.createElement('b')
  line.style.cssText=`left:${x}%;top:${y}%;width:${w}%;opacity:${.25+rand()*.38}`
  layer.append(line)
 }
}
decorate()
