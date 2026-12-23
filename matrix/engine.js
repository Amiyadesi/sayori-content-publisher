'use strict';
// The same data model is used in a standalone HTML file, in Sites and in the desktop app.
const Matrix=(()=>{
 const platforms={bili:'B站',yt:'YouTube',blog:'博客',xhs:'小红书',x:'X',bs:'Bluesky',discord:'Discord',reddit:'Reddit',hey:'小黑盒',indie:'indienova',itch:'itch.io',gh:'GitHub',steam:'Steam',ko:'Ko-fi',afd:'爱发电'};
 const labels={plan:'待制作',wip:'制作中',ready:'待发布',scheduled:'已排期',published:'已发布',skip:'已跳过'};
 const routes={bili:'bilibili_video',yt:'youtube_video',blog:'blog',xhs:'xiaohongshu',x:'x',bs:'bluesky',discord:'discord',reddit:'reddit',hey:'xiaoheihe',indie:'indienova',itch:'itchio',gh:'github',ko:'kofi',afd:'afdian'};
 const type={v:'视频',a:'文章'}, lang={zh:'中文',en:'英文'};
 const groups={translate:'视频英化',pair:'图文互转',sync:'平台同步',other:'创作中'};
 const id=()=>[...crypto.getRandomValues(new Uint8Array(10))].map(n=>n.toString(16).padStart(2,'0')).join('');
 const isOpen=x=>!['published','skip'].includes(x.status);
 const make=(p,k='v',l='zh',status='plan',more={})=>({id:id(),p,k,l,status,url:'',at:'',title:'',note:'',...more});
 const blank=()=>({format:'sayori.matrix.1',projects:[],series:['独立游戏','开发手记','AI 与工具','个人创作'],pins:['bili','yt','blog','xhs','x','bs'],samples:false});
 const key=r=>[r.p,r.k,r.l].join('.');
 const urlOk=x=>{try{const u=new URL(x);return ['http:','https:'].includes(u.protocol)&&!!u.hostname&&!u.password&&!u.username&&!/\s/.test(x)}catch{return false}};
 function check(data){
   const fail=msg=>{throw Error(msg)},ids=new Set();
   const str=(s,len=600)=>typeof s==='string'&&s.length<=len;
   const uid=s=>{if(!str(s,60)||!/^[a-zA-Z0-9_-]+$/.test(s)||ids.has(s))fail('记录标识重复或不合法');ids.add(s)};
   const unique=a=>new Set(a).size===a.length;
   if(!data||data.format!=='sayori.matrix.1'||!Array.isArray(data.projects)||!Array.isArray(data.series)||!Array.isArray(data.pins)||typeof data.samples!=='boolean'||data.projects.length>5000)fail('请选择从分发矩阵导出的 JSON');
   if(!data.pins.length||!unique(data.pins)||!data.pins.every(x=>typeof x==='string'&&Object.hasOwn(platforms,x)))fail('至少保留一个可见平台');
   if(!unique(data.series)||!data.series.every(s=>str(s,35)&&s.trim()))fail('系列名称重复或过长');
   for(const j of data.projects){
     uid(j.id);
     if(!str(j.title,200)||!j.title.trim()||!str(j.series,35)||(j.series&&!data.series.includes(j.series))||!str(j.note,12000)||!Number.isInteger(j.art)||j.art<0||j.art>9||!Array.isArray(j.rows)||!j.rows.length||!Array.isArray(j.assets)||!unique(j.rows.map(key)))fail('请检查项目名、系列与重复的发布目标');
     if((j.studio!==undefined&&!/^[a-f0-9]{20}$/.test(j.studio))||(j.sample!==undefined&&typeof j.sample!=='boolean'))fail('示例标记无效');
     for(const r of j.rows){
       uid(r.id);
       if((r.job!==undefined&&(typeof r.job!=='string'||!/^[a-f0-9]{20}$/.test(r.job)))||(r.channel!==undefined&&!str(r.channel,40)))fail('片场关联标识无效');
       if(![r.p,r.k,r.l,r.status].every(x=>str(x))||!Object.hasOwn(platforms,r.p)||!Object.hasOwn(type,r.k)||!Object.hasOwn(lang,r.l)||!Object.hasOwn(labels,r.status)||!str(r.note,12000)||!str(r.title,300)||!str(r.url,3000)||!str(r.at,20)||(r.url&&!urlOk(r.url)))fail('请核对语言、状态和网址，链接须为 http 或 https');
       if(r.at&&(!/^\d{4}-\d\d-\d\d(T\d\d:\d\d)?$/.test(r.at)||!Number.isFinite(Date.parse(r.at))))fail('请核对时间');
       if(r.status==='scheduled'&&!r.at.includes('T'))fail('排期需要具体时间');
     }
     for(const a of j.assets){uid(a.id);if(!str(a.name,240)||!a.name.trim()||!str(a.kind,30)||!str(a.ref,3000)||!str(a.note,1500))fail('请核对素材名称、路径及备注')}
   }
   if(new TextEncoder().encode(JSON.stringify(data)).length>5000000)fail('此备份超过 5 MB，请只存素材引用');
   return data;
 }
 const progress=j=>{const active=j.rows.filter(r=>r.status!=='skip'),done=active.filter(r=>r.status==='published').length;return [done,active.length]};
 const uniquePlat=rows=>[...new Set(rows.map(r=>r.p))];
 function tasks(j){
   const open=j.rows.filter(isOpen),used=new Set(),out=[];
   const before=j.rows.filter(r=>r.status!=='skip'),has=(k,l)=>before.some(r=>r.k===k&&(!l||l===r.l)&&r.status==='published');
   for(const r of open){
     if(used.has(r.id))continue;
     let group='sync',action='同步到'+platforms[r.p],items=[r];
     if(r.status==='scheduled'){action='核对排期 · '+platforms[r.p]}
     else if(r.status==='ready'){action='确认发布 · '+platforms[r.p]}
     else if(!before.some(x=>x.k===r.k&&x.l===r.l&&['published','ready','scheduled'].includes(x.status))){
       if(r.k==='v'&&r.l==='en'&&before.some(x=>x.k==='v'&&x.l==='zh')){group='translate';action='补英文视频'}
       else if(!has(r.k)&&before.some(x=>x.k!==r.k)&&(r.k!==j.rows[0].k||has(r.k==='a'?'v':'a'))){group='pair';action=r.k==='v'?'文章配套视频':'视频整理成文章'}
       else if(!has(r.k)){group='other';action='制作'+lang[r.l]+type[r.k]}
       else {group='other';action='补'+lang[r.l]+type[r.k]}
       if(group!=='sync')items=open.filter(x=>x.k===r.k&&x.l===r.l&&!['ready','scheduled'].includes(x.status));
     }
     items.forEach(x=>used.add(x.id));out.push({group,j,r,items,action});
   }return out;
 }
 const overdue=r=>r.status==='scheduled'&&new Date(r.at).getTime()<=Date.now();
 function matches(j,f){
   const kw=(f.q||'').trim().toLowerCase();
   if(f.series&&j.series!==f.series)return false;
   if(f.group&&!tasks(j).some(t=>t.group===f.group))return false;
   if(kw&&![j.title,j.series,j.note,...j.assets.flatMap(a=>[a.name,a.note,a.ref]),...j.rows.flatMap(r=>[r.title,r.note,r.url,platforms[r.p]])].join(' ').toLowerCase().includes(kw))return false;
   return j.rows.some(r=>(!f.p||r.p===f.p)&&(!f.k||r.k===f.k)&&(!f.l||r.l===f.l)&&(!f.status||(f.status==='open'?isOpen(r):r.status===f.status)));
 }
 function brief(j,rows){
   const src=j.rows.filter(x=>x.status==='published');
   return ['请帮我准备《'+j.title+'》的分发草稿。','只整理下面列出的版本，先交我审核。不要发送、上传、改动账号、申请权限或写入平台草稿。','',...src.map(r=>'已有 · '+platforms[r.p]+' / '+lang[r.l]+type[r.k]+' / '+(r.title||j.title)+' '+r.url),'',...rows.filter(isOpen).map(r=>'待做 · '+platforms[r.p]+' / '+lang[r.l]+type[r.k]+' / '+(r.title||j.title)+' / '+labels[r.status]+(r.at?' / '+r.at:'')),'','英文版先核对人名、术语和字幕时间轴。配套文章保留操作步骤和取舍，视频先给实机画面。不同平台分别写，遇到不明事实标记待核实。Reddit 只给符合版规的讨论提纲。最后列出仍缺的素材或链接。'].join('\n');
 }
 const route=r=>r.p==='bili'&&r.k==='a'?'bilibili':r.p==='yt'&&r.k==='a'?'youtube':routes[r.p];
 function candidates(data,history){
   const linked=data.projects.flatMap(j=>j.rows.filter(r=>r.job&&r.channel).map(r=>({j,r})));
   const out=[];
   for(const t of history){
     if(t.status!=='manual'||!urlOk(t.receipt?.url)||!t.receipt.url.startsWith('https:'))continue;
     const rows=linked.filter(({r})=>r.job===t.job&&r.channel===t.platform);
     if(rows.length!==1)continue;
     const [{j,r}]=rows;
     if(!isOpen(r)||r.url||!(route(r)===r.channel||r.channel==='shorts'&&r.p==='yt'&&r.k==='v'))continue;
     out.push({j,r,url:t.receipt.url})
   }
   return out
 }
 return {route,candidates,platforms,labels,groups,lang,type,routes,id,make,blank,key,check,tasks,isOpen,progress,matches,overdue,urlOk,uniquePlat,brief};
})();
if(typeof module!=='undefined')module.exports=Matrix;
