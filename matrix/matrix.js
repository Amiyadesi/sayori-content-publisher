'use strict';
const {platforms:P,labels:L,groups:G,lang:Lang,type:Kind,id:uid,isOpen,make,blank,key,progress,tasks,matches,overdue,urlOk,uniquePlat,brief}=Matrix;
const $=s=>document.querySelector(s), $$=s=>Array.from(document.querySelectorAll(s));
const e=x=>String(x??'').replace(/[&<>"']/g,s=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[s]));
const ic=(name,size=18)=>icons[name].replace('width="20" height="20"','width="'+size+'" height="'+size+'"');
const token=$('meta[name=desk]').content,local=/^[a-f0-9]{64}$/.test(token),single=location.protocol==='file:';
const mod=$('#modal'),root=$('#main'),box='sayori-matrix-1';
let data,rev=0,noteTimer,failSave=false,busy=false,activeTab='matrix',activeId='',filters={},lastView='matrix',pendingImport=null,mouse=null;
const now=()=>{const t=new Date();return new Date(t-t.getTimezoneOffset()*60000).toISOString().slice(0,16)};
const fmt=s=>s?s.replace('T',' '):'未填日期';
const project=id=>data.projects.find(x=>x.id===id);
const byId=(j,id)=>j.rows.find(r=>r.id===id);
const tabNames={matrix:'分发矩阵',todo:'待办清单',archive:'已发布归档',assets:'素材库'};
const logo=(p)=>'<span class="pf">'+Art.logo(p)+'<span>'+e(P[p])+'</span></span>';
const textBtn=(a,t,i='',c='',v='')=>'<button type="button" class="btn '+c+'" data-do="'+a+'" data-val="'+e(v)+'">'+(i?ic(i):'')+t+'</button>';
const iconBtn=(a,t,i,v='',c='')=>'<button type="button" data-do="'+a+'" title="'+e(t)+'" aria-label="'+e(t)+'" data-val="'+e(v)+'" class="iconbtn '+c+'">'+ic(i)+'</button>';
const cover=j=>'<img class="cover" alt="" src="'+Art.cover(j.art)+'">';
const safeLink=(u,name)=>urlOk(u)?'<a href="'+e(u)+'" target="_blank" rel="noopener noreferrer">'+e(name)+' '+ic('ExternalLink',14)+'</a>':'';
const opts=(o,v)=>Object.entries(o).map(([k,n])=>'<option value="'+e(k)+'" '+(k===String(v)?'selected':'')+'>'+e(n)+'</option>').join('');
const pick=(key,o,v,label,filter=false)=>'<div class="select"><select '+(filter?'data-filter':'name')+'="'+key+'" aria-label="'+e(label)+'">'+opts(o,v)+'</select>'+ic('ChevronDown',15)+'</div>';
const field=(label,name,v='',ph='',extra='')=>'<label>'+label+'<input name="'+name+'" value="'+e(v)+'" placeholder="'+e(ph)+'" autocomplete="off" '+extra+'></label>';
const area=(label,name,v='',ph='',size=3)=>'<label>'+label+'<textarea name="'+name+'" rows="'+size+'" placeholder="'+e(ph)+'">'+e(v)+'</textarea></label>';
const typed=k=>'<span class="inline">'+ic(k==='v'?'MonitorPlay':'FileText',15)+Kind[k]+'</span>';
const statusIcon={published:'Check',ready:'Clock',plan:'CircleDashed',wip:'Pencil',scheduled:'CalendarClock',skip:'Minus'};
const status=(r,short=false)=>'<span class="status '+(overdue(r)?'late':r.status)+'" title="'+e(L[r.status])+'">'+ic(statusIcon[r.status],short?14:15)+(short?(r.l==='en'?'英':'中'):overdue(r)?'待核实':L[r.status])+'</span>';
const actId=(j,r)=>j.id+'|'+r.id;
const title=(j,r)=>r.title||j.title;
function notice(message,warn=false){
 const n=$('#toast');n.textContent=message;n.className=warn?'warning':'';n.hidden=false;
 clearTimeout(noteTimer);noteTimer=setTimeout(()=>n.hidden=true,warn?6500:3200)
}
async function api(path,body){
 const r=await fetch(path,body===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json','X-Desk':token},body:JSON.stringify(body)});
 const obj=await r.json();if(!r.ok)throw Error(obj.error||'未能写入，请刷新后重试');return obj
}
async function init(){
 try{
   const state=local?await api('/api/matrix'):JSON.parse(localStorage.getItem(box)||'null');
   if(state?.data){data=Matrix.check(state.data);rev=state.rev}
   else {
     data=Matrix.check(examples());
     if(!local)localStorage.setItem(box,JSON.stringify({rev:0,data}))
   }
 }catch(err){
   failSave=true;data=examples();
   notice('原数据未能读取，已进入只读预览。请检查存储权限或本机连接',true)
 }
 followHash();if(local)checkInbox()
}
async function write(next,msg='已保存'){
 if(failSave)throw Error('只读预览，请重新载入原数据后再操作');
 if(busy)return false;busy=true;
 try{
   Matrix.check(next);
   if(local)rev=(await api('/api/matrix',{rev,data:next})).rev;
   else {
     const prev=JSON.parse(localStorage.getItem(box)||'null');
     if((prev?.rev||0)!==rev)throw Error('另一个窗口已更新，请刷新后重试');
     localStorage.setItem(box,JSON.stringify({rev:rev+1,data:next}));rev++
   }
   data=next;mod.close();render();notice(msg);if(local)checkInbox();return true
 }finally{busy=false}
}
function popup(h,body,footer='',cls=''){
 mod.className=cls;
 mod.innerHTML='<form id="editform"><div class="modalhead"><h2>'+e(h)+'</h2>'+iconBtn('close','关闭','X')+'</div><div class="modalbody">'+body+'<div id="formerror" role="alert"></div></div>'+(footer?'<div class="modalfoot">'+footer+'</div>':'')+'</form>';
 if(!mod.open)mod.showModal();
 mod.scrollTop=0;$('#editform').onsubmit=ev=>ev.preventDefault()
}
const footer=(name,lead='')=>lead+'<span class="spacer"></span>'+textBtn('close','取消')+'<button type="submit" class="btn primary">'+name+'</button>';
function submit(fn){$('#editform').onsubmit=async ev=>{
 ev.preventDefault();if(busy)return;
 try{await fn(Object.fromEntries(new FormData(ev.target).entries()),structuredClone(data))}
 catch(ex){if($('#formerror')&&mod.open)$('#formerror').textContent=ex.message;else notice(ex.message,true)}
}}
function confirmBox(h,message,name,fn){popup(h,'<p class="expl">'+e(message)+'</p>',footer(name),'small');submit(fn)}
let previousFilters={};
function go(t,id='',f={}){
 if(t==='detail'&&activeTab!=='detail')previousFilters={...filters};
 lastView=t==='detail'&&activeTab!=='detail'?activeTab:lastView;filters=f;
 const hash='#'+t+(id?'/'+id:'');if(location.hash!==hash)history.pushState(null,'',hash);
 activeTab=t;activeId=id;document.body.classList.remove('menu');mod.close();render();window.scrollTo(0,0)
}
function followHash(){
 const [t,id]=location.hash.slice(1).split('/');
 activeTab=t==='detail'&&project(id)?'detail':Object.hasOwn(tabNames,t)?t:'matrix';activeId=id||'';filters={};render()
}
window.onpopstate=followHash;
function sidebar(){
 const items=[['matrix','LayoutGrid'],['todo','ListChecks'],['archive','Archive'],['assets','Layers']];
 const pending=data.projects.flatMap(tasks).length;
 const series=data.series.map((s,i)=>'<button class="navbtn series '+(filters.series===s?'on':'')+'" data-do="series" data-val="'+i+'"><span class="folder c'+(i%5)+'">'+ic('Folder',17)+'</span><span>'+e(s)+'</span><small>'+data.projects.filter(j=>j.series===s).length+'</small></button>').join('');
 $('#aside').innerHTML='<div class="wordmark"><img alt="" src="brand.svg">Sayori <strong>Studio</strong>'+iconBtn('menu','收起导航','X','','mobile')+'</div><nav>'+items.map(([t,i])=>'<button type="button" class="navbtn '+((activeTab===t||activeTab==='detail'&&t==='matrix')&&!filters.series?'on':'')+'" data-do="tab" data-val="'+t+'">'+ic(i,19)+tabNames[t]+(t==='todo'?'<span class="count">'+pending+'</span>':'')+'</button>').join('')+'</nav>'+
 '<div class="serieshead">内容系列'+iconBtn('addSeries','添加系列','Plus')+'</div><div class="serieslist">'+series+'</div><div class="sidebarbottom">'+
 (local&&receipts.length?'<button data-do="reviewLinks" class="navbtn on">'+ic('Link2')+'核对片场链接<span class="count">'+receipts.length+'</span></button>':'')+
 (local?'<button data-do="studioIn"  class="navbtn">'+ic('Inbox')+'从片场导入'+(unlinkedCount?'<span class="count">'+unlinkedCount+'</span>':'')+'</button><a class="navbtn" href="/studio" target="_blank" rel="noopener">'+ic('Clapperboard')+'片场手记'+ic('ExternalLink',14)+'</a>':'')+
 '<button data-do="data" class="navbtn">'+ic('Database')+'数据与备份</button><button class="profile" data-do="data">'+Art.avatar+'<div><b>Amiya_desi</b><small>'+(local?'本机工作台':single?'单文件版':'Sites · 私密预览')+'</small></div>'+ic('Settings2',17)+'</button></div>'
}
function render(){
 if(activeTab==='detail'&&!project(activeId)){activeTab='matrix';activeId='';history.replaceState(null,'','#matrix')}
 if(filters.series&&!data.series.includes(filters.series))delete filters.series;
 sidebar();const j=project(activeId);
 document.title=(j?j.title:tabNames[activeTab])+' · Sayori Studio';
 const head=activeTab==='detail'?'<button data-do="back" class="back">'+ic('ChevronLeft')+' 返回'+tabNames[lastView]+'</button>':'<h1>'+tabNames[activeTab]+'</h1>';
 const badge=failSave?'只读预览':data.samples?'示例模式':local?'已存本机':'浏览器保存';
 root.innerHTML='<header>'+iconBtn('menu','打开导航','Menu','','mobile')+head+'<button class="saveinfo" data-do="data">'+ic(data.samples?'Layers':local?'HardDrive':'CheckCircle2',15)+badge+'</button><div class="spacer"></div>'+
 (activeTab==='detail'?textBtn('editProject','编辑项目','PenLine','',j.id)+textBtn('addRow','添加版本','Plus','primary',j.id+'|'):iconBtn('data','导入与导出','Download','','outlined')+textBtn('new','记录内容','Plus','primary'))+'</header>'+
 (filters.series?'<button class="tag" data-do="clear">'+e(filters.series)+' '+ic('X',16)+'</button>':'')+
 (activeTab==='detail'?detail(j):(activeTab==='matrix'?stats():'')+'<section class="panel"><div id="bar">'+toolbar()+'</div><div id="list"></div></section>');
 if(activeTab!=='detail')showList()
}
function stats(){
 const items=data.projects.filter(j=>!filters.series||j.series===filters.series).flatMap(tasks);
 return '<section class="summaries">'+['translate','pair','sync'].map((g,i)=>{
 const count=items.filter(x=>x.group===g).length;
 return '<button class="summary s'+i+'" data-do="focus" data-val="'+g+'"><div><span>'+['视频英化','图文互转','多平台同步'][i]+'</span><div><b>'+count+'</b><small>'+['个待补版本','项待改编','处待同步'][i]+'</small></div></div>'+Art.cards[i]+'</button>'}).join('')+'</section>'
}
function toolbar(){
 const select=(k,o,name)=>pick(k,{'':name,...o},filters[k]||'',name,true);
 const groups=activeTab==='todo'?select('group',G,'全部任务'):'';
 return '<div class="toolbar"><label class="query">'+ic('Search',17)+'<input type="search" aria-label="搜索内容" id="q" placeholder="搜索标题、链接或素材" value="'+e(filters.q)+'"></label>'+groups+
 (activeTab==='assets'?'':select('k',Kind,'全部类型')+select('l',Lang,'全部语言')+(activeTab==='archive'?'':select('status',{open:'全部待办',...L},'全部状态'))+select('p',P,'全部平台'))+
 '<div class="spacer"></div>'+(activeTab==='matrix'?textBtn('columns','平台列','SlidersHorizontal','quiet'):activeTab==='todo'?textBtn('ics','存入日历','CalendarPlus','quiet'):'')+'</div>'
}
function showList(){
 const el=$('#list');if(!el)return;
 const pos=$('.tablewrap')?.scrollLeft||0;
 const any=Object.values(filters).some(Boolean);
 const js=data.projects.filter(j=>matches(j,filters));
 const view=activeTab==='matrix'?matrix(js):activeTab==='todo'?todo(js):activeTab==='archive'?archive(js):assets(js);
 el.innerHTML=(any?'<div class="filterhint">已筛选'+textBtn('clear','清除条件','X','quiet')+'</div>':'')+(view||empty(any?'没有符合条件的内容':({todo:'目前没有待补版本',archive:'标记为已发布的内容会出现在这里',assets:'给项目添加字幕、封面或录屏后，就能在这里找到',matrix:'先记下刚做好的文章或视频'})[activeTab],any?'清除筛选':'记录内容',any?'clear':'new'));
 if($('.tablewrap'))$('.tablewrap').scrollLeft=pos
}
const empty=(message,t,a,v='')=>'<div class="empty">'+ic('Inbox',32)+'<p>'+message+'</p>'+textBtn(a,t,'','',v)+'</div>';
const meta=j=>[...new Set(j.rows.map(r=>r.k))].sort().reverse().map(typed).join('<span class="dot">·</span>')+(j.series?'<span class="divide"></span>'+e(j.series):'');
function rowName(j){return '<button class="rowname" data-do="detail" data-val="'+j.id+'">'+cover(j)+'<span class="clip"><b>'+e(j.title)+'</b><small>'+meta(j)+'</small></span></button>'}
function meter(j){const [n,d]=progress(j);return '<button class="meter" data-do="detail" data-val="'+j.id+'" title="已发布 '+n+' / '+d+' 个版本"><span>'+n+' <small>/ '+d+'</small></span><progress max="'+(d||1)+'" value="'+n+'"></progress></button>'}
function matrix(js){
 if(!js.length)return '';
 const cols=filters.p?[filters.p]:data.pins;
 const heads=cols.map(p=>'<th>'+logo(p)+'</th>').join('');
 const body=js.map(j=>'<tr><th scope="row">'+rowName(j)+'</th>'+cols.map(p=>{
   const rows=j.rows.filter(r=>r.p===p);
   const title=rows.map(r=>Lang[r.l]+Kind[r.k]+' · '+L[r.status]+(r.at?' · '+fmt(r.at):'')).join('\n');
   return '<td><button class="cell '+(!rows.length?'unplanned':'')+'" title="'+e(title||'未计划，点此添加')+'" aria-label="'+e(j.title+' '+P[p]+' '+(title||'添加目标'))+'" data-do="'+(rows.length>1?'channel':rows.length?'editRow':'addRow')+'" data-val="'+j.id+'|'+(rows.length===1?rows[0].id:p)+'">'+(rows.length?rows.map(r=>status(r,true)).join(''):'<span>—</span>'+ic('Plus',16))+'</button></td>'
 }).join('')+'<td>'+meter(j)+'</td><td>'+iconBtn('more','项目操作','Ellipsis',j.id)+'</td></tr>').join('');
 return '<div class="tablewrap" tabindex="0"><table class="matrix"><thead><tr><th>内容项目 <small>'+js.length+'</small></th>'+heads+'<th>发布进度</th><th aria-label="操作"></th></tr></thead><tbody>'+body+'</tbody></table></div>'+
 '<div class="legend">'+Object.keys(L).filter(s=>s!=='skip').map(s=>'<span>'+status({status:s},false)+'</span>').join('')+'<span>— 未计划</span><small>进度含隐藏平台</small></div>'
}
function rowMatch(r){return (!filters.p||r.p===filters.p)&&(!filters.k||r.k===filters.k)&&(!filters.l||r.l===filters.l)&&(!filters.status||(filters.status==='open'?isOpen(r):r.status===filters.status))}
function pending(js){
 return js.flatMap(tasks).filter(t=>!filters.group||filters.group===t.group).map(t=>({...t,items:t.items.filter(rowMatch)})).filter(t=>t.items.length).map(t=>({...t,r:t.items[0]})).sort((a,b)=>Number(overdue(b.r))-Number(overdue(a.r))||((a.r.at||'z').localeCompare(b.r.at||'z')))
}
function todo(js){
 const ts=pending(js);if(!ts.length)return '';
 return '<div class="taskbar"><b>'+ts.length+' 项待办</b><span>排期到点后仍需核实</span><div class="spacer"></div>'+textBtn('briefAll','复制给 Muse','Copy','quiet')+'</div>'+ts.map(({j,r,items,action,group})=>
 '<article class="row">'+rowName(j)+'<div class="grow"><strong>'+e(action)+'</strong><small>'+e(G[group])+' · '+Lang[r.l]+Kind[r.k]+' · '+uniquePlat(items).map(x=>P[x]).join('、')+(r.at?' · '+fmt(r.at):'')+'</small></div>'+status(r)+textBtn('editRow','处理','','',actId(j,r))+'</article>').join('')
}
function archive(js){
 const items=js.flatMap(j=>j.rows.filter(r=>r.status==='published'&&rowMatch(r)).map(r=>({r,j}))).sort((a,b)=>b.r.at.localeCompare(a.r.at));
 if(!items.length)return '';
 return '<div class="taskbar"><b>'+items.length+' 个已发布版本</b><div class="spacer"></div>'+textBtn('csv','导出 CSV','Download','quiet')+'</div>'+items.map(({j,r})=>'<article class="row">'+rowName(j)+'<div class="grow"><strong>'+e(title(j,r))+'</strong><small>'+logo(r.p)+' · '+Lang[r.l]+Kind[r.k]+' · '+fmt(r.at)+'</small></div>'+(r.url?safeLink(r.url,'查看原文'):textBtn('editRow','补链接','','',actId(j,r)))+iconBtn('editRow','编辑版本','PenLine',actId(j,r))+'</article>').join('')
}
function assetRow(j,a){return '<article class="row asset"><div class="square">'+ic(({字幕:'Captions',录屏:'Video',脚本:'FileText',音乐:'Music',封面:'Image'})[a.kind]||'Paperclip')+'</div><div class="grow"><strong>'+e(a.name)+'</strong><small>'+e(a.kind)+(a.note?' · '+e(a.note):'')+'</small><small>'+(safeLink(a.ref,a.ref)||e(a.ref))+'</small></div>'+textBtn('detail',e(j.title),'','quiet clamp',j.id)+iconBtn('reuse','复用到其他项目','CopyPlus',actId(j,a))+iconBtn('editAsset','编辑素材','PenLine',actId(j,a))+'</article>'}
function assets(js){return js.map(j=>j.assets.map(a=>assetRow(j,a)).join('')).join('')}
function entry(j,r){
 return '<article class="row entry"><div class="dest">'+logo(r.p)+'</div><div class="grow"><strong>'+e(title(j,r))+'</strong><small>'+typed(r.k)+' · '+Lang[r.l]+' · '+fmt(r.at)+' '+safeLink(r.url,'打开链接')+'</small>'+(r.note?'<p>'+e(r.note)+'</p>':'')+'</div>'+status(r)+iconBtn('editRow','编辑发布版本','PenLine',actId(j,r))+'</article>'
}
function detail(j){
 const open=j.rows.filter(isOpen),[n,d]=progress(j);
 const miss=open.filter(x=>!['scheduled','ready'].includes(x.status));
 return '<div class="hero">'+cover(j)+'<div class="grow"><small>'+meta(j)+'</small><h1>'+e(j.title)+'</h1>'+(j.note?'<p>'+e(j.note)+'</p>':'')+'</div>'+meter(j)+'</div>'+
 '<div class="actions">'+textBtn('targets','规划关联版本','CopyPlus','primary',j.id)+textBtn('brief','复制给 Muse','Copy','',j.id)+(local?textBtn('desk','生成平台稿','Clapperboard','',j.id):'')+textBtn('more','更多','Ellipsis','quiet',j.id)+'</div>'+
 '<div class="summaryline">'+(d===n?'所选平台已处理':('还剩 '+uniquePlat(open).length+' 个平台 · '+open.length+' 个版本　'+e(uniquePlat(open).map(x=>P[x]).join('、'))))+'</div>'+
 ['v','a'].map(k=>{
  const rr=j.rows.filter(r=>r.k===k);
  return '<section class="panel detail"><div class="taskbar"><h2>'+typed(k)+'版本</h2><div class="spacer"></div>'+textBtn('addRow','增加'+Kind[k],'Plus','quiet',j.id+'||'+k)+'</div>'+(rr.length?rr.map(r=>entry(j,r)).join(''):'<p class="muted">没有安排'+Kind[k]+'，可以保持独立发布</p>')+'</section>'}).join('')+
 '<section class="panel detail"><div class="taskbar"><h2>复用素材</h2><div class="spacer"></div>'+textBtn('editAsset','添加素材','Plus','quiet',j.id+'|')+'</div>'+(j.assets.length?j.assets.map(a=>assetRow(j,a)).join(''):'<p class="muted">保存封面、脚本、字幕和录屏的链接或路径</p>')+'</section>'
}

const selField=(s,k,o,v)=>'<label>'+s+pick(k,o,v,s)+'</label>';
function allSeries(){return {'':'无系列',...Object.fromEntries(data.series.map(s=>[s,s]))}}
const artPicker=n=>'<div class="artpicker">'+Array.from({length:10},(_,i)=>'<label><input name="art" type="radio" value="'+i+'" '+(i===n?'checked':'')+'><img alt="封面 '+(i+1)+'" src="'+Art.cover(i)+'"></label>').join('')+'</div>';
function info(r){
 return '<div class="duo">'+selField('内容类型','k',Kind,r.k)+selField('语言版本','l',Lang,r.l)+selField('发布平台','p',P,r.p)+selField('发布状态','status',L,r.status)+'</div><div class="timing">'+field('发布时间或排期','at',r.at.slice(0,10),'','type="date"')+field('时间（选填）','time',r.at.slice(11),'','type="time"')+'</div>'+field('对应文章或视频链接','url',r.url,'https://','type="url" maxlength="3000"')
}
function times(x){if(x.time&&!x.at)throw Error('请先选择日期');return x.at+(x.time?'T'+x.time:'')}
function projectDialog(j){
 const isNew=!j,r=make('bili','v','zh','published');
 popup(isNew?'记录内容':'编辑项目',field('项目标题','title',j?.title||'','这次做了什么？','required maxlength="200"')+
 selField('内容系列','series',allSeries(),j?.series||filters.series||'')+
 (isNew?info(r):'')+'<details '+(isNew?'':'open')+'><summary>封面与创作笔记</summary>'+artPicker(j?.art??data.projects.length%10)+area('项目笔记','note',j?.note,'复用思路、关联资料或需要补的镜头')+'</details>',footer(isNew?'保存并选择去向':'保存修改'));
 if(isNew)$('[name=k]').onchange=ev=>{$('[name=p]').value=ev.target.value==='a'?'blog':$('[name=l]').value==='zh'?'bili':'yt'};
 if(isNew)$('[name=l]').onchange=ev=>{if($('[name=k]').value==='v')$('[name=p]').value=ev.target.value==='zh'?'bili':'yt'};
 submit(async(x,d)=>{
  const m=j?d.projects.find(a=>a.id===j.id):{id:uid(),assets:[],rows:[]};
  Object.assign(m,{title:x.title.trim(),series:x.series,art:+x.art,note:x.note.trim()});
  if(isNew){
   m.rows.push(make(x.p,x.k,x.l,x.status,{at:times(x),url:x.url.trim()}));
   d.projects.unshift(m);filters={}
  }
  if(await write(d)&&isNew){go('detail',m.id);targets(m)}
 })
}
function rowDialog(j,r,p,k=''){
 const init=r||make(p||((k||j.rows[0].k)==='v'?'yt':'blog'),k||j.rows[0].k,['yt','bs','x','reddit','itch','ko'].includes(p||((k||j.rows[0].k)==='v'?'yt':'blog'))?'en':'zh');
 popup(r?'编辑发布版本':'添加发布版本','<p class="crumb">'+e(j.title)+'</p>'+field('平台标题（不填则沿用项目标题）','title',init.title,j.title,'maxlength="300"')+info(init)+area('下一步或平台文案','note',init.note,'例如，英文字幕已校对，还差封面')+'<p class="muted">这里仅记录进度，不会向平台发送内容</p>',
 footer('保存版本',r&&j.rows.length>1?textBtn('removeRow','删除版本','','danger',actId(j,r)):''));
 const s=$('[name=status]');
 s.onchange=()=>{if(s.value==='published'&&!$('[name=at]').value){$('[name=at]').value=now().slice(0,10);$('[name=time]').value=now().slice(11)}};
 if(!r)$('[name=p]').onchange=ev=>{$('[name=l]').value=['yt','bs','x','reddit','itch','ko'].includes(ev.target.value)?'en':'zh'};
 submit(async(x,d)=>{
  const m=d.projects.find(v=>v.id===j.id),n={...init,...x,url:x.url.trim(),at:times(x)};delete n.time;
  if(m.rows.some(a=>key(a)===key(n)&&a.id!==n.id))throw Error('这个平台已有同语言、同类型的版本，请直接编辑原记录');
  if(r&&key(r)!==key(n)){delete n.job;delete n.channel}
  if(r)m.rows[m.rows.findIndex(a=>a.id===r.id)]=n;else m.rows.push(n);
  await write(d,'已更新分发进度')
 })
}
const checks=(map,selected,name)=>'<div class="checks">'+Object.entries(map).map(([p,x])=>'<label><input type="checkbox" name="'+name+'" value="'+p+'" '+(selected.includes(p)?'checked':'')+'>'+logo(p)+'</label>').join('')+'</div>';
function targets(j){
 const src=j.rows[0],k=src.k,l=src.l,other=k==='v'?'a':'v';
 const choices=[[k==='v'?'补英文视频':'补英文文章',make(k==='v'?'yt':'blog',k,'en')],[k==='v'?'整理成配套文章':'做一支配套视频',make(other==='a'?'blog':l==='en'?'yt':'bili',other,l)]].filter(([a,r])=>!j.rows.some(x=>key(x)===key(r)));
 const base=Lang[l]+Kind[k];
 popup('这条内容还可以去哪？','<div class="mini">'+cover(j)+'<div><b>'+e(j.title)+'</b><small>'+P[src.p]+' · '+base+'</small></div></div>'+
 (choices.length?'<h3>想补哪些版本？</h3>'+choices.map(([a,r],i)=>'<label class="choice"><input name="variant" type="checkbox" value="'+i+'"><b>'+a+'</b><span>'+P[r.p]+' · '+Lang[r.l]+'</span></label>').join(''):'')+
 '<h3>同步同一份内容</h3><div class="duo">'+selField('类型','k',Kind,k)+selField('语言','l',Lang,l)+'</div><div id="chans"></div><small>已记录的组合自动隐藏。未选的平台不计入待办</small>',
 '<span id="addcount"></span><span class="spacer"></span>'+textBtn('close','先保持现状')+'<button type="submit" class="btn primary">加入待办</button>');
 const selected=new Map();
 function additions(){
  const items=$$('[name=variant]:checked').map(a=>choices[+a.value][1]).concat([...selected.values()]);
  return [...new Map(items.map(x=>[key(x),x])).values()]
 }
 function showCount(){const n=additions().length;$('#addcount').textContent='新目标 '+n+' 个';$('#editform button[type=submit]').disabled=!n}
 function show(){
  const k=$('[name=k]').value,l=$('[name=l]').value;
  const ps=Object.entries(P).filter(([p])=>!j.rows.some(r=>key(r)===key({p,k,l})));
  $('#chans').innerHTML=checks(Object.fromEntries(ps),[...selected.values()].filter(r=>r.k===k&&r.l===l).map(r=>r.p),'chans');
  showCount()
 }
 show();$('#editform').onchange=ev=>{
  const x=ev.target;if(x.tagName==='SELECT')return show();
  if(x.name==='chans'){let r=make(x.value,$('[name=k]').value,$('[name=l]').value);if(x.checked)selected.set(key(r),r);else selected.delete(key(r))}
  showCount()
 };
 submit(async(x,d)=>{const rows=additions();if(!rows.length)return;d.projects.find(a=>a.id===j.id).rows.push(...rows);await write(d,'已添加 '+rows.length+' 个发布目标')})
}
function columns(){
 popup('选择矩阵平台列','<p class="expl">勾选常用平台。隐藏列保留原记录，仍计入项目的完整进度</p><div class="actions">'+textBtn('allCols','全部 15 个')+textBtn('commonCols','常用 6 个')+'</div>'+checks(P,data.pins,'cols'),footer('应用'));
 submit(async(x,d)=>{d.pins=$$('[name=cols]:checked').map(a=>a.value);delete filters.p;await write(d)})
}
function assetDialog(j,a){
 const types=['录屏','字幕','封面','文案','脚本','音乐','链接','其他'];
 popup(a?'编辑素材':'添加复用素材',field('素材名称','name',a?.name,'例如，英文字卡、片头音效','required maxlength="240"')+selField('类别','kind',Object.fromEntries(types.map(t=>[t,t])),a?.kind||'录屏')+field('本机路径或网址','ref',a?.ref,'只记引用，不会上传文件')+area('复用备注','note',a?.note,'适用片段、授权范围、还需改动的地方'),footer('保存素材',a?textBtn('removeAsset','移除引用','','danger',actId(j,a)):''));
 submit(async(x,d)=>{const list=d.projects.find(t=>t.id===j.id).assets;if(a)Object.assign(list.find(t=>t.id===a.id),x);else list.push({id:uid(),...x});await write(d)})
}
function addSeries(){
 popup('添加内容系列',field('系列名','name','','例如，像素画手记','required maxlength="35"'),footer('添加'),'small');
 submit(async(x,d)=>{d.series.push(x.name.trim());await write(d)})
}
function more(j){
 const btns=[['detail','项目详情','PanelsTopLeft'],['join','关联已有项目','Link2'],['targets','规划关联版本','CopyPlus'],['editProject','编辑项目','PenLine'],['editAsset','添加素材','Paperclip'],['brief','复制给 Muse','Copy'],['deleteProject','删除项目','Trash2']];
 popup(j.title,'<div class="options">'+btns.map(([a,b,c])=>textBtn(a,b,c,a==='deleteProject'?'danger':'',j.id)).join('')+'</div>','','small')
}
function instructions(message){
 popup('交给 Muse 的任务单','<p class="expl">只带标题、平台、语言和已发布链接，不带本机路径或笔记。复制前请核对内容</p>'+area('任务单','brief',message,'',11),footer('复制任务单'));
 submit(async(x)=>{try{await navigator.clipboard.writeText(x.brief);mod.close();notice('已复制，没有发送给任何人')}catch{$('[name=brief]').select();throw Error('已选中文本，请手动复制')}})
}
function download(name,text,mime='application/json'){
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type:mime}));a.download=name;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}
function backup(){download('Sayori-Matrix-'+now().replace(/[:T]/g,'-')+'.json',JSON.stringify(data,null,2))}
function csv(){
 let rows=[['项目','系列','平台标题','类型','语言','平台','状态','日期时间','链接']];
 for(const j of data.projects.filter(j=>matches(j,filters)))for(const r of j.rows)if((activeTab!=='archive'||r.status==='published')&&rowMatch(r))rows.push([j.title,j.series,title(j,r),Kind[r.k],Lang[r.l],P[r.p],L[r.status],r.at,r.url]);
 const quote=v=>'"'+(/^[\s\x00-\x1f]*[=+@＝＋＠－-]/.test(v)?"'":'')+v.replaceAll('"','""')+'"';
 download('Sayori-Matrix.csv','\uFEFF'+rows.map(r=>r.map(quote).join(',')).join('\r\n'),'text/csv')
}
function calendar(){
 const ts=pending(data.projects.filter(j=>matches(j,filters))).flatMap(t=>t.items.map(r=>({j:t.j,r}))).filter(t=>t.r.status==='scheduled'&&!overdue(t.r));
 if(!ts.length){notice('请先在版本中选择「已排期」并填写未来时间，再导出日历',true);return}
 const stamp=t=>t.toISOString().replace(/[-:]/g,'').replace(/\.\d+Z$/,'Z');
 const esc=v=>v.replace(/\\/g,'\\\\').replace(/\n/g,'\\n').replace(/\r/g,'').replace(/[,;]/g,x=>'\\'+x);
 const lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Sayori//Matrix//ZH','CALSCALE:GREGORIAN'];
 for(const {j,r} of ts){const summary=esc('核实 '+P[r.p]+' · '+Lang[r.l]+Kind[r.k]+' · '+j.title);
  lines.push('BEGIN:VEVENT','UID:'+r.id+'@sayori.matrix','DTSTAMP:'+stamp(new Date()),'DTSTART:'+stamp(new Date(r.at)),'DURATION:PT15M','SUMMARY:'+summary,'BEGIN:VALARM','TRIGGER:-PT10M','ACTION:DISPLAY','DESCRIPTION:'+summary,'END:VALARM','END:VEVENT')}
 lines.push('END:VCALENDAR','');
 download('Sayori-Calendar.ics',lines.map(s=>s.match(/.{1,18}/gu)?.join('\r\n ')||'').join('\r\n'),'text/calendar')
}
function dataMenu(){
 popup('数据与备份','<p class="expl">'+(local?'本机模式。项目写入 data/matrix.json，片场手记的数据另行保留。':'记录只保存在当前浏览器，清理缓存或换设备前请备份。')+' 预览与本机通过 JSON 手动交接，均不会自动投稿。</p>'+
 (data.samples?'<div class="sampleinfo">正在使用示例。预填内容展示操作方法，状态与日期仅供试用，不代表实时发布记录。清理示例会保留你新建的项目。</div>':'')+
 '<div class="options">'+textBtn('export','导出完整备份 · JSON','Download')+textBtn('import','从另一端导入 · JSON','Upload')+textBtn('csv','导出当前筛选 · CSV','FileText')+
 (data.samples?textBtn('removeExamples','移除示例项目','Trash2','danger'):textBtn('addExamples','载入演示项目','Layers'))+'</div><p class="muted">备份含标题、素材路径、链接和笔记。导入前会显示清单，可合并或整份替换。时间以当前设备的本地时间为准。</p>','','small')
}
$('#importer').onchange=async ev=>{
 const f=ev.target.files[0];ev.target.value='';if(!f)return;
 try{
   if(f.size>6000000)throw Error('请导入小于 6 MB 的 JSON');
   const d=Matrix.check(JSON.parse(await f.text())),dups=d.projects.filter(j=>project(j.id));
   pendingImport=d;
   popup('导入分发矩阵','<p class="expl">文件中有 '+d.projects.length+' 个项目、'+d.projects.flatMap(j=>j.rows).length+' 个发布版本，'+dups.length+' 个项目与本机标识相同。合并时同标识保留本机版本。整份替换将覆盖本机矩阵，建议先备份。</p><div class="options">'+textBtn('export','先备份当前矩阵','Download')+textBtn('merge','仅合并新增项目','CopyPlus')+textBtn('replace','整份替换','RotateCcw','danger')+'</div>','','small')
 }catch(ex){notice(ex.message,true)}
};
async function studioIn(){
 const st=await api('/api/state');
 const ids=boundIds(),jobs=st.jobs.filter(x=>!ids.has(x.id));
 if(!jobs.length)throw Error('暂时没有新素材，请先将视频或源稿放进片场手记');
 popup('从片场手记导入','<p class="expl">从本机素材和已登记链接建立项目，不复制视频或私人笔记。未经明确确认的稿件会保留为制作中，私享上传不会当成公开发布。</p>'+
 selField('选择素材','job',Object.fromEntries(jobs.map(x=>[x.id,(x.media?'视频 · ':'源稿 · ')+x.title])),jobs[0].id)+selField('原始语言','l',Lang,'zh')+selField('内容系列','series',allSeries(),''),footer('导入并选择去向'));
 submit(async(x,d)=>{
   const doc=await api('/job/'+x.job);
   const rows=[];
   for(const [platform,draft] of Object.entries(doc.drafts)){
     const p=platform==='bilibili'?'bili':platform==='youtube'||platform==='shorts'?'yt':Object.keys(Matrix.routes).find(p=>Matrix.routes[p]===platform);
     if(!p)continue;
     const k=['bilibili_video','youtube_video','shorts'].includes(platform)?'v':['blog','indienova','bilibili','youtube','github'].includes(platform)?'a':doc.asset?'v':'a';
     const l=['yt','x','bs','gh','reddit','itch','ko'].includes(p)?'en':x.l;
     const seen=st.history.find(t=>t.job===doc.id&&t.platform===platform&&t.status==='manual'&&urlOk(t.receipt.url));
     const row=make(p,k,l,seen?'published':'wip',{url:seen?seen.receipt.url:'',title:(draft.title||'').slice(0,300),job:doc.id,channel:platform});
     if(!rows.some(r=>key(r)===key(row)))rows.push(row)
   }
   if(!rows.length){
     const r=make(doc.asset?(x.l==='en'?'yt':'bili'):'blog',doc.asset?'v':'a',x.l,'wip');
     rows.push({...r,job:doc.id,channel:Matrix.route(r)})
   }
   rows.sort((a,b)=>Number(b.l===x.l)-Number(a.l===x.l));
   const m={id:uid(),studio:doc.id,title:doc.title.slice(0,200),series:x.series,art:d.projects.length%10,rows,assets:[],note:''};
   if(doc.asset)m.assets.push({id:uid(),name:doc.asset.file,kind:'录屏',ref:doc.asset.file,note:'片场手记收件箱'});
   d.projects.unshift(m);
   if(await write(d,'已导入，语言由平台预选，请逐项核对')){go('detail',m.id);targets(m)}
 })
}
// Only a manually recorded, uniquely linked URL can be suggested. No polling of platforms.
let receipts=[],unlinkedCount=0,checking=false;
const boundIds=()=>new Set(data.projects.flatMap(j=>[j.studio,...j.rows.map(r=>r.job)]).filter(Boolean));
async function checkInbox(){
 if(!local||!data||document.hidden||checking||failSave)return;
 checking=true;
 try{
   const st=await api('/api/matrixinbox'),ids=boundIds();
   receipts=Matrix.candidates(data,st.history);
   unlinkedCount=st.jobs.filter(id=>!ids.has(id)).length;
   if(!mod.open)sidebar()
 }catch{if(!document.hidden)notice('片场连接已断开，请确认本机程序仍在运行',true)}
 finally{checking=false}
}
function reviewLinks(){
 const items=receipts;
 if(!items.length)return;
 popup('核对片场链接','<p class="expl">只显示你已在片场手动登记、且能唯一匹配的链接。勾选后会在本机改成已发布，原定时间清空，实际发布时间可稍后补填。</p>'+
 items.map(({j,r,url},i)=>'<label class="choice"><input type="checkbox" name="accept" value="'+i+'"><b>'+e(j.title)+' · '+P[r.p]+' · '+Lang[r.l]+Kind[r.k]+'</b><span>'+safeLink(url,'核对链接')+'</span></label>').join(''),footer('回填已选链接'));
 submit(async(x,d)=>{
   const selected=$$('[name=accept]:checked');
   if(!selected.length)throw Error('请先勾选要回填的记录');
   for(const el of selected){
     const {j,r,url}=items[+el.value],row=byId(d.projects.find(a=>a.id===j.id),r.id);
     if(!row||!isOpen(row)||row.url||row.job!==r.job||key(row)!==key(r))throw Error('项目已变化，请重新核对');
     Object.assign(row,{url,status:'published',at:''})
   }
   await write(d,'已回填 '+selected.length+' 条记录，无外部操作')
 })
}
async function deskBridge(j){
 const src=j.rows[0],arr=j.rows.filter(x=>isOpen(x)&&Matrix.route(x));
 const linked=[...new Set(j.rows.map(r=>r.job).filter(Boolean))];
 if(!arr.length&&!linked.length)throw Error('暂无可生成草稿的目标，Steam 请用「复制给 Muse」准备提纲');
 const existing=linked.map(id=>'<a class="btn" href="/studio#'+e(id)+'">'+ic('Clapperboard')+' 继续编辑 · '+e([...new Set(j.rows.filter(r=>r.job===id).map(r=>P[r.p]))].join('、'))+'</a>').join('');
 const channels=[...new Set(arr.map(Matrix.route))];
 const shared=channels.length!==arr.length;
 popup('交给片场手记',(linked.length?'<div class="options">'+existing+'</div>':'')+
 (arr.length?'<p class="expl">填写一句真实的操作或结果。离线稿保留原文，英文可再用模型改写。新建会关联下列目标，已有源稿仍留在片场。'+(shared?'同一渠道有多个版本时共用底稿，请手动回填链接。':'')+'</p>'+
 field('标题','title',title(j,src),'','required')+area('可供发布的事实','fact','','不带入私人笔记',4)+'<div class="wraptags">'+arr.map(r=>logo(r.p)).join('')+'</div>':''),
 arr.length?footer('新建独立草稿'):'');
 if(!arr.length)return;
 let sending=false;
 submit(async(x,d)=>{
   if(sending)return;
   if(!x.fact.trim())throw Error('请补一句事实，或回到片场继续已有稿件');
   const source={id:'matrix-'+j.id,title:x.title,...(src.l==='en'?{factEN:x.fact,titleEN:x.title}:{fact:x.fact})};
   if(src.url.startsWith('https:')&&src.status==='published')source[src.l==='zh'?'cn':'url']=src.url;
   sending=true;
   try{
     const doc=await api('/api/matrixdraft',{source,targets:channels});
     const m=d.projects.find(q=>q.id===j.id);
     for(const r of arr){
       const row=byId(m,r.id);
       row.job=doc.id;row.channel=Matrix.route(row);
       if(row.status==='plan')row.status='wip'
     }
     if(await write(d,'已保存本机源稿'))location.href='/studio#'+doc.id
   }finally{sending=false}
 })
}

