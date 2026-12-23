'use strict';
// Fictional examples only. A desktop installation can load a separate, ignored seed.
function examples(){
 const {id,blank,make}=Matrix,db=blank();
 db.samples=true;
 function topic(title,series,art,rows,asset=''){
   const assets=asset?[{id:id(),name:asset,kind:'录屏',ref:'',note:'挑一段能看清动作的镜头'}]:[];
   db.projects.push({title,series:db.series[series],art,rows,note:'',sample:true,id:id(),assets})
 }
 const pub=(p,k='v',l='zh')=>make(p,k,l,'published');
 topic('雨夜车站 · 首支试玩预告',0,0,[pub('bili'),make('yt','v','en','wip'),make('blog','a'),make('xhs','v','zh','ready')],'车站进场镜头');
 topic('如何让跳跃手感更轻盈',1,3,[pub('blog','a'),make('bili'),make('xhs','a')],'修改前后的跳跃对比');
 topic('把一段散步变成游戏场景',3,2,[pub('bili'),pub('yt','v','en'),make('x','a','en','ready')]);
 topic('像素画的调色练习',1,4,[pub('blog','a')]);
 return db
}

