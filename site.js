'use strict';
const $=s=>document.querySelector(s);
const fmt=code=>code.slice(0,4)+' '+code.slice(4);
const time=v=>new Date(v).toLocaleString('en-US',{month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short'});
const tel=p=>'+1 ('+p.slice(2,5)+') '+p.slice(5,8)+'-'+p.slice(8);
function el(tag,text,cls){let e=document.createElement(tag);if(text)e.textContent=text;if(cls)e.className=cls;return e}
async function api(route,data={}){
  const r=await fetch('/'+route,{method:'POST',headers:{'Content-Type':'application/json','X-Relay':'1'},body:JSON.stringify(data)}).catch(()=>{throw Error('Tracking is offline. Reopen Relay to try again.')});
  const d=await r.json();if(!r.ok)throw Error(d.error||'Service unavailable. Please retry.');return d
}
let config={};
function setupVoice(c){
  const slot=$('#widget'),number=$('#number');
  number.replaceChildren();
  if(c.phone){const link=el('a','Call '+tel(c.phone),'link');link.href='tel:'+c.phone;number.append(link)}
  if(slot.querySelector('bolna-widget'))return;
  function offline(msg){
    const s=el('span',msg+' ');
    const retry=el('button','Check again','link');retry.onclick=refreshConfig;s.append(retry);slot.replaceChildren(s)
  }
  if(!c.online)return offline('Voice support is offline. You can still send a message.');
  const w=el('bolna-widget');
  for(const [name,value] of Object.entries({'agent-id':c.agent,'public-key':c.widget,heading:'Call Relay',subheading:'Start a browser call',color:'#222524',variant:'card',theme:'light'}))w.setAttribute(name,value);
  slot.replaceChildren(w);
  if(!customElements.get('bolna-widget')){
    const script=document.createElement('script');
    script.src='https://cdn.jsdelivr.net/gh/bolna-ai/web-call@v3.2.0/dist/bolna-widget.min.js';
    script.async=true;script.onerror=()=>offline('The call button could not load.');document.head.append(script);
    setTimeout(()=>{if(!customElements.get('bolna-widget'))offline('The call button could not load.')},9000)
  }
}
let firstCheck=Date.now();
async function refreshConfig(){
  try{config=await api('config')}catch{config={}}
  if(Array.isArray(config.samples)){
    const old=sampleCodes.join();
    sampleCodes.splice(0,sampleCodes.length,...config.samples.map(s=>s.code));
    if(old!==sampleCodes.join()){
      paintBookmarks();
      if(!turns.length&&!send.disabled)samples()
    }
  }
  if(!config.connected && config.tunnel && Date.now()-firstCheck<15000){
    setTimeout(refreshConfig,1600);return
  }
  setupVoice(config)
}
window.addEventListener('DOMContentLoaded',()=>{refreshConfig();setInterval(refreshConfig,60000)});
const form=$('#chat'),field=$('#message'),log=$('#messages'),quick=$('#quick'),send=form.querySelector('button');
let turns=[],epoch=0,activeCode='';
function down(){log.scrollTop=log.scrollHeight}
function bubble(text,who='relay'){
  const row=el('div','','row '+who);
  if(who==='relay'){
    const mark=el('img');mark.src='/brand.svg';mark.alt='Relay';row.append(mark)
  }
  const body=el('div',text,'bubble');
  row.append(body);log.append(row);down();return body
}
function historyView(order,open){
  const details=el('details'),list=el('ol');
  details.append(el('summary','Scan history · '+fmt(order.code)));
  details.append(el('div',order.origin+' → '+order.destination,'route'));
  for(const scan of order.history){
    const item=el('li');
    item.append(el('strong',scan.status),document.createTextNode(' · '+scan.city),el('span',scan.local_time||time(scan.at)));
    list.append(item)
  }
  details.append(list);details.open=open;
  details.ontoggle=()=>{if(details.open)details.scrollIntoView({block:'nearest'})};
  return details
}
const prettyDate=iso=>iso?new Date(iso+'T12:00:00').toLocaleDateString('en-US',{month:'short',day:'numeric',year:'numeric'}):'Not recorded';
function detailsPage(o){
  const p=o?.freight,content=$('#sheet-content'),facts=$('#facts');
  displayShipment(o);content.replaceChildren();facts.replaceChildren();
  if(!p)return;
  const scan=o.history[0],delivered=Boolean(p.delivered);
  $('#ship-title').textContent=p.mode+' · '+fmt(o.code);
  const last=delivered?'Delivered':scan.status==='Delayed'?'Revised delivery':'Expected delivery';
  content.append(el('div',p.mode+' freight · '+fmt(o.code),'sheet-code'),el('h2',o.origin+' → '+o.destination,'path'));
  const schedule=el('div',null,'schedule');
  for(const [label,value] of [['Shipped',p.start],[last,p.end]]){
    const part=el('div');part.append(el('span',label),el('strong',prettyDate(value)));schedule.append(part)
  }
  content.append(schedule);
  if(p.original_eta&&p.original_eta!==p.end&&p.end){
    const days=Math.round((Date.parse(p.end)-Date.parse(p.original_eta))/86400000);
    const change=Math.abs(days)+' day'+(Math.abs(days)===1?'':'s')+(days>0?' later':' earlier');
    content.append(el('div',change+' than the original '+prettyDate(p.original_eta)+' estimate.','date-change'));
  }
  facts.append(el('p',p.movement));
  const list=el('dl');
  const add=(label,value)=>{
    if(value===undefined||value===null||value==='')return;
    list.append(el('dt',label),el('dd',String(value)))
  };
  add('Status',scan.status);
  if(p.original_eta&&p.original_eta!==p.end)add('Original estimate',prettyDate(p.original_eta));
  if(p.days!=null)add(delivered?'Transit time':'Estimated transit',p.days+' calendar day'+(p.days===1?'':'s'));
  add('Next stop',p.next);
  add('Carrier',p.carrier);add('Service',p.service);
  add(p.vehicle,p.reference);add('Voyage',p.voyage);add('Container',p.container);
  add(p.mode==='Sea'?'Bill of lading':'Air waybill',p.waybill);
  add('Departure terminal',p.gateway);add('Arrival terminal',p.arrival);
  add('Terminal ETA',p.hub_time);
  add('Contents',p.goods);add('Packages',p.quantity+' '+p.unit+(p.quantity===1?'':'s'));
  add('Total weight',p.kg+' kg');add('Handling',p.handling);
  if(scan.note)add('Latest note',scan.note);
  facts.append(list);
}

function suggestions(prompts){
  quick.replaceChildren();
  for(const [label,msg] of prompts){
    const b=el('button',label,'chip');b.type='button';b.addEventListener('click',()=>submit(msg));quick.append(b)
  }
}
function samples(){
  suggestions((config.samples||[]).slice(0,3).map(s=>[s.mode+' · '+fmt(s.code),fmt(s.code)]))
}
function reset(){
  epoch++;detailsPage(null);turns=[];activeCode='';log.replaceChildren();form.reset();send.disabled=false;
  $('#library-button').disabled=false;
  field.placeholder='Tracking code or question';
  bubble('Hi, I’m Relay. Send your tracking code and ask me about your shipment.');
  samples();
  if(location.hash)history.replaceState(null,'','/');
}
async function submit(msg){
  msg=msg.trim();if(!msg||send.disabled)return;
  const session=epoch;send.disabled=true;quick.replaceChildren();field.value='';
  $('#shipment').inert=true;$('#library-button').disabled=true;
  bubble(msg,'user');const pending=bubble('Checking…');pending.classList.add('pending');
  try{
    const context=turns.length>=23&&activeCode?[activeCode]:turns.slice(-22);
    const answer=await api('message',{turns:[...context,msg]});
    if(session!==epoch)return;
    pending.parentElement.remove();
    const body=bubble(answer.reply);
    turns=[...context,msg];
    detailsPage(answer.shipment);
    if(answer.shipment){
      activeCode=answer.shipment.code;
      field.placeholder='Ask about '+fmt(activeCode);
      const topics=answer.topics||[];
      if(topics.includes('map')&&answer.shipment.freight)sheetView('map');
      const state=answer.shipment.history[0]?.status;
      const historyRequested=topics.includes('history');
      if(state&&(historyRequested||topics.some(v=>['status','last_scan'].includes(v))))body.append(historyView(answer.shipment,historyRequested));
      const p=answer.shipment.freight;
      const choices=[
        ...(answer.shipment.history.length>1?[['scan_change','What changed?','What changed since the previous scan?']]:[]),
        ...(state==='Delayed'?[['delay','Why the delay?','Why is it delayed?']]:[]),
        ...(state==='Delivered'?[['dropoff','Where was it left?','Where did the driver leave it?']]:[]),
        ['dates','Start & end dates','What are the start and end dates?'],
        ...(p?.mode==='Sea'?[['equipment','Vessel & voyage','What ship and voyage is it on?']]:[]),
        ...(p?.mode==='Air'?[['equipment','Flight number','Which flight is it on?']]:[]),
        ['mode','Transport mode','How is it being transported?'],
        ...(state==='Delivered'?[['delivered','Delivery time','When was it delivered?']]:
          [['where','Last location','Where is it now?'],['eta','Delivery date','When will it arrive?']]),
        ['cargo','Cargo & weight','What’s inside and how much does it weigh?'],
        ['status','Latest status','What’s the current status?'],
        ['history','Scan history','Show me the scan history.'],
        ['route','Route','Where is it coming from and where is it going?']
      ];
      suggestions(choices.filter(([key])=>!topics.includes(key)&&!(key==='dates'&&topics.some(t=>['start','eta','actual'].includes(t)))).slice(0,3).map(([,label,message])=>[label,message]));
    }else{
      activeCode='';field.placeholder='Tracking code or question';samples()
    }
  }catch(err){
    if(session!==epoch)return;
    pending.parentElement.remove();bubble(err.message);suggestions([['Try again',msg]])
  }finally{
    if(session===epoch){$('#shipment').inert=false;$('#library-button').disabled=false;send.disabled=false;down();if(innerWidth>790&&document.activeElement===send)field.focus({preventScroll:true})}
  }
}
form.onsubmit=event=>{event.preventDefault();submit(field.value)};
$('#reset').onclick=()=>{reset();field.focus()};
$('#help').onclick=()=>$('#guide').showModal();$('.close').onclick=()=>$('#guide').close();
function start(){
  const code=location.hash.slice(1);
  reset();if(/^[0-9]{8}$/.test(code))submit('Where is shipment '+fmt(code)+'?')
}
window.onhashchange=start;window.addEventListener('DOMContentLoaded',start);
