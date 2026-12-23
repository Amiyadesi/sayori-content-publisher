'use strict';
const {test}=require('node:test'), assert=require('node:assert/strict');
const M=require('../matrix/engine.js');
const project=(...rows)=>({id:'j',title:'独立游戏',art:0,series:'',assets:[],note:'私有备注',rows});
const db=j=>({...M.blank(),projects:[j]});
const published=(p='bili',k='v',l='zh')=>M.make(p,k,l,'published');
test('15 destinations; solo publication and skipped versions are complete',()=>{
  assert.equal(Object.keys(M.platforms).length,15);
  for(const r of [published(),published('blog','a')]){
    const j=project(r,M.make('yt','v','en','skip'));
    M.check(db(j));assert.deepEqual(M.progress(j),[1,1]);assert.deepEqual(M.tasks(j),[])
  }
});
test('English production counted once, then by platform',()=>{
  const j=project(published(),M.make('yt','v','en'),M.make('x','v','en'));
  let tasks=M.tasks(j);assert.equal(tasks.length,1);assert.equal(tasks[0].group,'translate');
  assert.equal(tasks[0].items.length,2);assert.deepEqual(M.progress(j),[1,3]);
  j.rows[1].status='published';assert.equal(M.tasks(j)[0].group,'sync')
});
test('video and article pair in either direction',()=>{
  for(const a of [true,false]){
    const j=project(a?published():published('blog','a'),a?M.make('blog','a'):M.make('bili'));
    assert.equal(M.tasks(j)[0].group,'pair')
  }
});
test('platform and language must match the same record',()=>{
  const j=project(published(),M.make('yt','v','en'));
  assert.equal(M.matches(j,{p:'yt',l:'zh'}),false);
  assert.ok(M.matches(j,{p:'yt',l:'en',status:'open',group:'translate'}))
});
test('archive remains explicit past scheduled time',()=>{
  const r=M.make('x','v','zh','scheduled',{at:'2001-02-01T11:20'});
  assert.ok(M.overdue(r));assert.ok(M.isOpen(r));assert.deepEqual(M.progress(project(r)),[0,1]);
  r.at='2001-02-01';assert.throws(()=>M.check(db(project(r))))
});
test('reject script URLs, duplicate targets and duplicate IDs',()=>{
  const j=project(published(),published());assert.throws(()=>M.check(db(j)));
  j.rows.pop();j.rows[0].url='javascript:alert(1)';assert.throws(()=>M.check(db(j)));
  j.rows[0].url='';j.rows[0].id=j.id;assert.throws(()=>M.check(db(j)))
});
test('only public facts and selected destinations enter a Muse brief',()=>{
  const j=project(published(),M.make('yt','v','en'),M.make('x','a','en','skip'));
  j.rows[0].url='https://example.com/abc';j.rows[1].note='私密草稿';j.assets.push({ref:'secret.mp4'});
  const brief=M.brief(j,j.rows);assert.ok(brief.includes('YouTube')&&brief.includes('审核')&&brief.includes('/abc'));
  assert.doesNotMatch(brief,/私有备注|私密草稿|secret\.mp4|待做 · X/)
});
test('a matching manual receipt is a suggestion, never a silent state change',()=>{
  const job='01234567890123456789',r=M.make('yt','v','en','wip',{job,channel:'youtube_video'});
  const d=db(project(r)),record={job,platform:r.channel,status:'manual',receipt:{url:'https://example.com/123'}};
  assert.equal(M.candidates(d,[record]).length,1);
  assert.equal(r.status,'wip');assert.equal(M.candidates(d,[{...record,status:'sent'}]).length,0);
  assert.equal(M.candidates(d,[{...record,job:'unrelated'}]).length,0);
  d.projects[0].rows.push({...r,id:'duplicate',l:'zh'});
  assert.equal(M.candidates(d,[record]).length,0);
})

