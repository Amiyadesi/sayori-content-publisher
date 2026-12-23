'use strict';
const $=id=>document.getElementById(id),all=s=>[...document.querySelectorAll(s)];
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const nameOf=p=>state.targets[p]||p;
const token=document.querySelector('meta[name=desk]').content;
let state,bank=[],job=null,current='',dirty=false,working=false,review=null,mark=null,tab='edit',timer;
const option=(v,t)=>'<option value="'+esc(v)+'">'+esc(t)+'</option>';
const link=(u,t)=>/^https:\/\/[^/]/i.test(u||'')?'<a rel="noreferrer" target="_blank" href="'+esc(u)+'">'+esc(t)+'</a>':esc(t);
const selected=id=>all('#'+id+' input:checked').map(n=>n.value);
const checked=()=>[...selected('quick'),...selected('more')];
const targetButtons=(ids,sel)=>ids.map(p=>'<label><input type="checkbox" value="'+esc(p)+'" '+(sel.includes(p)?'checked':'')+'>'+esc(nameOf(p))+'</label>').join('');
const routes={bilibili_video:'https://member.bilibili.com/platform/upload/video/frame',bilibili:'https://t.bilibili.com/',youtube_video:'https://studio.youtube.com/',shorts:'https://studio.youtube.com/',youtube:'https://studio.youtube.com/',xiaohongshu:'https://creator.xiaohongshu.com/',itchio:'https://itch.io/dashboard',indienova:'https://indienova.com/',github:'https://github.com/',x:'https://x.com/',bluesky:'https://bsky.app/',godothub:'https://godothub.com/',kofi:'https://ko-fi.com/',afdian:'https://afdian.com/',discord:'https://discord.com/app'};
function toast(t,bad=false,keep=false){
  clearTimeout(timer);$('status').hidden=false;$('status').classList.toggle('bad',bad);$('status').textContent=t;
  if(!keep)timer=setTimeout(()=>$('status').hidden=true,bad?9000:4000);
}
async function api(url,data,extra={}){
  const opt=data===undefined?{}:{method:'POST',headers:{'Content-Type':data instanceof Blob?'application/octet-stream':'application/json','X-Desk':token,...extra},body:data instanceof Blob?data:JSON.stringify(data)};
  let res;
  try{res=await fetch(url,opt)}catch{throw Error('本机工作台连接中断。如果刚才确认过发布，请先到平台核实，不要重复提交')}
  const js=await res.json();
  if(!res.ok)throw Error(js.error||'请求未完成');
  return js;
}
async function task(fn,msg='处理中…'){
  if(working)return;
  working=true;
  toast(msg,false,true);
  const inputs=all('button:not(:disabled),input:not(:disabled),textarea:not(:disabled),select:not(:disabled)');
  inputs.forEach(n=>n.disabled=true);
  try{await fn();if($('status').textContent===msg)$('status').hidden=true}
  catch(e){toast(e.message,true)}
  finally{working=false;inputs.forEach(n=>n.disabled=false);controls()}
}
const click=(k,f,msg)=>$(k).onclick=()=>task(f,msg);
const action=(kind,data={})=>api('/api/'+kind,{...data,id:job.id,rev:job.rev});
function change(){dirty=true;$('jobstate').textContent='修改待保存'}
function controls(){
  if(!state)return;
  $('review').disabled=!current||!state.live||!state.channels[current]||!state.account[current]||(current==='youtube_video'&&!job?.asset);
  canSend();
  $('ai').disabled=!state.ai;
  $('speech').disabled=!state.speech;
  $('inspect').disabled=!state.ffmpeg;
  $('kit').disabled=$('accept').disabled=!job?.analysis;
  $('plan').disabled=!job?.analysis;$('cut').disabled=!job?.analysis;
  $('bundle').disabled=!job||!Object.keys(job.drafts).length;
}
function showTab(k){
  tab=k;
  all('main>section').forEach(n=>n.hidden=n.id!==k);all('nav button').forEach(n=>n.classList.toggle('on',n.dataset.tab===k));
  if(k!=='edit')$('player').pause();
  window.scrollTo(0,0)
}
all('[data-tab]').forEach(n=>n.onclick=()=>showTab(n.dataset.tab));
function targetOrder(){return [...new Set(['bilibili_video','youtube_video','xiaohongshu',...Object.keys(state.targets)])]}
function drawOptions(){
  const ids=targetOrder();
  $('defaults').innerHTML=targetButtons(ids,state.prefs.targets);
  $('sources').querySelectorAll('input').forEach(n=>n.checked=state.prefs.sources.includes(n.value));
  $('auto').checked=state.prefs.auto;
  $('model').className='chip';$('model').textContent=state.ai?'模型已配置':'离线排版';
  $('aiInfo').textContent=state.ai?'勾选后，仅将标题、事实、字幕、取舍等文字发往 '+state.model_host+' · '+state.model+'，不发送视频':'未配置模型。保留中文事实，英文可从英文字幕提取';
  $('health').innerHTML=[['FFmpeg',state.ffmpeg?'本机可用':'可选，缺少视频工具'],['Whisper',state.speech?'已配置':'可选，未配置'],['AI 文案',state.ai?state.model:'离线模板'],...Object.entries(state.channels).map(([p,v])=>[nameOf(p),v?(state.account[p]||'缺目标标签'):'未配置'])].map(([a,b])=>'<div class="bar spread health">'+esc(a)+'<b>'+esc(b)+'</b></div>').join('');
  $('gate').textContent=state.live?'直发开关已开 · 逐项确认':'仅草稿 · 不会发布';
  $('folder').textContent=$('fullpath').textContent=state.inbox;
}
function drawList(){
  const opts=state.jobs.map(x=>option(x.id,(x.media?'▶　':'✎　')+x.title+'　· '+x.count+' 稿')).join('');
  $('list').innerHTML=opts||option('','暂时没有素材');
  if(job)$('list').value=job.id;
  $('others').innerHTML=state.jobs.filter(x=>x.media).map(x=>option(x.id,x.title)).join('');
}
function displayEditor(p){
  current=p||'';
  $('draftTabs').innerHTML=Object.keys(job.drafts).map(x=>'<button data-platform="'+x+'" class="'+(x===p?'on':'')+'">'+esc(nameOf(x))+'</button>').join('');
  $('reviewEmpty').hidden=!!p;$('editor').hidden=!p;
  if(!p){controls();return}
  const d=job.drafts[p];
  $('titleLabel').hidden=['bluesky','x','discord','reddit','youtube','bilibili'].includes(p);
  $('dt').value=d.title;$('body').value=d.text;$('size').textContent=Array.from(d.text).length+' 字符';
  $('notes').textContent=d.notes;
  $('yt').hidden=p!=='youtube_video';
  $('privacy').value=d.options.privacy||'private';
  for(const [id,k] of [['kids','made_for_kids'],['synthetic','synthetic_media']])$(id).value=typeof d.options[k]==='boolean'?(d.options[k]?'y':'n'):'';
  const active=state.channels[p]&&state.live&&state.account[p];
  $('route').textContent=!Object.hasOwn(state.channels,p)?'本平台只准备草稿，交给你在站内审核与投稿':!active?'当前只生成草稿。设置中可查看启用直发的条件':p==='youtube_video'?'将上传绑定的原始 MP4，粗剪需重新导入。请核对声明与可见性':'只发当前文字，不带视频或图片。请核对目标账号'+(p==='x'?'，X API 可能收费':'');
  $('review').hidden=!Object.hasOwn(state.channels,p);$('open').hidden=!routes[p];$('open').href=routes[p]||'#';$('manualUrl').value='';
  controls()
}
function drawMedia(){
  const j=job,a=j.analysis;
  $('videoCard').hidden=!j.asset;$('attach').hidden=!!j.asset||!state.jobs.some(x=>x.media);
  if(!j.asset){$('player').removeAttribute('src');$('player').load();return}
  const src='/asset/'+j.id;
  if($('player').getAttribute('src')!==src){$('player').src=src;mark=null;$('proposal').value='';$('ranges').value='';$('rough').open=false;$('planNote').textContent='按播放顺序填起止秒数，每行一段，例如 1.5, 6.8'}
  $('filmInfo').textContent=j.asset.file+(a?' · '+a.width+'×'+a.height+' · '+a.duration.toFixed(1)+' 秒':'');
  const base='/output/'+j.id+'/';
  $('frames').innerHTML=(a?.frames||[]).map(f=>'<a download href="'+base+f.file+'"><img alt="封面候选" src="'+base+f.file+'">'+f.time+' s ↓</a>').join('');
  $('quiet').innerHTML=a?'<small>'+a.silences.length+' 处静音候选　<a download href="'+base+a.timeline+'">时间线 CSV</a><br>'+esc(a.warnings.join('　'))+'</small>':'';
  $('outputs').innerHTML=j.cuts.slice().reverse().map(c=>'<p class="hint">'+[['file','MP4'],['timeline','时间线'],['sub','中文 SRT'],['subEN','英文 SRT']].filter(([k])=>c[k]).map(([k,t])=>'<a download href="'+base+c[k]+'">'+t+' ↓</a>').join('　')+'<br>'+esc(c.warnings?.join('　'))+'</p>').join('');
}
function drawJob(j,reset=true){
  job=j;dirty=false;
  $('workspace').hidden=!j;$('empty').hidden=!!j;$('save').hidden=!j;
  if(!j)return;
  $('jobstate').textContent='已存本机';$('list').value=j.id;
  all('[data-key]').forEach(n=>n.value=j.source[n.dataset.key]||'');
  $('subLabel').textContent='字幕 · '+[j.source.sub,j.source.subEN].filter(Boolean).length+' 轨';
  if(reset){
    const ids=targetOrder(), targets=Object.keys(j.drafts).length?Object.keys(j.drafts):state.prefs.targets;
    const first=ids.filter((v,i)=>i<3||targets.includes(v));
    $('quick').innerHTML=targetButtons(first,targets);$('more').innerHTML=targetButtons(ids.filter(v=>!first.includes(v)),targets);
    $('ai').checked=false;
    current=''
  }
  drawMedia();displayEditor(Object.hasOwn(j.drafts,current)?current:targetOrder().find(p=>Object.hasOwn(j.drafts,p)))
}
function changedDraft(){
  const d=job.drafts[current];if(!d)return;
  d.title=$('dt').value;d.text=$('body').value;$('size').textContent=Array.from(d.text).length+' 字符';
  if(current==='youtube_video'){
    d.options={privacy:$('privacy').value};
    for(const [id,k] of [['kids','made_for_kids'],['synthetic','synthetic_media']])if($(id).value)d.options[k]=$(id).value==='y'
  }
  change()
}
for(const k of ['dt','body','privacy','kids','synthetic'])$(k).oninput=changedDraft;
all('[data-key]').forEach(n=>n.oninput=()=>{job.source[n.dataset.key]=n.value;change()});
$('draftTabs').onclick=e=>{if(e.target.dataset.platform)displayEditor(e.target.dataset.platform)};
async function save(){
  if(!job||!dirty)return;
  job=await action('save',{source:job.source,drafts:job.drafts});
  const x=state.jobs.find(v=>v.id===job.id);if(x)x.title=job.title;
  dirty=false;$('jobstate').textContent='已存本机';drawList();
  if(current)$('notes').textContent=job.drafts[current].notes
}
async function reload(id,reset=true){
  state=await api('/api/state');drawList();drawStats();
  id=id||job?.id||state.jobs[0]?.id;
  drawJob(id?await api('/job/'+id):null,reset)
}
$('list').onchange=()=>{const id=$('list').value;task(async()=>{await save();drawJob(await api('/job/'+id))})};
window.addEventListener('beforeunload',e=>{if(dirty||working||all('[data-metric]').some(x=>x.value!=='')){e.preventDefault();e.returnValue=''}});
click('save',async()=>{await save();toast('已保存到本机')});
async function add(source){await save();const j=await api('/api/new',{source});await reload(j.id);showTab('edit')}
click('new',()=>add({title:'新建手记'}));
click('bind',async()=>{await save();const j=await action('attach',{other:$('others').value});await reload(j.id)});
click('gen',async()=>{
  const targets=checked();if(!targets.length)throw Error('先选一个平台');
  if(targets.some(p=>job.drafts[p])&&!confirm('重新生成勾选平台的草稿？这些平台的手改文案会被替换，原有预览确认将失效'))return;
  await save();const j=await action('generate',{targets,ai:$('ai').checked});current=targets[0];
  await reload(j.id,false);toast('生成了 '+targets.length+' 份待审稿')
},'正在按平台整理文案…');
click('copy',async()=>{const txt=[$('dt').value,$('body').value].filter(Boolean).join('\n\n');try{await navigator.clipboard.writeText(txt);toast('已复制')}catch{throw Error('请选中文案手动复制')}});
click('bundle',async()=>{await save();const a=document.createElement('a');a.href='/bundle/'+job.id;a.download='desk-'+job.id+'.zip';a.click();toast('已请求下载文案包，视频另存于收件箱')});
click('kit',async()=>{await save();const a=document.createElement('a');a.href='/kit/'+job.id;a.download='edit-'+job.id+'.zip';a.click();toast('协作包只下载到本地，分享前请检查画面和文字')});
click('accept',async()=>{
  if(dirty)throw Error('源稿有未保存的改动，先保存并导出新版协作包');
  let plan;
  try{plan=JSON.parse($('proposal').value.trim().replace(/^\x60{3}(json)?\s*|\s*\x60{3}$/gi,''))}catch{throw Error('请只粘贴 JSON，保留外层花括号')}
  const d=await action('proposal',{plan});
  $('ranges').value=d.ranges.map(v=>v.join(', ')).join('\n');
  $('planNote').textContent=d.notes;$('rough').open=true;toast('时间段已通过检查。请复核后手动生成粗剪')
});
click('inspect',async()=>{await save();drawJob(await action('inspect'),false)},'正在本机分析视频，原片不会被改写…');
click('speech',async()=>{if(job.source.sub&&!confirm('由本机语音识别替换当前中文字幕？'))return;await save();drawJob(await action('speech'),false);toast('语音识别完成，记得检查专有名词并重新生成平台稿')},'本机转录中，长录屏需要一些时间…');
click('plan',async()=>{await save();const d=await action('plan',{ai:$('ai').checked});$('ranges').value=d.ranges.map(v=>v.join(', ')).join('\n');$('planNote').textContent=d.notes;$('rough').open=true});
$('markin').onclick=()=>{mark=$('player').currentTime.toFixed(3);toast('起点 '+mark+' 秒')};
$('markout').onclick=()=>{let t=$('player').currentTime;if(mark===null||t<=Number(mark))return toast('先选起点，再把视频移到结束位置',true);$('ranges').value+=($('ranges').value.trim()?'\n':'')+mark+', '+t.toFixed(3);mark=null};
click('cut',async()=>{
  const ranges=$('ranges').value.trim().split(/\n+/).map(x=>x.trim().split(/\s*[,，]\s*|\s+/).map(Number));
  if(!ranges.every(x=>x.length===2&&x.every(Number.isFinite)))throw Error('每行填两项，例如 5.5, 20.7');
  await save();drawJob(await action('cut',{ranges}),false);toast('粗剪已完成，下载 MP4 和字幕后可继续精剪')
},'本机粗剪中，请保持窗口打开…');
async function scan(){await save();const r=await api('/api/scan',{});await reload(r.added[0]);toast(r.added.length?'收到了 '+r.added.length+' 条新素材':'目录已同步，没有重复建稿')}
click('scan',scan);
$('pick').onclick=()=>$('files').click();
async function ingest(files){
  const list=[...files];if(!list.length)return;
  const order=x=>/\.(srt|txt)$/i.test(x.name)?0:1;
  for(const f of list.sort((a,b)=>order(a)-order(b)))await api('/api/file',f,{'X-Filename':encodeURIComponent(f.name)});
  await scan()
}
$('files').onchange=e=>{const files=[...e.target.files];e.target.value='';task(()=>ingest(files),'正在复制到本机收件箱…')};
$('drop').ondragover=e=>{e.preventDefault();$('drop').classList.add('over')};
$('drop').ondragleave=()=>$('drop').classList.remove('over');
$('drop').ondrop=e=>{e.preventDefault();$('drop').classList.remove('over');task(()=>ingest([...e.dataTransfer.files]),'正在复制到本机收件箱…')};
function table(h,rows){
  return rows.length?'<div class="scroll"><table><thead><tr>'+h.map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>':'<p class="dim">还没有记录</p>'
}
function drawRows(){
  const q=$('search').value.toLowerCase();
  $('rows').innerHTML=table(['内容','平台','窗口','播放 / 阅读','反馈','赞','Star','原表数值','新增关注','耗时 / 分钟','点击','试玩','愿望单'],state.items.filter(x=>[x.title,x.platform,nameOf(x.platform),x.window].join(' ').toLowerCase().includes(q)).map(x=>[link(x.url,x.title),esc(nameOf(x.platform))+(x.source==='youtube_api'?' · API':''),esc(x.window),...[x.views,x.feedback,x.likes,x.stars,x.metric_value,x.followers,x.minutes,x.clicks,x.plays,x.wishlists].map(v=>esc(v??'—'))]))
}
$('search').oninput=drawRows;
function cards(xs,id){
  return xs.map((x,i)=>'<article class="card"><div class="eyebrow">'+esc(x.platform?nameOf(x.platform):x.tag)+'</div><h3>'+esc(x.title)+'</h3><p>'+esc(x.outline)+'</p><p class="dim">'+link(x.url,x.reason)+'</p><button data-'+id+'="'+i+'">用这一题 →</button></article>').join('')
}
function drawBank(){
  const q=$('filter').value.toLowerCase();
  $('bank').innerHTML=cards(bank.map((b,i)=>({...b,idx:i})).filter(x=>[x.tag,x.title,x.outline].join(' ').toLowerCase().includes(q)),'topic');
}
$('filter').oninput=drawBank;
$('bank').onclick=e=>{
  if(e.target.dataset.topic===undefined)return;
  const q=$('filter').value.toLowerCase(),x=bank.filter(x=>[x.tag,x.title,x.outline].join(' ').toLowerCase().includes(q))[+e.target.dataset.topic];task(()=>add(x.source))
};
$('cards').onclick=e=>{if(e.target.dataset.idea===undefined)return;const x=state.ideas[+e.target.dataset.idea];task(()=>add({title:x.title,ask:x.angle,shot:x.outline+'\n'+x.reason}))};
const metrics={views:'播放或阅读',feedback:'有效反馈人数',minutes:'总投入分钟',followers:'新增关注',likes:'点赞',clicks:'外链点击',plays:'可归因试玩',wishlists:'可归因愿望单'};
$('metrics').innerHTML=Object.entries(metrics).map(([k,v])=>'<label>'+v+'<input data-metric="'+k+'" type="number" inputmode="numeric" min="0" max="1000000000000"></label>').join('');
function clearMetrics(){all('[data-metric]').forEach(el=>el.value='')}
$('postkey').onchange=$('window').onchange=clearMetrics;
click('record',async()=>{
  const [jobId,platform]=$('postkey').value.split('|');
  const values=Object.fromEntries(all('[data-metric]').filter(x=>x.value!=='').map(x=>[x.dataset.metric,Number(x.value)]));
  await save();await api('/api/feedback',{job:jobId,platform,window:$('window').value,...values});clearMetrics();await reload(null,false);
  $('track').open=false;toast('已记到本机，选题建议同步更新')
});
function drawStats(){
  const saved=$('postkey').value;
  const posts=state.history.filter(x=>['sent','manual'].includes(x.status));
  $('track').hidden=!posts.length;
  $('postkey').innerHTML=posts.map(x=>option(x.job+'|'+x.platform,(x.receipt.title||state.jobs.find(j=>j.id===x.job)?.title||'已归档')+' · '+nameOf(x.platform))).join('');
  if(saved&&posts.some(x=>x.job+'|'+x.platform===saved))$('postkey').value=saved;
  $('errors').textContent=[...state.prefs.errors,...(state.prefs.csv_errors||[])].join('　');
  $('last').textContent=state.items.length+' 条可读内容';
  $('cards').innerHTML=cards(state.ideas,'idea')||'<p class="dim">刷新一次公开动态或导入 CSV 后，会在这里给出取材建议</p>';
  $('sent').innerHTML=table(['稿件与渠道','状态','登记时间','D2 / D7 / D28'],state.history.map(x=>{
    const j=state.jobs.find(j=>j.id===x.job);
    return [link(x.receipt.url,(x.receipt.title||j?.title||'已归档')+' · '+nameOf(x.platform)),esc(({manual:'手动登记',sent:'已收到回执',pending:'提交中或中断，先核查',uncertain:'结果未知，请核查'})[x.status])+' '+esc(x.receipt.privacy||x.receipt.error||''),new Date(x.started*1000).toLocaleString(),(x.due||[]).join(' / ')]
  }));drawRows()
}
click('prefs',async()=>{await api('/api/prefs',{auto:$('auto').checked,targets:selected('defaults'),sources:selected('sources')});await save();await reload(null,false);drawOptions();toast('已保存，从下一份新素材起生效')});
click('refresh',async()=>{await save();const sources=state.prefs.sources.length?state.prefs.sources:['blog','github'];const res=await api('/api/collect',{sources});await reload(null,false);toast('本次读取 '+res.count+' 条。'+res.errors.join('　'),res.errors.length>0)},'正在读取所选公开来源…');
all('.csvbtn').forEach(b=>b.onclick=()=>$('csvfile').click());
$('csvfile').onchange=e=>{const file=e.target.files[0];e.target.value='';if(file)task(async()=>{await save();const r=await api('/api/csv',file);await reload(null,false);toast('已导入 '+r.count+' 条记录，推荐已更新')})};
$('import').onclick=()=>$('old').click();
$('old').onchange=e=>{const f=e.target.files[0];e.target.value='';if(f)task(async()=>{await save();const r=await api('/api/import',JSON.parse(await f.text()));await reload(r.added[0]);showTab('edit');toast('迁入 '+r.added.length+' 份源稿')})};
click('manual',async()=>{await save();await action('manual',{platform:current,url:$('manualUrl').value.trim()});await reload(null,false);showTab('history');toast('仅登记链接，没有发送')});
click('review',async()=>{
  await save();review=await action('preview',{platform:current});job.rev=review.rev;
  const q=review.payload;
  $('dest').textContent=nameOf(q.platform)+' · '+q.account;
  $('desc').textContent=q.video?'将上传 '+q.video+' · '+q.options.privacy+' · 儿童内容 '+(q.options.made_for_kids?'是':'否')+' · 合成声明 '+(q.options.synthetic_media?'有':'无')+' · 不主动通知订阅者':'仅发送以下文字，无视频或图片'+(q.platform==='x'?'，可能产生费用':'');
  $('preview').textContent=[q.title,q.text].filter(Boolean).join('\n\n');
  $('prompt').textContent='请手输 '+review.code+'，确认后将真实发送，15 分钟内有效';
  $('code').value='';$('confirm').checked=false;$('send').disabled=true;
  $('dialog').showModal()
},'正在锁定本次审核的文案、目标和素材…');
function canSend(){$('send').disabled=!(review&&$('confirm').checked&&$('code').value.toUpperCase()===review.code)}
$('code').oninput=canSend;$('confirm').onchange=canSend;
$('cancel').onclick=()=>$('dialog').close();
$('dialog').onclose=()=>{review=null;$('send').disabled=true};
click('send',async()=>{
  if(!review||!$('confirm').checked||$('code').value.toUpperCase()!==review.code)throw Error('请核对预览');
  const d={platform:current,nonce:review.nonce,code:$('code').value.toUpperCase(),confirm:true};$('dialog').close();
  try{const r=await action('release',d);toast(r.status==='sent'?'平台已返回回执，请核对最终状态':r.receipt.error,r.status!=='sent')}
  finally{await reload(null,false);showTab('history')}
},'正在提交已确认的一份内容，请勿重复操作…');
async function boot(){
  await reload(/^[a-f0-9]{20}$/.test(location.hash.slice(1))?location.hash.slice(1):null);drawOptions();bank=await api('/api/topics');$('topicTitle').textContent=bank.length?'常备选题 · '+bank.length:'';$('filter').hidden=!bank.length;drawBank();controls();
  setInterval(async()=>{
    if(working||dirty||review||$('track').open||tab==='settings'||(!state.prefs.auto&&!state.prefs.sources.length))return;
    try{const next=await api('/api/state');if(working||dirty||review)return;
      const count=next.jobs.length-state.jobs.length,more=next.items.length-state.items.length;state=next;drawList();drawStats();
      if(more>0&&!count)toast('已同步 '+more+' 条新记录');
      if(count>0){if(!job)drawJob(await api('/job/'+state.jobs[0].id));toast('新收到 '+count+' 条素材，在素材列表选择')}
    }catch{}
  },25000)
}
boot().catch(e=>toast(e.message,true,true));
