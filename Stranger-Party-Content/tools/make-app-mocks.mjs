#!/usr/bin/env node
// Draws the five stylised phone-UI mocks in tools/app/ (generic blocks, invented demo content, no faces, no real data).
// Real Project Party screenshots can replace these files 1:1 (same names) without touching any spec.
import path from "node:path";
import fs from "node:fs";
import { chromium, CHROME, TOOLS } from "./lib/engine.mjs";

const PAGE = `<canvas id=c width=780 height=1688></canvas><script>
const c=document.getElementById('c'),g=c.getContext('2d');
const A='#FFB020',M='#FF2E93',U='#6C2BFF',B='#F4EFE6',G='#9AA0B8',F='"Helvetica Neue",Helvetica,Arial,sans-serif';
const rr=(x,y,w,h,r,f,s)=>{g.beginPath();g.roundRect(x,y,w,h,r);if(f){g.fillStyle=f;g.fill()}if(s){g.strokeStyle=s;g.lineWidth=2;g.stroke()}};
const txt=(t,x,y,sz,col,w=700,al='left')=>{g.font=w+' '+sz+'px '+F;g.fillStyle=col;g.textAlign=al;g.textBaseline='middle';g.fillText(t,x,y)};
const bars=(x,y,w,n)=>{for(let i=0;i<n;i++)rr(x,y+i*30,w*(i==n-1?.55:1),14,7,'rgba(244,239,230,.22)')};
const grad=(x,y,w,h,r,a,b)=>{const q=g.createLinearGradient(x,y,x+w,y+h);q.addColorStop(0,a);q.addColorStop(1,b);rr(x,y,w,h,r,q)};
const avatars=(x,y,n)=>{for(let i=0;i<n;i++){g.beginPath();g.arc(x+i*44,y,26,0,7);g.fillStyle=['#7a3cff','#ff2e93','#ffb020','#1fd1c4','#f4efe6'][i%5];g.fill();g.lineWidth=5;g.strokeStyle='#0B0B14';g.stroke()}};
const base=(title)=>{const q=g.createLinearGradient(0,0,0,1688);q.addColorStop(0,'#1a1038');q.addColorStop(1,'#0B0B14');g.fillStyle=q;g.fillRect(0,0,780,1688);
 txt('9:41',60,50,28,B,700);rr(630,38,70,26,8,null,B);rr(636,44,42,14,4,B);
 txt(title,50,150,54,B,800);g.beginPath();g.arc(700,150,32,0,7);g.fillStyle=A;g.fill();txt('?',700,153,40,'#14101c',800,'center')};
const nav=()=>{rr(0,1560,780,128,0,'rgba(8,8,16,.92)');for(let i=0;i<4;i++){g.beginPath();g.arc(130+i*173,1624,22,0,7);g.fillStyle=i==0?A:'rgba(244,239,230,.35)';g.fill()}};
const cta=(t,y)=>{rr(50,y,680,110,55,A);txt(t,390,y+56,38,'#14101c',800,'center')};
const screens={
discover(){base('Discover');rr(50,200,680,86,43,'rgba(244,239,230,.1)');txt('Search parties near you',100,244,30,G,500);
 ['Tonight','Games','Music','Chill'].forEach((t,i)=>{rr(50+i*172,320,156,64,32,i==0?U:'rgba(244,239,230,.1)');txt(t,128+i*172,353,26,B,600,'center')});
 rr(50,420,680,520,36,'#10162e');g.save();g.beginPath();g.roundRect(50,420,680,520,36);g.clip();g.strokeStyle='rgba(142,92,255,.45)';g.lineWidth=3;
 for(let i=0;i<10;i++){g.beginPath();g.moveTo(50+i*80,420);g.lineTo(90+i*74,940);g.stroke();g.beginPath();g.moveTo(50,440+i*54);g.lineTo(730,470+i*50);g.stroke()}
 g.strokeStyle='rgba(24,224,255,.6)';g.lineWidth=14;g.beginPath();g.moveTo(40,760);g.bezierCurveTo(250,620,420,860,740,700);g.stroke();
 [[190,560],[420,650],[560,520],[300,800],[620,820]].forEach(([x,y],i)=>{g.fillStyle='rgba(255,176,32,.25)';g.beginPath();g.arc(x,y,44,0,7);g.fill();g.fillStyle=i%2?M:A;g.beginPath();g.arc(x,y,16,0,7);g.fill()});g.restore();
 [980,1260].forEach((y,i)=>{rr(50,y,680,250,32,'rgba(244,239,230,.07)');grad(70,y+20,200,210,24,i?'#ff2e93':'#6C2BFF',i?'#ffb020':'#ff2e93');bars(300,y+44,400,3);avatars(320,y+190,4)})},
host(){base('Host a party');for(let i=0;i<4;i++){rr(50+i*172,200,150,10,5,i<2?A:'rgba(244,239,230,.2)')}
 ['Party name','Date and time','Place','Group size'].forEach((t,i)=>{txt(t,60,290+i*190,28,G,600);rr(50,320+i*190,680,100,28,'rgba(244,239,230,.09)','rgba(244,239,230,.15)');rr(80,360+i*190,300-i*30,18,9,'rgba(244,239,230,.3)')});
 rr(50,1090,680,110,28,'rgba(244,239,230,.09)');txt('Verified guests only',90,1146,32,B,600);rr(620,1118,80,50,25,A);g.beginPath();g.arc(675,1143,18,0,7);g.fillStyle='#14101c';g.fill();
 rr(50,1230,680,110,28,'rgba(244,239,230,.09)');txt('Public place',90,1286,32,B,600);rr(620,1258,80,50,25,A);g.beginPath();g.arc(675,1283,18,0,7);g.fill();cta('Publish party',1400)},
booking(){base('Booked');g.beginPath();g.arc(390,380,110,0,7);g.fillStyle=A;g.fill();g.strokeStyle='#14101c';g.lineWidth=22;g.lineCap='round';g.lineJoin='round';g.beginPath();g.moveTo(335,382);g.lineTo(375,422);g.lineTo(450,336);g.stroke();
 txt("You're in",390,560,60,B,800,'center');txt('See you there',390,620,32,G,500,'center');
 rr(50,690,680,640,40,'rgba(244,239,230,.08)','rgba(255,176,32,.5)');rr(90,730,420,26,13,'rgba(244,239,230,.4)');bars(90,790,520,3);
 g.fillStyle=B;rr(210,950,360,360,24,B);const r=(n)=>{let s=n;return()=>(s=(s*16807)%2147483647)/2147483647};const q=r(11);g.fillStyle='#0B0B14';for(let y=0;y<9;y++)for(let x=0;x<9;x++)if(q()>.45)g.fillRect(232+x*35,972+y*35,30,30);
 cta('Add to calendar',1400)},
event(){base('Event');grad(50,200,680,420,40,'#6C2BFF','#FF2E93');g.beginPath();g.arc(390,410,90,0,7);g.strokeStyle='rgba(255,255,255,.7)';g.lineWidth=10;g.stroke();txt('?',390,416,120,'rgba(255,255,255,.85)',800,'center');
 rr(50,650,300,56,28,'rgba(255,176,32,.2)');txt('Tonight',200,680,28,A,700,'center');rr(80,750,520,36,18,'rgba(244,239,230,.55)');bars(60,830,660,4);
 txt('Going',60,1020,32,G,600);avatars(90,1100,7);rr(50,1180,680,150,32,'rgba(244,239,230,.07)');bars(90,1220,600,2);cta('Join this party',1400)},
join(){base('Welcome');g.beginPath();g.arc(390,420,150,0,7);g.fillStyle=A;g.shadowColor='rgba(255,176,32,.6)';g.shadowBlur=60;g.fill();g.shadowBlur=0;txt('?',390,430,230,'#14101c',800,'center');
 txt('Find your people',390,700,56,B,800,'center');txt('Strangers today',390,764,32,G,500,'center');
 [0,1].forEach(i=>{rr(50,850+i*130,680,100,50,'rgba(244,239,230,.09)','rgba(244,239,230,.15)');rr(90,890+i*130,280-i*60,18,9,'rgba(244,239,230,.3)')});
 g.beginPath();g.moveTo(80,1160);g.lineTo(110,1175);g.lineTo(110,1215);g.quadraticCurveTo(110,1245,80,1260);g.quadraticCurveTo(50,1245,50,1215);g.lineTo(50,1175);g.closePath();g.fillStyle=A;g.fill();txt('Verified, always',140,1210,30,B,600);cta('Join',1400)}};
window.draw=(n)=>{screens[n]()};
</script>`;

const browser = await chromium.launch({ executablePath: CHROME, headless: true });
const page = await browser.newPage({ viewport: { width: 780, height: 1688 } });
await page.setContent(PAGE);
fs.mkdirSync(path.join(TOOLS, "app"), { recursive: true });
for (const name of ["discover", "host", "booking", "event", "join"]) {
  await page.evaluate((n) => window.draw(n), name);
  await page.locator("#c").screenshot({ path: path.join(TOOLS, "app", `${name}.png`) });
}
await browser.close();
console.log("wrote 5 mocks to tools/app/");