async function act(a,v=''){
 const [id,rid,k]=v.split('|'),j=project(id),r=j&&byId(j,rid),asset=j?.assets.find(t=>t.id===rid);
 switch(a){
  case 'menu':document.body.classList.toggle('menu');break;
  case 'tab':go(v);break;
  case 'back':go(lastView,'',previousFilters);break;
  case 'series':go('matrix','',{series:data.series[+v]});break;
  case 'detail':if(activeTab!=='detail'||activeId!==id)go('detail',id);else mod.close();break;
  case 'focus':go('todo','',{group:v,series:filters.series||''});break;
  case 'clear':filters={};render();break;
  case 'close':mod.close();break;
  case 'new':projectDialog();break;
  case 'editProject':projectDialog(j);break;
  case 'addRow':rowDialog(j,null,rid,k);break;
  case 'editRow':rowDialog(j,r);break;
  case 'channel':popup(P[rid]+' · '+j.title,j.rows.filter(x=>x.p===rid).map(x=>entry(j,x)).join(''),textBtn('addRow','增加版本','Plus','',v));break;
  case 'targets':targets(j);break;
  case 'addSeries':addSeries();break;
  case 'editAsset':assetDialog(j,asset);break;
  case 'reuse':{
   const other=data.projects.filter(t=>t.id!==id);
   if(!other.length)throw Error('先新建一个要复用素材的项目');
   popup('复用素材',selField('复制「'+e(asset.name)+'」的引用到','target',Object.fromEntries(other.map(t=>[t.id,t.title])),other[0].id),footer('复制引用'),'small');
   submit(async(x,d)=>{const dest=d.projects.find(t=>t.id===x.target);dest.assets.push({...asset,id:uid()});await write(d,'已复制引用，原始文件不变')});break
  }
  case 'removeAsset':confirmBox('移除素材引用','只删除当前项目中的引用，原文件不变。','移除',(_,d)=>{const x=d.projects.find(t=>t.id===id);x.assets=x.assets.filter(t=>t.id!==rid);return write(d)});break;
  case 'removeRow':confirmBox('删除发布记录','本机将不再跟踪这个版本，平台上的内容不会改变。','删除',(_,d)=>{const x=d.projects.find(t=>t.id===id);x.rows=x.rows.filter(t=>t.id!==rid);return write(d)});break;
  case 'deleteProject':confirmBox('删除项目','将移除《'+j.title+'》的全部版本和素材引用，平台上的内容不变。','确认删除',(_,d)=>{d.projects=d.projects.filter(t=>t.id!==id);return write(d,'项目已删除')});break;
  case 'join':{
   const others=data.projects.filter(q=>q.id!==id&&!!q.sample===!!j.sample&&!q.rows.some(r=>j.rows.some(x=>key(x)===key(r))));
   if(!others.length)throw Error('没有可关联项目。请检查是否与其他项目的同平台、同语言、同类型版本重复');
   popup('关联已有项目','<p class="expl">将所选项目的版本、原题、链接与素材移入《'+e(j.title)+'》，合为一个项目。重复版本和不同示例模式的项目已隐藏。可先备份。</p>'+selField('选择要关联的文章或视频','other',Object.fromEntries(others.map(q=>[q.id,q.title])),others[0].id),footer('确认合并',textBtn('export','备份','Download')));
   submit(async(x,d)=>{
    const m=d.projects.find(t=>t.id===id),o=d.projects.find(t=>t.id===x.other);
    m.rows.push(...o.rows.map(r=>({...r,title:r.title||o.title})));m.assets.push(...o.assets);
    m.note=[m.note,'关联自《'+o.title+'》'+(o.series?' · '+o.series:''),o.note].filter(Boolean).join('\n');
    d.projects=d.projects.filter(t=>t!==o);if(await write(d,'关联完成'))go('detail',m.id)
   });break
  }
  case 'more':more(j);break;
  case 'data':dataMenu();break;
  case 'columns':columns();break;
  case 'commonCols':case 'allCols':$$('[name=cols]').forEach(n=>n.checked=a==='allCols'||blank().pins.includes(n.value));break;
  case 'brief':if(!j.rows.some(isOpen))throw Error('这个项目暂无待补版本');instructions(brief(j,j.rows));break;
  case 'briefAll':{
   const js=data.projects.filter(x=>matches(x,filters)),ts=pending(js);
   instructions(js.map(x=>{const rr=ts.filter(t=>t.j.id===x.id).flatMap(t=>t.items);return rr.length?brief(x,rr):''}).filter(Boolean).join('\n\n'));break
  }
  case 'ics':calendar();break;
  case 'csv':csv();break;
  case 'export':backup();break;
  case 'import':$('#importer').click();break;
  case 'removeExamples':confirmBox('开始使用自己的矩阵','删除所有标记为示例的项目，包括你对示例的修改。新建项目会保留。','移除示例',(_,d)=>{d.projects=d.projects.filter(x=>!x.sample);d.samples=false;filters={};return write(d,'已切换到个人数据')});break;
  case 'addExamples':{
   const sample=examples(),d=structuredClone(data);d.series=[...new Set([...d.series,...sample.series])];d.projects.push(...sample.projects);d.samples=true;await write(d);break
  }
  case 'replace':confirmBox('替换矩阵','确认用这份备份替换当前全部项目、版本和素材引用？','确认替换',async()=>{if(await write(pendingImport))go('matrix')});break;
  case 'merge':{
   const d=structuredClone(data);d.projects.push(...pendingImport.projects.filter(x=>!project(x.id)));d.series=[...new Set(d.series.concat(pendingImport.series))];d.samples||=pendingImport.samples;if(await write(d))go('matrix');break
  }
  case 'reviewLinks':if(local)reviewLinks();break;
  case 'studioIn':if(local)await studioIn();break;
  case 'desk':if(local)await deskBridge(j);break
 }
}
document.addEventListener('click',ev=>{
 const b=ev.target.closest('[data-do]');if(!b||busy)return;
 act(b.dataset.do,b.dataset.val).catch(err=>notice(err.message,true))
});
document.addEventListener('input',ev=>{if(ev.target.id==='q'){filters.q=ev.target.value;showList()}});
document.addEventListener('change',ev=>{const f=ev.target.dataset.filter;if(f){filters[f]=ev.target.value;showList()}});
mod.addEventListener('close',()=>{pendingImport=null});
document.addEventListener('keydown',ev=>{if(ev.key==='Escape')document.body.classList.remove('menu')});
setInterval(()=>{if(!mod.open&&data&&activeTab!=='detail'&&!document.hidden)showList()},60000);
if(local){setInterval(checkInbox,30000);window.addEventListener('focus',checkInbox)}
init();

