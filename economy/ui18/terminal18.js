// Network adapter for the existing GAME-15 terminal; no economic logic.
(()=>{
const mountPath=new URL(document.currentScript.src).pathname.replace(/\/terminal18\.js$/,'');
const apiBase=mountPath+'/api/v2';
const storageNamespace=mountPath?'economy-r18-economy':'economy-r18';
const root=document.getElementById('network-context');
if(!root)return;
const ctx=JSON.parse(root.dataset.context), message=document.getElementById('network-message'),form=document.getElementById('network-form'),retry=document.getElementById('network-retry');
let key=null,busy=false,draftKey=null;
const solo=document.body.classList.contains('desk21'),advance=document.getElementById('desk-advance'),rateInput=document.getElementById('desk-rate-input');
function status(s){message.textContent=s}
async function request(path,data){
 const opts={credentials:'same-origin',cache:'no-store'};
 if(data!==undefined){opts.method='POST';opts.headers={'Content-Type':'application/json','X-Economy-Action':'1'};opts.body=JSON.stringify(data)}
 let response;try{response=await fetch(apiBase+path,opts)}catch{throw new Error('Связь потеряна. Повторите отправку.')}
 if(!response.ok){const e=new Error('Запрос отклонён: '+response.status);e.code=response.status;throw e}
 return response.json();
}
function pending(){if(!key)return null;try{return JSON.parse(sessionStorage.getItem(key))}catch{return null}}
function sync(){if(retry)retry.hidden=!pending();if(form)form.querySelector('button[type=submit]').disabled=busy||!key||!!pending();if(advance)advance.disabled=busy||!key||!!pending()}
function reload(){location.reload()}
async function send(data){
 if(busy||!key)return;
 busy=true;sync();if(retry)retry.disabled=true;
 try{await request('/campaigns/'+ctx.id+'/decisions',data);sessionStorage.removeItem(key);if(solo){if(ctx.role==='cb'&&data.move.decision.rate!==null&&draftKey)try{localStorage.removeItem(draftKey)}catch{};sessionStorage.setItem(key+':notice','Ход сохранён. Итоги опубликованы на рабочем столе.');location.hash='overview'}else location.hash='journal';reload()}
 catch(e){if(e.code&&e.code<500&&e.code!==401&&e.code!==429)sessionStorage.removeItem(key);status(e.message)}
 finally{busy=false;if(retry)retry.disabled=false;sync()}
}
document.getElementById('network-refresh').onclick=reload;
if(form){sync();form.onsubmit=ev=>{
 ev.preventDefault();if(busy||!key||pending())return;
 const f=new FormData(form);let decision=null;
 if(ctx.role==='cb'){const rate=f.get('rate');const emergency=f.get('emergency')!==null;const eligible=!solo||!rateInput||!form.querySelector('[name=emergency]')||emergency;decision={rate:!eligible||rate===null||rate===''?null:Number(rate),emergency};if(solo&&emergency&&decision.rate===null){status('Укажите предложение ставки для внеочередного заседания.');return}}
 else{const entries=Object.keys(ctx.fiscal).filter(k=>f.get(k)!==null&&f.get(k)!=='');if(entries.length){decision={...ctx.fiscal};for(const k of entries)decision[k]=Number(f.get(k))}}
 const orders=[];for(let i=0;i<4;i++){const kind=f.get('kind'+i);if(kind)orders.push({kind,amount:Number(f.get('amount'+i)),target:f.get('target'+i)||null})}
 const data={request_id:crypto.randomUUID(),revision:ctx.revision,move:{decision,orders}};
 try{sessionStorage.setItem(key,JSON.stringify(data));send(data)}catch{status('Локальное хранилище недоступно; отправка отменена.')}
}}
if(retry)retry.onclick=()=>{const p=pending();if(p)send(p)};
const observe=document.getElementById('network-observe');
if(observe){
 let requestId=crypto.randomUUID();
 observe.onclick=async()=>{if(busy)return;busy=true;observe.disabled=true;try{
  await request('/campaigns/'+ctx.id+'/observe',{revision:ctx.revision,request_id:requestId});reload()
 }catch(e){status(e.message);busy=false;observe.disabled=false;if(e.code===409)status('Ход уже изменился или недоступен. Обновите состояние.')}};
}
const renew=document.getElementById('network-renew');
if(renew)renew.onclick=async()=>{if(busy)return;busy=true;renew.disabled=true;try{await request('/campaigns/'+ctx.id+'/renew',{revision:ctx.revision,deadline:ctx.decision_until});reload()}catch(e){status(e.message);busy=false;renew.disabled=false}};
if(solo){
 // The dashboard and decision desk are both visible on the main screen.
 const deskPanel=()=>{if(!location.hash||location.hash==='#overview')document.getElementById('decision').hidden=false};
 window.addEventListener('hashchange',deskPanel);deskPanel();
 if(rateInput){
  const ds=document.getElementById('desk-draft-status');
  const val=()=>Number(rateInput.value);
  const valid=()=>rateInput.value!==''&&Number.isFinite(val())&&val()>=1&&val()<=35;
  document.querySelectorAll('[data-rate-step]').forEach(b=>b.onclick=()=>{const n=valid()?val():Number(rateInput.dataset.current);rateInput.value=(Math.min(35,Math.max(1,n+Number(b.dataset.rateStep)))).toFixed(2)});
  document.getElementById('desk-save-rate').onclick=()=>{if(!draftKey||!valid()){ds.textContent='Укажите ставку от 1 до 35%.';return}try{localStorage.setItem(draftKey,String(val()));ds.textContent='Черновик '+val()+'% сохранён в этом браузере. На заседании подтвердите его отправку.'}catch{ds.textContent='Хранилище браузера недоступно.'}};
  document.getElementById('desk-clear-rate').onclick=()=>{rateInput.value='';if(draftKey)try{localStorage.removeItem(draftKey)}catch{};ds.textContent='Черновик очищен.'};
 }
 document.querySelectorAll('.desk-tool').forEach(b=>b.onclick=()=>{
  const free=Array.from(form.querySelectorAll('.slot')).find(s=>!s.querySelector('select').value);
  if(!free){status('Все четыре слота заняты. Освободите один из них.');return}
  const select=free.querySelector('select');select.value=b.dataset.tool;select.dispatchEvent(new Event('change'));
  const amount=free.querySelector('input');const target=free.querySelectorAll('select')[1];(target.disabled?amount:target).focus();free.scrollIntoView({block:'nearest'});
  status('Инструмент добавлен в заявку. Уточните параметры и подайте решение.');
 });
 const hasInput=()=>{if(!form)return false;const f=new FormData(form);return Array.from(f.entries()).some(([k,v])=>v!==''&&(k==='rate'||k==='emergency'||k.startsWith('kind')||Object.hasOwn(ctx.fiscal||{},k)))};
 const kinds=new Set(['key_rate_decision','cpi_yoy','budget','bank_capital_ratio','quarter_growth_proxy','external_crisis_notice','usd_close','daily_auction_result','ofz_auction_result','supply_notice','supply_shock_notice','supply_report']);
 const pubKeys=s=>new Set(s.publications.filter(p=>kinds.has(p.kind)).map(p=>p.kind+':'+p.period+':'+p.due));
 const orderKeys=s=>JSON.stringify(s.authority.pending_orders.map(o=>[o.id,o.status,o.actual]));
 const marketMove=(a,b)=>Math.abs(b.usd_indicative/a.usd_indicative-1)>=.01||Math.abs(b.indicative_market.stock_index/a.indicative_market.stock_index-1)>=.01||Math.abs(b.indicative_market.yield_10y-a.indicative_market.yield_10y)>=.25;
 if(advance)advance.onclick=async()=>{
  if(busy||!key||pending())return;
  if(hasInput()){status('Сначала подайте или очистите заполненные решения.');return}
  busy=true;sync();let count=0,reason='';
  try{
   let g=await request('/campaigns/'+ctx.id);
   if(g.revision!==ctx.revision)throw new Error('Состояние изменилось. Обновите игру.');
   while(count<6){
    const s=g.state;
    if(s.finished||!s.office_active){reason='кампания или полномочия завершены';break}
    if(s.meeting||s.crisis){reason=s.meeting?'заседание ЦБ':'кризисный режим';break}
    const data={request_id:crypto.randomUUID(),revision:g.revision,move:{decision:ctx.role==='cb'?{rate:null,emergency:false}:null,orders:[]}};
    sessionStorage.setItem(key,JSON.stringify(data));
    const receipt=await request('/campaigns/'+ctx.id+'/decisions',data);
    sessionStorage.removeItem(key);
    if(receipt.outcome!=='COMMITTED')throw new Error('Ход не завершён.');
    count++;
    g=await request('/campaigns/'+ctx.id);const t=g.state;
    const known=pubKeys(s),fresh=Array.from(pubKeys(t)).some(p=>!known.has(p));
    if(t.finished||!t.office_active||t.meeting||t.crisis||fresh||orderKeys(s)!==orderKeys(t)||marketMove(s,t)){
     reason=t.finished||!t.office_active?'кампания или полномочия завершены':t.meeting?'заседание ЦБ':t.crisis?'кризисный режим':fresh?'новая ключевая публикация':orderKeys(s)!==orderKeys(t)?'изменился статус заявки':'заметное движение рынка';break
    }
   }
   if(!count){status('Переход остановлен: '+reason+'. Примите решение вручную.');return}
   sessionStorage.setItem(key+':notice','Выполнено ходов: '+count+'. Остановка: '+(reason||'лимит шести ходов')+'.');
   location.hash='overview';reload();
  }catch(e){if(e.code&&e.code<500&&e.code!==401&&e.code!==429)sessionStorage.removeItem(key);status(e.message+' Переход остановлен. '+(pending()?'Повторите сохранённый запрос.':'Обновите состояние.'))}
  finally{busy=false;sync()}
 };
}
request('/me').then(u=>{
 key=storageNamespace+':'+u.login+':'+ctx.id;draftKey=key+':rate-draft';
 if(solo){const notice=sessionStorage.getItem(key+':notice');if(notice){status(notice);sessionStorage.removeItem(key+':notice')}}
 if(rateInput){try{const d=localStorage.getItem(draftKey);if(d!==null&&Number(d)>=1&&Number(d)<=35){rateInput.value=d;document.getElementById('desk-draft-status').textContent='Загружен черновик '+d+'%. Для отправки требуется ваше действие.'}}catch{}}
 sync()
}).catch(e=>status(e.message));
})();
