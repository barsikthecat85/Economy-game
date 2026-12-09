// Network adapter for the existing GAME-15 terminal; no economic logic.
(()=>{
const mountPath=new URL(document.currentScript.src).pathname.replace(/\/terminal18\.js$/,'');
const apiBase=mountPath+'/api/v2';
const storageNamespace=mountPath?'economy-r18-economy':'economy-r18';
const root=document.getElementById('network-context');
if(!root)return;
const ctx=JSON.parse(root.dataset.context), message=document.getElementById('network-message'),form=document.getElementById('network-form'),retry=document.getElementById('network-retry');
let key=null,busy=false;
function status(s){message.textContent=s}
async function request(path,data){
 const opts={credentials:'same-origin',cache:'no-store'};
 if(data!==undefined){opts.method='POST';opts.headers={'Content-Type':'application/json','X-Economy-Action':'1'};opts.body=JSON.stringify(data)}
 let response;try{response=await fetch(apiBase+path,opts)}catch{throw new Error('Связь потеряна. Повторите отправку.')}
 if(!response.ok){const e=new Error('Запрос отклонён: '+response.status);e.code=response.status;throw e}
 return response.json();
}
function pending(){if(!key)return null;try{return JSON.parse(sessionStorage.getItem(key))}catch{return null}}
function sync(){if(retry)retry.hidden=!pending();if(form)form.querySelector('button[type=submit]').disabled=busy||!key||!!pending()}
function reload(){location.reload()}
async function send(data){
 if(busy||!key)return;
 busy=true;sync();if(retry)retry.disabled=true;
 try{await request('/campaigns/'+ctx.id+'/decisions',data);sessionStorage.removeItem(key);location.hash='journal';reload()}
 catch(e){if(e.code&&e.code<500&&e.code!==401&&e.code!==429)sessionStorage.removeItem(key);status(e.message)}
 finally{busy=false;if(retry)retry.disabled=false;sync()}
}
document.getElementById('network-refresh').onclick=reload;
if(form){sync();form.onsubmit=ev=>{
 ev.preventDefault();if(busy||!key||pending())return;
 const f=new FormData(form);let decision=null;
 if(ctx.role==='cb'){const rate=f.get('rate');decision={rate:rate===null||rate===''?null:Number(rate),emergency:f.get('emergency')!==null}}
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
request('/me').then(u=>{key=storageNamespace+':'+u.login+':'+ctx.id;sync()}).catch(e=>status(e.message));
})();
