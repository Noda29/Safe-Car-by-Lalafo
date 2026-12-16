'use strict';
const $=id=>document.getElementById(id);
const icons={
 help:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M9.5 9a2.5 2.5 0 1 1 4.2 1.85Q12 12 12 13.6 M12 17h.01',
 down:'m6 9 6 6 6-6',play:'M21 12A9 9 0 1 1 3 12a9 9 0 0 1 18 0 M10 8.5l5 3.5-5 3.5Z',
 camera:'M5 6h2l2-3h6l2 3h3q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V8q0-2 3-2 M16 13a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
 shield:'M12 2Q8 5 3.8 5.5V12Q4 18 12 22Q20 18 20.2 12V5.5Q16 5 12 2Z M8.5 12l2.5 2.5 5-5',
 save:'M12 3v12m-5-5 5 5 5-5M4 15v4q0 2 2 2h12q2 0 2-2v-4',
 tick:'M22 12A10 10 0 1 1 2 12a10 10 0 0 1 20 0 M7.5 12l3 3 6-6',
 zoom:'M4 10V4h6m4 0h6v6m0 4v6h-6m-4 0H4v-6',
 scan:'M3 8V5q0-2 2-2h3m8 0h3q2 0 2 2v3m0 8v3q0 2-2 2h-3m-8 0H5q-2 0-2-2v-3M2 12h20',
 edit:'M15 5l4 4M4 16l13-13a1.5 1.5 0 0 1 2 0l2 2a1.5 1.5 0 0 1 0 2L8 20l-5 1Z',
 x:'M6 6l12 12M6 18 18 6',lock:'M6 10h12q2 0 2 2v7q0 2-2 2H6q-2 0-2-2v-7q0-2 2-2 M7.5 10V7a4.5 4.5 0 1 1 9 0v3M12 14v3',
 alert:'M10.3 4a2 2 0 0 1 3.4 0l8.1 14a2 2 0 0 1-1.7 3H3.9a2 2 0 0 1-1.7-3Z M12 9v4 M12 17h.01'
};
const icon=k=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="'+icons[k]+'"/></svg>';
document.querySelectorAll('[data-i]').forEach(el=>el.innerHTML=icon(el.dataset.i));
const photos=[],desc=$('desc'),price=$('price'),board=$('board'),after=$('after');
let selected=0,boxes=[],drag=null,modified=false,version=0;
let revision=0, reading=false, assessing=false;
let batch=new AbortController();
const checking=()=>photos.some(p=>p.busy);
if(!API_URL)$('privacy').textContent='Офлайн-режим. Фото обрабатываются на устройстве.';

