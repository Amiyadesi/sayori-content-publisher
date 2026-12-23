'use strict';
const Art=(()=>{
const art=[
 // Soft print illustrations. Kept in SVG so they stay sharp in the compact card.
 '<g transform="rotate(-12 51 37)"><path d="M20 15h38q8 0 8 9v23q0 9-8 9H38L25 65l2-10q-14 1-14-8V24q0-9 7-9Z" fill="#a596fc" stroke="#5442b0"/><text x="25" y="45" font-size="25" fill="#fff" stroke="none" font-weight="bold">中</text></g><g transform="rotate(9 67 57)"><path d="M54 32h35q8 0 8 8v22q0 8-9 8h-1l2 8-14-8H54q-8 0-8-8V40q0-8 8-8Z" stroke="#5340b4" fill="#fff"/><text x="54" y="60" font-family="Arial" font-size="22" fill="#7158db" stroke="none" font-weight="bold">En</text></g>',
 '<g transform="rotate(10 76 40)" stroke="#297e72"><rect x="42" y="10" width="49" height="59" rx="6" fill="#fff"/><path d="M51 21h26m-26 7h32m-32 7h26m-26 7h16"/></g><g transform="rotate(-10 39 57)" stroke="#2b7a6c"><rect x="12" y="33" width="56" height="39" rx="7" fill="#7ad7bf"/><path d="M34 43l15 9-15 9z" fill="#fff"/></g>',
 '<path d="M39 53C15 53 5 79 28 74s-6-23-11-8c-4 12 17 23 45 7" fill="none" stroke="#cb8139" stroke-dasharray="3 4"/><g stroke="#af662d" transform="rotate(-5 65 40)"><path fill="#fff9ee" d="M10 32 98 9 65 71 44 50 27 59 29 43Z"/><path fill="#ffc16d" d="M98 9 29 43 10 32Z"/><path fill="#ffdc9f" d="M98 9 44 50 65 71Z"/><path fill="#e99a4a" d="M98 9 39 46 27 59 29 43Z"/></g>'
];
const cards=art.map((body,i)=>'<svg class="illustration" aria-hidden="true" viewBox="0 0 115 92" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">'+body+'<g fill="'+['#8d79eb','#5ec3a7','#f2a34c'][i]+'"><path d="M9 11l2 6 6 2-6 2-2 6-2-6-6-2 6-2zM106 52l2 5 5 2-5 2-2 5-2-5-5-2 5-2z"/><circle cx="94" cy="81" r="2.3"/><circle cx="37" cy="8" r="2.4"/></g></svg>');
const logos={
 bili:'<g fill="none" stroke="#04a6dc" stroke-width="2.3" stroke-linecap="round"><rect x="2.3" y="6.5" width="19.4" height="14.3" rx="3.8"/><path d="m6.5 2.6 3.3 3.7m7.9-3.7-3.3 3.7M7.7 12v3.5m8.6-3.5v3.5"/></g>',
 yt:'<rect y="4" width="24" height="16" rx="5" fill="#ff3036"/><path fill="white" d="M10 8.2l6.6 3.8-6.6 3.8z"/>',
 blog:'<rect width="22" height="22" x="1" y="1" rx="6" fill="#f69250"/><g fill="none" stroke="white" stroke-width="2" stroke-linecap="round"><circle cx="7" cy="17" r=".9"/><path d="M6 11a7 7 0 0 1 7 7M6 6a12 12 0 0 1 12 12"/></g>',
 xhs:'<rect x="1" y="1" width="22" height="22" rx="6" fill="#ff3154"/><text x="12" y="15.6" font-size="9" letter-spacing="-1" text-anchor="middle" fill="white" font-weight="900">小红书</text>',
 x:'<path fill="#222638" d="M2 2h6.5l5.1 7L20 2h2l-7.5 8.5L23 22h-6.5L11 14.4 4.1 22H2l8.1-9L2 2Zm3.2 1.6 12 16.8h2.6L7.6 3.6Z"/>',
 bs:'<path fill="#2589ff" d="M12 11C10 7 1-2 1 5s1 8 6 8C-3 15 9 26 12 16c3 10 15-1 5-3 5 0 6-2 6-8s-9 2-11 6Z"/>'
};
function logo(p){return logos[p]?'<svg aria-hidden="true" viewBox="0 0 24 24">'+logos[p]+'</svg>':'<span class="brand '+p+'">'+({discord:'D',reddit:'r',hey:'盒',indie:'in',itch:'it',gh:'GH',steam:'S',ko:'K',afd:'电'})[p]+'</span>'}
const colors=[
 ['#26377c','#9974df','#faaeb4','#e37870','#754587','#352857','#17182f'],
 ['#2786ca','#81dbe6','#ffd78b','#8bbcb0','#34989a','#165a67','#163343'],
 ['#532d72','#e76690','#ffc478','#d17b65','#915681','#523465','#251e42'],
 ['#131e48','#3b549b','#90e8fa','#338db0','#2b6091','#1c3d68','#102343'],
 ['#087a9f','#72c9bf','#f7eaa0','#8aba75','#468967','#175648','#103337'],
 ['#99b6ea','#f0c5fc','#fff0d6','#bfa8da','#9c7aa4','#774f77','#422e56'],
 ['#1c1f46','#704095','#f599cf','#9464ac','#5c4f97','#292654','#0e122b'],
 ['#f38458','#ffbb78','#fff2af','#e58e57','#c16551','#7b4853','#382537'],
 ['#101e54','#344575','#fe927d','#705574','#3b4269','#22203b','#16162d'],
 ['#528bc7','#a7e1fd','#ffeaf1','#8ca9d0','#617fb2','#2e4974','#1c2e54']
];
const cache=[];
function cover(n){
 if(cache[n])return cache[n];
 const can=document.createElement('canvas');can.width=144;can.height=84;
 const ctx=can.getContext('2d'),c=colors[n],rect=(x,y,w,h,col)=>{ctx.fillStyle=col;ctx.fillRect(~~x,~~y,~~w,~~h)};
 let seed=523+n;function rand(m){seed=(1664525*seed+1013904223)>>>0;return Math.floor(seed*m/4294967296)}
 const sky=ctx.createLinearGradient(0,0,0,55);sky.addColorStop(0,c[0]);sky.addColorStop(.55,c[1]);sky.addColorStop(1,c[2]);rect(0,0,145,85,sky);
 for(let k=0;k<61;k++)rect(rand(144),rand(40),1+rand(2),1,'#ffffffe0');
 const sun=[99,97,57,105,58,68,53,84,95,83][n];
 for(let y=-10;y<=10;y++){const r=Math.round(Math.sqrt(101-y*y));rect(sun-r,26+y,r*2,1,'#fff8ca')}
 for(let k=0;k<11;k++){
  let x=rand(178)-37,y=8+rand(34);
  for(let i=0;i<7;i++)rect(x+rand(22),y+rand(3),rand(20)+6,1+rand(2),'#fffad460')
 }
 for(let l=0;l<3;l++){
  let y=36+l*7;
  for(let x=0;x<144;x+=2){y+=rand(5)-2;y=Math.min(Math.max(y,32+l*8),49+l*7);rect(x,y,2,85-y,c[3+l])}
 }
 function block(x,y,w,clr){
  rect(x,y,w,83-y,clr);rect(x+2,y-3,5,5,clr);if(rand(3)==0)rect(x+5,y-9,1,12,clr);
  for(let a=x+2;a<x+w-2;a+=4)for(let b=y+4;b<79;b+=5)if(rand(3)==0)rect(a,b,2,2,rand(2)?'#ffbd8a':c[1])
 }
 if([0,3,6,8].includes(n)){
  for(let x=-2;x<143;){const w=8+rand(18);block(x,25+rand(32),w,c[5]);x+=w+1}
  for(let x=-3;x<143;){const w=14+rand(19);block(x,49+rand(19),w,c[6]);x+=w+1}
  if(n===0||n===8){rect(26,8,3,67,c[6]);rect(18,16,20,2,c[6]);for(let x=0;x<144;x++)rect(x,12+15*Math.sin((x-17)*.019),1,1,c[6])}
 }else{
  rect(0,56,144,28,c[4]);for(let k=0;k<82;k++)rect(rand(144),56+rand(28),rand(13),1,c[3]);
  for(let k=0;k<34;k++)rect(sun-11+rand(16),56+rand(28),rand(12),1,'#ffe8a6');
  for(let x=0;x<144;x+=2)rect(x,66+Math.sin(x/37)*7+rand(4),2,20,c[6]);
  for(let i=0;i<15;i++){const x=i%2?rand(27):144-rand(25),h=20+rand(41);for(let y=0;y<h;y+=2){let w=y*.21;rect(x-w,72-h+y,2*w+1,3,c[5+rand(2)])}rect(x-1,72-h,3,h,c[6])}
  if([1,4,9].includes(n)){rect(36,44,27,23,c[6]);for(let i=0;i<12;i++)rect(50-i*1.45,33+i,i*3,2,c[6]);rect(40,49,6,7,'#ffd488');rect(51,49,6,7,'#ffba6e');rect(44,29,4,12,c[6])}
 }
 rect(0,80,144,5,c[6]);if(n===9)for(let k=0;k<70;k++)rect(rand(144),rand(84),2,2,'#ffffff');
 return cache[n]=can.toDataURL()
}
const avatar='<svg viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="20" fill="#eee5fe"/><path d="M7 28Q4 9 19 9T33 28L28 33H12Z" fill="#f4a3bc" stroke="#703f69"/><path d="M12 37Q21 28 28 37" fill="#372d4c" stroke="#372d4c" stroke-width="4"/><ellipse cx="20" cy="23" rx="11" ry="10" fill="#fff3e7" stroke="#703f69"/><path d="M9 23Q7 10 20 10T31 24L23 17V21L16 16Q14 22 9 23ZM20 10Q17 4 13 6L14 3L9 6L13 10L13 8L19 11" fill="#ffbad0" stroke="#703f69"/><path stroke="#147f84" stroke-width="3.4" stroke-linecap="round" d="M15 23v2m10-2v2"/><path stroke="#703f69" fill="none" d="M18 28q2 2 4 0"/><rect x="25" y="11" width="9" height="6" rx="1" fill="#333046"/><path stroke="#7ef2cd" d="M26 12h7"/></svg>';
return {cards,logo,cover,avatar}
})();
