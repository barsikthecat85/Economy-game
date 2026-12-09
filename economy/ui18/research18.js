'use strict';
// Both root and /economy/ mounts derive the fixed API base from this script URL.
const mountPath=new URL(document.currentScript.src).pathname.replace(/\/research18\.js$/,'');
const apiBase=mountPath+'/api/v2';
const storageNamespace=mountPath?'economy-r18-economy':'economy-r18';
const $=id=>document.getElementById(id);
const soloMode=document.body.dataset.mode==='solo';
const createKeySuffix=soloMode?'-create-solo:':'-create:';
let login=null,game=null,busy=false,helpSource=null;
const roles={cb:'Председатель ЦБ',fin:'Министр финансов'};
const fiscal={
spending_adjustment:'Расходы на экономику',tax_adjustment:'Налоговая нагрузка',fund_draw:'Использование ФНБ',long_share:'Доля длинных ОФЗ',recap_budget:'Докапитализация банков',
vat_delta:'НДС',cit_delta:'Налог на прибыль',pit_delta:'НДФЛ',extraction_delta:'Налог на добычу',pension_delta:'Пенсии',region_transfer:'Трансферты регионам',defense_delta:'Оборонные расходы',social_delta:'Социальные расходы'};
const fiscalLimits={spending_adjustment:[-.4,.4],tax_adjustment:[-2,2],fund_draw:[0,.5],long_share:[0,1],recap_budget:[0,1],vat_delta:[-3,3],cit_delta:[-3,3],pit_delta:[-2,2],extraction_delta:[-.2,.2],pension_delta:[-.03,.05],region_transfer:[-.15,.15],defense_delta:[-.1,.1],social_delta:[-.1,.1]};
function el(tag,text){const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);return n}
function show(message){$('message').textContent=message}
function help(title,body){const b=el('button','ⓘ');b.type='button';b.className='info';b.setAttribute('aria-label','Справка: '+title);b.onclick=()=>{helpSource=b;$('help-title').textContent=title;$('help-body').textContent=body;$('help').showModal()};return b}
if(soloMode)$('solo-help').append(help('Одиночная игра','Вы управляете одним ведомством. Другое действует самостоятельно по опубликованным данным. События и кризисы возникают по ходу игры. Партия сохраняется после каждого хода; срок между ходами не ограничен.'));
$('help-close').onclick=()=>$('help').close();$('help').onclose=()=>helpSource?.focus();
async function api(path,body){
 const opts={credentials:'same-origin',cache:'no-store'};
 if(body!==undefined){opts.method='POST';opts.headers={'Content-Type':'application/json','X-Economy-Action':'1'};opts.body=JSON.stringify(body)}
 let r;try{r=await fetch(apiBase+path,opts)}catch{throw new Error('Связь потеряна. Повторите запрос.')}if(!r.ok){const e=new Error('Ошибка '+r.status);e.status=r.status;try{e.message=(await r.json()).detail||e.message}catch{}throw e}
 return r.status===204?null:r.json();
}
async function run(fn){if(busy)return;busy=true;const controls=Array.from(document.querySelectorAll('button:not(:disabled)'));controls.forEach(e=>e.disabled=true);document.querySelector('main').setAttribute('aria-busy','true');try{await fn()}catch(e){show(e.message||'Ошибка связи');if(e.status===401){login=null;game=null;displayAuth()}}finally{controls.forEach(e=>{if(e.isConnected)e.disabled=false});busy=false;document.querySelector('main').setAttribute('aria-busy','false')}}
function displayAuth(){ $('identity').textContent=login||'';$('auth').hidden=!!login;$('lobby').hidden=!login;$('game').hidden=true }
function uuid(){return crypto.randomUUID()}
function pendingKey(){return storageNamespace+':'+login+':'+game.id}
function readPending(){try{return JSON.parse(sessionStorage.getItem(pendingKey()))}catch{return null}}
function storePending(body){sessionStorage.setItem(pendingKey(),JSON.stringify(body))}
function clearPending(){sessionStorage.removeItem(pendingKey())}
async function list(){game=null;displayAuth();const data=await api('/campaigns');const list=$('campaign-list');list.replaceChildren();const campaigns=data.campaigns.filter(c=>c.mode===(soloMode?'solo':'cooperative'));if(!campaigns.length)list.append(el('p',soloMode?'Нет сохранённых игр':'Нет кампаний'));for(const c of campaigns){const row=el('div');row.className='game-row';row.append(el('span',c.name+' · '+roles[c.role]+' · '+(c.waiting?'Ожидает принятия':'Ход '+c.revision)));const b=el('button',soloMode?'Продолжить':'Открыть');b.onclick=()=>run(()=>open(c.id));row.append(b);list.append(row)}}
async function open(id){game=await api('/campaigns/'+encodeURIComponent(id));if(soloMode&&game.mode==='solo'){location.assign(apiBase+'/campaigns/'+encodeURIComponent(id)+'/terminal');return}render()}
function inputField(name,label,value,min,max,body){const l=el('label',label);if(body)l.append(help(label,body));const i=el('input');i.name=name;i.type='number';i.step='any';if(value!==null)i.value=String(value);if(min!==undefined)i.min=min;if(max!==undefined)i.max=max;l.append(i);return l}
function selectField(name,label,options){const l=el('label',label),s=el('select');s.name=name;for(const [v,t] of options){const o=el('option',t);o.value=v;s.append(o)}l.append(s);return [l,s]}
function makeOrder(s,index){
 const row=el('div');row.className='order';const acts=s.context_help.actions;
 const [kl,k]=selectField('kind'+index,'Инструмент',[['','Нет заявки'],...Object.entries(acts).map(([v,t])=>[v,t.label])]);
 const al=inputField('amount'+index,'Объём',0);const a=al.querySelector('input');
 const [tl,t]=selectField('target'+index,'Объект',[['','Без объекта']]);const hint=help('Инструмент','Выберите инструмент');kl.insertBefore(hint,k);
 function sync(){const x=acts[k.value];a.disabled=!x;t.disabled=!x||x.target==='none';t.replaceChildren();const blank=el('option','Без объекта');blank.value='';t.append(blank);if(!x)return;a.min=x.min;a.max=x.max;a.value=String(x.min>0?x.min:0);for(const v of s.targets[x.target]||[]){const o=el('option',v);o.value=v;t.append(o)}hint.onclick=()=>{helpSource=hint;$('help-title').textContent=x.label;$('help-body').textContent=x.help+' Ресурс: '+x.staff_cost+'; рассмотрение: '+x.review_days+' дн.';$('help').showModal()}}
 k.onchange=sync;sync();row.append(kl,al,tl);return row;
}
function jsonReport(root,items){root.replaceChildren();for(const [title,content] of items){const d=el('details');d.append(el('summary',title),el('pre',JSON.stringify(content,null,2)));root.append(d)}}
function render(){
 $('lobby').hidden=true;$('game').hidden=false;$('game-title').textContent=game.name;$('role').textContent=roles[game.role];$('turn').textContent='Ход '+game.revision;
 const invitations={PENDING:'Ожидание согласия приглашённого игрока',DECLINED:'Приглашение отклонено',CANCELLED:'Приглашение отменено',EXPIRED:'Срок приглашения истёк'};
 $('accept').hidden=game.invite_status!=='PENDING'||game.owner;$('decline').hidden=game.invite_status!=='PENDING'||game.owner;$('cancel-invite').hidden=game.invite_status!=='PENDING'||!game.owner;
 $('terminal-link').hidden=game.waiting;$('terminal-link').href=apiBase+'/campaigns/'+encodeURIComponent(game.id)+'/terminal';
 $('active').hidden=game.waiting;$('barrier').textContent=game.waiting?invitations[game.invite_status]||'Ожидание':'';
 if(game.waiting)return;
 const s=game.state, p=readPending();
 $('turn').textContent='Ход '+s.revision+' · '+s.date+' → '+s.next_date+(s.crisis?' · Кризисный режим':'');
 $('barrier').textContent=s.submitted?'Ваше решение сохранено. Ожидается партнёр.':s.finished?'Кампания завершена.':!s.office_active?'Полномочия прекращены.':'Ожидается ваше решение.';
 $('decision-info').textContent='Доступный ресурс: '+s.authority.staff_remaining+'. Все ограничения проверяет сервер.';
 if(game.deadline_expired&&!s.finished)$('barrier').textContent='Срок истёк. Согласуйте продление в полном штабе.';
 if(s.observation_only)$('barrier').textContent=(game.mode==='solo'?'Ваши полномочия прекращены.':'Оба игрока утратили полномочия.')+' Продолжить наблюдение можно в полном штабе.';
 const can=!s.submitted&&!s.finished&&s.office_active&&!game.deadline_expired;
 $('move-form').hidden=!can;$('retry').hidden=!p;
 const kpi=$('metrics');kpi.replaceChildren();
 const metrics=[['Ключевая ставка, %',s.announced_rate,'announced_rate'],['USD/RUB',s.usd_indicative,'usd_indicative'],['Капитализация / ВВП, %',s.capitalization.capitalization_gdp_pct,'capitalization_gdp_pct'],['Ресурс ведомства',s.authority.staff_remaining,'staff_remaining']];
 for(const [label,value,key] of metrics){const box=el('article');box.className='kpi';box.append(el('span',label),help(label,s.context_help.metrics[key]?.help||'Игровой показатель, не фактическая статистика.'),el('strong',typeof value==='number'?value.toFixed(2):value));kpi.append(box)}
 const fields=$('decision-fields');fields.replaceChildren();
 if(game.role==='cb'&&(s.meeting||s.emergency_available)){fields.append(inputField('rate','Предложение по ставке, %',null,1,35,'Решение принимается советом, а не единолично.'));if(!s.meeting){const l=el('label','Внеочередное заседание '),c=el('input');c.type='checkbox';c.name='emergency';l.append(c,help('Внеочередное заседание','Доступно только в кризис, требует предложения ставки.'));fields.append(l)}}
 if(game.role==='fin'){for(const [k,n] of Object.entries(fiscal)){const [lo,hi]=fiscalLimits[k];fields.append(inputField(k,n,null,lo,hi,'Изменение месячного пакета, требует согласования. Пустое поле сохраняет текущую заявку. '+(k==='long_share'?'Доля 0–1.':k.includes('vat')||k.includes('cit')||k.includes('pit')||k==='tax_adjustment'?'Процентные пункты.':'Трлн ₽.')))}}
 const orders=$('orders');orders.replaceChildren();for(let i=0;i<4;i++)orders.append(makeOrder(s,i));
 jsonReport($('public-report'),[['Новости',s.news],['Опубликованные показатели',s.publications],['Рынки',s.indicative_market],['Кризис',s.external_crisis],['Общество',s.society]]);
 jsonReport($('private-report'),[['Решения ведомства',s.authority.pending_orders],['Прогнозы',s.advisors.forecasts],['Рекомендации',s.advisors.recommendations],['Расследования',s.advisors.investigations],['Моя заявка',s.own_pending]]);
}
async function submitStored(body){const id=game.id;try{const receipt=await api('/campaigns/'+id+'/decisions',body);clearPending();await open(id);show(receipt.outcome==='PENDING'?'Решение сохранено. Ожидается партнёр.':'Ход исполнен.')}catch(e){if(e.status&&e.status<500&&e.status!==401&&e.status!==429){clearPending();$('retry').hidden=true}throw e}}
$('auth-form').onsubmit=ev=>{ev.preventDefault();run(async()=>{const f=new FormData(ev.target);const u=await api('/'+ev.submitter.value,{login:f.get('login'),password:f.get('password')});login=u.login;ev.target.reset();await list();show('Вход выполнен')})};
$('refresh-list').onclick=()=>run(list);
$('logout').onclick=()=>run(async()=>{await api('/logout',{});for(const k of Object.keys(sessionStorage))if(k.startsWith(storageNamespace+':'+login+':')||k===storageNamespace+'-create:'+login||k===storageNamespace+'-create-solo:'+login)sessionStorage.removeItem(k);login=null;game=null;displayAuth();show('Вы вышли')});
$('create-form').onsubmit=ev=>{ev.preventDefault();run(async()=>{const f=new FormData(ev.target);const values=Object.fromEntries(f);const key=storageNamespace+createKeySuffix+login;let p=null;try{p=JSON.parse(sessionStorage.getItem(key))}catch{}const request=p&&JSON.stringify(p.values)===JSON.stringify(values)?p.request:uuid();sessionStorage.setItem(key,JSON.stringify({values,request}));const c=await api(soloMode?'/solo':'/campaigns',{request_id:request,...values});sessionStorage.removeItem(key);await open(c.id);show(soloMode?'Игра начата.':'Приглашение создано')})};
$('back').onclick=()=>run(list);
$('refresh-game').onclick=()=>run(()=>open(game.id));
$('accept').onclick=()=>run(async()=>{await api('/campaigns/'+game.id+'/accept',{});await open(game.id);show('Приглашение принято')});
for(const [id,action] of [['decline','decline'],['cancel-invite','cancel']])$(id).onclick=()=>run(async()=>{await api('/campaigns/'+game.id+'/invitation',{action});await open(game.id)});
$('retry').onclick=()=>run(async()=>{const p=readPending();if(p)await submitStored(p)});
$('move-form').onsubmit=ev=>{ev.preventDefault();run(async()=>{
 if(readPending()){show('Сначала повторите предыдущий запрос или обновите состояние');return}
 const f=new FormData(ev.target);const s=game.state;let decision=null;
 if(game.role==='cb'){const rate=f.get('rate');decision={rate:rate===null||rate===''?null:Number(rate),emergency:f.get('emergency')!==null}}
 else{const entries=Object.keys(fiscal).filter(k=>f.get(k)!==null&&f.get(k)!=='');if(entries.length){decision={...s.current_fiscal_proposal};for(const k of entries)decision[k]=Number(f.get(k))}}
 const orders=[];for(let i=0;i<4;i++){const kind=f.get('kind'+i);if(kind)orders.push({kind,amount:Number(f.get('amount'+i)),target:f.get('target'+i)||null})}
 const body={request_id:uuid(),revision:s.revision,move:{decision,orders}};storePending(body);$('retry').hidden=false;await submitStored(body);
})};
run(async()=>{try{login=(await api('/me')).login;await list()}catch(e){if(e.status!==401)throw e;displayAuth()}});