async function request(path,body,signal){
 const controller=new AbortController();
 const cancel=()=>controller.abort();
 const timer=setTimeout(cancel,20000);
 signal.addEventListener('abort',cancel,{once:true});
 try{
  if(!API_URL||!navigator.onLine||signal.aborted)throw new Error('offline');
  const json=!(body instanceof FormData);
  const response=await fetch(API_URL+'/api/'+path,{
   method:'POST',signal:controller.signal,
   headers:json?{'Content-Type':'application/json'}:{},
   body:json?JSON.stringify(body):body
  });
  const data=await response.json();
  if(!response.ok)throw new Error(data.error||'Ошибка сервера');
  return data;
 }finally{
  clearTimeout(timer);
  signal.removeEventListener('abort',cancel);
 }
}
function buttons(){
 const busy=reading||checking();
 $('add').disabled=photos.length>=30||reading;
 $('save').disabled=reading;
 $('check').disabled=busy||assessing;
 $('check').innerHTML=icon('shield')+(busy?'Проверяем фото…':assessing?'Оцениваем риск…':'Проверить объявление');
}
const current=()=>photos[selected];
function error(msg=''){$('error').textContent=msg;$('error').hidden=!msg}
function dialog(id,title){
 $('mt').textContent=title;
 for(const panel of ['editor','about','large'])$(panel).hidden=panel!==id;
 $('modal').showModal()
}
$('close').onclick=()=>$('modal').close();
$('help').onclick=()=>dialog('about','Как это работает');
$('zoom').onclick=()=>{$('large').src=after.toDataURL('image/jpeg',.93);dialog('large','Копия для публикации')};
function toggleMenu(show){$('menu').hidden=!show;$('sample').setAttribute('aria-expanded',show)}
$('sample').onclick=()=>toggleMenu($('menu').hidden);
document.addEventListener('click',e=>{if(!e.target.closest('#sample'))toggleMenu(false)});
document.addEventListener('keydown',e=>{if(e.key==='Escape')toggleMenu(false)});
function showCount(){$('count').textContent=desc.value.length+' / 6000'}
function assess(duplicate){
 const t=desc.value.toLowerCase().replace(/ё/g,'е')
 .replace(/(?:без|никак[а-я]*|не (?:прошу|беру|нуж[а-я]*|требую))\s+(?:предоплат|задат|аванс)[а-я]*|(?:предоплат|задат|аванс)[а-я]*\s+(?:не (?:нуж|треб|бер|прош)[а-я]*|нет)/g,'');
 const n=Number(price.value.replace(/\s/g,'')),usd=$('form').elements.unit.value==='USD';
 let score=0;const reasons=[];
 function add(points,text){score+=points;reasons.push(text)}
 if(/пред[ -]?оплат|задат(?:ок|к)|аванс|переведите.*брон/.test(t))add(60,'В описании упоминается предоплата или задаток.');
 if(/whats\s*app|ва[тц]с?[ао]п|telegram|телеграм|t\.me\/|wa\.me\//.test(t))add(20,'Для связи указан сторонний мессенджер.');
 if(/срочн|только сегодня|прямо сейчас/.test(t))add(10,'Срочность может подталкивать к быстрому решению.');
 if(n>0&&n<(usd?1150:100000))add(15,'Цена ниже условного порога демо для авто.');
 if(duplicate)add(35,'Похожее фото найдено в другом объявлении.');
 score=Math.min(100,score);
 const level=score>=65?'high':score>=35?'medium':'low';
 if(!reasons.length)reasons.push('В тексте не найдены явные признаки риска.');
 return {level,score,reasons,source:'offline'};
}
function showRisk({level,score,reasons,source}){
 $('risk').className=level;
 $('levelIcon').innerHTML=icon(level==='low'?'shield':'alert');
 $('level').textContent=({low:'Низкий',medium:'Средний',high:'Высокий'})[level]+' риск';
 $('score').textContent=score+' / 100';
 $('meter').firstChild.style.width=score+'%';
 if(!reasons.length)reasons=['Сервис не указал причин.'];
 $('reasons').replaceChildren(...reasons.map(t=>{const li=document.createElement('li');li.textContent=t;return li}));
 const label=source==='offline'?'Офлайн-режим · локальные правила':source==='rules'?'Safe Car · правила':'Safe Car · модель риска';
 $('hint').textContent=label+'. Баллы не доказывают мошенничество.';
 $('risk').hidden=false;
}
async function checkRisk(){
 const id=++revision;
 const photoDuplicate=photos.some(p=>p.duplicate);
 const body={description:desc.value.trim(),price:Number(price.value.replace(/\s/g,''))||null,
  currency:$('form').elements.unit.value,photoDuplicate};
 assessing=true;buttons();$('risk').hidden=true;$('hint').textContent='Проверяем объявление…';
 try{
  const data=await request('assess',body,batch.signal);
  if(id!==revision)return;
  if(!['low','medium','high'].includes(data.level)||!Number.isFinite(data.score)||
   data.score<0||data.score>100||!Array.isArray(data.reasons)||!data.reasons.every(t=>typeof t==='string')){
   throw new Error('Некорректная оценка');
  }
  showRisk(data);
 }catch{
  if(id===revision)showRisk(assess(photoDuplicate));
 }finally{
  if(id===revision){assessing=false;buttons()}
 }
}
function changed(){
 revision++;assessing=false;modified=true;buttons();showCount();error();$('risk').hidden=true;
 $('hint').textContent='Нажмите «Проверить объявление», чтобы обновить оценку.';
}
$('form').oninput=ev=>{if(ev.target!==$('file'))changed()};
price.oninput=()=>{price.value=price.value.replace(/\D/g,'').slice(0,12).replace(/\B(?=(\d{3})+(?!\d))/g,' ')};
function copyTo(canvas,photo){
 let {width,height}=photo.image;
 const scale=Math.min(1,2400/Math.max(width,height));
 canvas.width=Math.round(width*scale);canvas.height=Math.round(height*scale);
 const context=canvas.getContext('2d');
 context.fillStyle='#fff';context.fillRect(0,0,canvas.width,canvas.height);
 context.drawImage(photo.image,0,0,canvas.width,canvas.height);return context;
}
// Downsample the entire selection before smoothing. No full-resolution characters are composited back.
function protect(photo){
 const ctx=copyTo(after,photo);
 for(const rect of photo.boxes){
  const [x,y,w,h]=rect.map((v,i)=>v*(i%2?after.height:after.width));
  const tile=document.createElement('canvas');tile.width=5;tile.height=2;
  const c=tile.getContext('2d');c.imageSmoothingQuality='high';c.drawImage(after,x,y,w,h,0,0,5,2);
  ctx.save();ctx.beginPath();ctx.rect(x,y,w,h);ctx.clip();
  ctx.fillStyle='#9da0a6';ctx.fillRect(x,y,w,h);
  if('filter' in ctx)ctx.filter='blur('+Math.max(3,h*.19)+'px)';
  ctx.drawImage(tile,x-w*.1,y-h*.3,w*1.2,h*1.6);ctx.restore();
 }
}
function render(){
 $('amount').textContent=photos.length+' / 30';
 buttons();
 $('thumbs').replaceChildren();
 photos.forEach((p,i)=>{
  let tile=document.createElement('div');tile.className='tile'+(selected===i?' selected':'');
  tile.innerHTML='<button type="button"><img alt="Фото '+(i+1)+'"></button><button type="button" class="del" aria-label="Убрать фото '+(i+1)+'">'+icon('x')+'</button>';
  tile.querySelector('img').src=p.thumb;
  tile.firstChild.onclick=()=>{selected=i;render();if(!p.done&&!p.busy)edit()};
  tile.lastChild.onclick=()=>{photos.splice(i,1);selected=Math.max(0,Math.min(selected-(i<selected?1:0),photos.length-1));changed();render()};
  $('thumbs').append(tile)
 });
 const tile=$('thumbs').children[selected];
 if(tile)$('thumbs').scrollLeft=tile.offsetLeft-$('thumbs').firstChild.offsetLeft;
 const p=current();
 $('blank').hidden=!!p;$('output').hidden=!p;$('save').hidden=!p||!p.done;
 if(!p){$('before').removeAttribute('src');after.width=1;return}
 $('before').src=p.image.src;protect(p);
 $('edit').disabled=$('mark').disabled=p.busy;
 for(const btn of ['edit','zoom'])$(btn).classList.toggle('demo',!!p.demo);
 $('zoom').querySelector('b').textContent=p.done?'После':'Без размытия';
 $('mark').className='text'+(p.done?'':' pending');
 $('mark').innerHTML=icon(p.done?'tick':'edit')+(p.boxes.length?(p.boxes.length===1?'Номер размыт':'Размыто областей — '+p.boxes.length):p.done?'Номера нет':'Выделить номер');
 if(p.busy)$('mark').innerHTML=icon('scan')+'Ищем номера…';
 $('zoom').disabled=!p.done;
 $('states').lastElementChild.hidden=!p.done;
 const messages=[];
 const matches=photos.flatMap((item,i)=>item.duplicate?[i+1]:[]);
 if(matches.length)messages.push(photos.length===1?'Это фото уже встречалось в другом объявлении.':'Найдены совпадения для фото № '+matches.join(', ')+'.');
 if(!p.busy&&!p.done)messages.push(p.failed?'Автопоиск недоступен. Выделите номер вручную.':'Номер не найден. Проверьте фото вручную.');
 if(p.backup)messages.push('Офлайн-режим. Использована разметка примера.');
 if(photos.some(item=>!item.busy&&item.duplicate===null))messages.push('Не все фото удалось проверить на совпадения.');
 else if(!checking()&&!matches.length)messages.push('Совпадений с другими объявлениями не найдено.');
 $('photoStatus').textContent=messages.join(' ');
 $('photoStatus').className=matches.length||(!p.busy&&!p.done)?'warn':'';
}
function edit(){
 if(!current()||current().busy)return;
 boxes=current().boxes.slice();drag=null;draw();dialog('editor','Выделите госномер');
}
$('edit').onclick=$('mark').onclick=edit;
function draw(){
 const c=copyTo(board,current());
 c.strokeStyle='#12ed82';c.lineWidth=Math.max(2,board.width*.004);c.fillStyle='#14ee8444';
 for(const rect of boxes.concat(drag?[drag.rect]:[])){
  const coords=rect.map((v,i)=>v*(i%2?board.height:board.width));
  c.fillRect(...coords);c.strokeRect(...coords)
 }
 $('apply').disabled=!boxes.length;$('undo').disabled=!boxes.length;
}
function point(e){
 const r=board.getBoundingClientRect(),clamp=n=>Math.min(1,Math.max(0,n));
 return [clamp((e.clientX-r.left)/r.width),clamp((e.clientY-r.top)/r.height)]
}
board.onpointerdown=e=>{if(!e.isPrimary)return;board.setPointerCapture(e.pointerId);drag={start:point(e),rect:[0,0,0,0]}};
board.onpointermove=e=>{
 if(!drag||!e.isPrimary)return;
 const [a,b]=drag.start,[x,y]=point(e);
 drag.rect=[Math.min(a,x),Math.min(b,y),Math.abs(a-x),Math.abs(b-y)];draw()
};
board.onpointerup=e=>{if(!drag||!e.isPrimary)return;board.onpointermove(e);if(drag.rect[2]>.01&&drag.rect[3]>.01)boxes.push(drag.rect);drag=null;draw()};
board.onpointercancel=()=>{drag=null;draw()};
$('undo').onclick=()=>{boxes.pop();draw()};
function finish(list){current().boxes=list;current().done=true;$('modal').close();render();error()}
$('none').onclick=()=>finish([]);
$('apply').onclick=()=>finish(boxes);
$('save').onclick=()=>{
 if(reading||!current()?.done)return;
 const a=document.createElement('a');a.href=after.toDataURL('image/jpeg',.94);
 a.download='safe-car-'+(selected+1)+'.jpg';a.click()
};
async function loadPhoto(src,demo=false){
 const image=new Image();image.src=src;await image.decode();
 const small=document.createElement('canvas');small.width=260;small.height=204;
 const scale=Math.max(260/image.width,204/image.height),w=image.width*scale,h=image.height*scale;
 small.getContext('2d').drawImage(image,(260-w)/2,(204-h)/2,w,h);
 return {image,thumb:small.toDataURL('image/jpeg',.9),demo,done:false,busy:true,boxes:[],duplicate:null}
}
function paddedBox(rect){
 if(!Array.isArray(rect)||rect.length!==4||!rect.every(Number.isFinite))throw new Error('Рамка');
 const [x,y,w,h]=rect;
 if(x<0||y<0||x>=1||y>=1||w<=0||h<=0||w>1||h>1)throw new Error('Размер рамки');
 const left=Math.max(0,x-w*.04),top=Math.max(0,y-h*.12);
 return [left,top,Math.min(1,x+w*1.04)-left,Math.min(1,y+h*1.12)-top];
}
async function scan(photo,signal){
 // Оба запроса получают одну и ту же перерисованную копию без исходного EXIF.
 const canvas=document.createElement('canvas');
 copyTo(canvas,photo);
 const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/jpeg',.9));
 if(signal.aborted||!photos.includes(photo))return;
 const form=new FormData();
 if(blob)form.append('file',blob,'photo.jpg');
 const send=path=>blob&&blob.size<=10*1024*1024?request(path,form,signal):Promise.reject(new Error('JPEG'));
 const [detect,check]=await Promise.allSettled([send('detect'),send('photo-check')]);
 if(signal.aborted||!photos.includes(photo))return;
 if(typeof check.value?.duplicate==='boolean')photo.duplicate=check.value.duplicate;
 try{
  photo.boxes=detect.value.boxes.map(paddedBox);
 }catch{
  photo.failed=true;
  if(photo.demo){
   photo.backup=true;
   photo.boxes=photo.demo==='repeat'?[[.30,.62,.27,.105]]:[[.278,.429,.266,.116]];
  }
 }
 photo.done=photo.boxes.length>0;
 photo.busy=false;
 render();
}
async function scanBatch(items){
 const queue=items.slice(),signal=batch.signal;
 async function worker(){
  while(queue.length&&!signal.aborted){
   const p=queue.shift();
   if(photos.includes(p))await scan(p,signal);
  }
 }
 await Promise.all([worker(),worker()]);
}
function clear(){
 batch.abort();batch=new AbortController();reading=false;
 version++;photos.length=0;selected=0;desc.value='';price.value='';$('form').elements.unit.value='KGS';changed();render();
 $('large').removeAttribute('src');board.width=1;
}
async function example(kind){
 clear();const v=version;
 const high=kind==='high';
 desc.value=high?'Toyota Camry 2020. Срочно! Машина в Бишкеке у брата, я в Москве. Бронь после предоплаты на карту. Пишите в WhatsApp.':'Toyota Camry 2020. Один владелец, пробег 68 000 км. Осмотр в Бишкеке, проверка на СТО. Оплата при встрече.';
 price.value=high?'790 000':'1 650 000';showCount();
 const photo=await loadPhoto(kind==='repeat'?REPEAT_IMAGE:DEMO_IMAGE,kind);
 if(version!==v)return;
 photos.push(photo);modified=false;render();
 await scanBatch([photo]);
 if(version===v&&!modified&&current()===photo)await checkRisk();
}
$('clear').onclick=$('empty').onclick=clear;
for(const kind of ['high','low','repeat'])$(kind).onclick=()=>example(kind);
$('add').onclick=()=>$('file').click();
$('file').onchange=e=>{const list=[...e.target.files];e.target.value='';upload(list)};
$('drop').ondragover=e=>{e.preventDefault();$('drop').classList.add('drag')};
$('drop').ondragleave=()=>$('drop').classList.remove('drag');
$('drop').ondrop=e=>{e.preventDefault();$('drop').classList.remove('drag');upload([...e.dataTransfer.files])};
async function upload(files){
 if(!files.length||reading)return;
 if(files.some(f=>f.size>10*1024*1024))return error('Размер каждого фото должен быть до 10 МБ.');
 const replace=photos[0]?.demo;
 if(files.length+(replace?0:photos.length)>30)return error('В объявлении может быть до 30 фото.');
 const v=++version,loaded=[];
 reading=true;buttons();error();
 try{
 for(const f of files){
  if(!['image/jpeg','image/png','image/webp'].includes(f.type))return error('Выберите JPG, PNG или WEBP.');
  try{
   const url=URL.createObjectURL(f);
   try{
    const im=new Image();im.src=url;await im.decode();
    const frame=document.createElement('canvas');copyTo(frame,{image:im});
    loaded.push(await loadPhoto(frame.toDataURL('image/jpeg',.97)));
   }finally{URL.revokeObjectURL(url)}
  }catch{return error('Не удалось открыть фото. Выберите другой файл.')}
  if(version!==v)return;
 }
 }finally{if(v===version){reading=false;buttons()}}
 if(replace){
  batch.abort();batch=new AbortController();photos.length=0;
  if(!modified){desc.value='';price.value=''}
 }
 selected=photos.length;photos.push(...loaded);changed();render();
 await scanBatch(loaded);
 if(version===v&&current()&&!current().done&&!current().busy&&!$('modal').open)edit()
}
$('form').onsubmit=async e=>{
 e.preventDefault();error();
 if(reading||checking()||assessing)return;
 if(!photos.length)return error('Сначала добавьте фото автомобиля.');
 if(!desc.value.trim())return error('Добавьте описание объявления.');
 if(price.value&&!Number(price.value.replace(/\s/g,'')))return error('Введите цену больше нуля или оставьте поле пустым.');
 const pending=photos.findIndex(p=>!p.done);
 if(pending!==-1){selected=pending;render();edit();return}
 await checkRisk();
 if($('risk').hidden)return;
 $('result').animate([{opacity:.55},{opacity:1}],{duration:360});
 if(innerWidth<=850)$('result').scrollIntoView({behavior:'smooth',block:'start'});
};
example('high');
