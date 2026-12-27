'use strict';
// The browser remembers explicitly saved codes only. Every record comes from n8n.
const sampleCodes=[];
const saveKey='relay.savedCodes.v1', library=$('#library'),sheet=$('#sheet'),deadline=$('#deadline');
const snapshots=new Map();
let saved=[],remember=true,current=null,listing='saved',listVersion=0,noticeTimer;
const cityName=city=>city.split(',')[0];
const shortDate=iso=>!iso?'Pending':new Date(iso+'T12:00:00').toLocaleDateString('en-US',{month:'short',day:'numeric'});

function loadSaved(){
  try{
    const value=JSON.parse(localStorage.getItem(saveKey)||'[]');
    saved=Array.isArray(value)?[...new Set(value.filter(code=>typeof code==='string'&&/^\d{8}$/.test(code)))].slice(0,12):[];
  }catch{remember=false}
}
function notify(text){
  clearTimeout(noticeTimer);
  $('#notice').textContent=text;
  noticeTimer=setTimeout(()=>{$('#notice').textContent=''},3000)
}
function paintBookmarks(){
  const count=$('#saved-count');
  count.hidden=!saved.length;count.textContent=String(saved.length);
  $('#show-saved').textContent='Saved ('+saved.length+')';
  $('#show-samples').textContent='All samples ('+sampleCodes.length+')';
  $('#privacy').textContent=remember?'Only codes you save are remembered in this browser.':'Browser storage is unavailable. Saved codes last until you reload.';
  if(current){
    const selected=saved.includes(current.code),button=$('#save-shipment');
    button.setAttribute('aria-pressed',String(selected));
    button.querySelector('span').textContent=selected?'Saved':'Save';
    button.title=selected?'Remove this shipment from My shipments':'Save this shipment in this browser'
  }
}
function toggleSaved(code){
  const remove=saved.includes(code);
  if(!remove&&saved.length>=12){
    const message='Remove a saved code before adding more.';
    if(library.open)$('#list-status').textContent=message;else notify(message);
    return false
  }
  saved=remove?saved.filter(id=>id!==code):[code,...saved];
  if(remember){
    try{localStorage.setItem(saveKey,JSON.stringify(saved))}catch{remember=false}
  }
  paintBookmarks();
  if(!library.open)notify(remove?'Removed from My shipments':remember?'Saved to My shipments':'Saved until you reload this page');
  return true
}
function snapshot(order){
  snapshots.set(order.code,{order,when:Date.now()});
  if(snapshots.size>20)snapshots.delete(snapshots.keys().next().value)
}
function statusLabel(status){
  const tone=status==='Delivered'?'done':status==='Delayed'?'late':'moving';
  return el('span',status,'status '+tone)
}
function dateLabel(order){
  const status=order.history[0].status;
  const label=status==='Delivered'?'Delivered':status==='Delayed'?'Revised':'Est.';
  return order.freight.end?label+' '+shortDate(order.freight.end):'Date pending'
}
function displayShipment(order){
  current=order?.freight&&order.history?.length?order:null;
  const bar=$('#shipment');
  bar.hidden=!current;bar.inert=false;
  $('#journey').replaceChildren();
  RelayMap.load(current);
  if(!current)return;
  snapshot(current);paintBookmarks();
  const scan=current.history[0];
  $('#current-state').replaceChildren(statusLabel(scan.status),el('span','Last scan · '+cityName(scan.city),'last-scan'));
  $('#arrival-day').textContent=dateLabel(current);
  $('#check-date').hidden=!!current.freight.delivered;
  buildJourney(current)
}
function buildJourney(order){
  const list=el('ol',null,'journey-list'),p=order.freight;
  const add=(kind,title,when,note,badge)=>{
    const item=el('li',null,kind),heading=el('div',null,'stop');
    heading.append(el('strong',title));
    if(badge)heading.append(el('span',badge,'badge'));
    item.append(heading);
    if(when)item.append(el('span',when,'stop-time'));
    if(note)item.append(el('p',note));
    list.append(item)
  };
  for(let i=order.history.length-1;i>=0;i--){
    const scan=order.history[i];
    add(i?'completed':p.delivered?'completed final':'latest',scan.status+' · '+scan.city,scan.local_time||time(scan.at),scan.note,i?'':'Latest scan')
  }
  if(!p.delivered){
    if(p.next&&!p.next.startsWith('Delivery in ')&&p.next!==order.destination){
      add('planned',p.next,p.hub_time?'Estimated arrival · '+p.hub_time:'Arrival time pending',null,'Next stop')
    }
    add('planned','Delivery · '+order.destination,p.end?'Estimated · '+prettyDate(p.end):'Estimate pending',p.handling,'Planned')
  }
  $('#journey').append(list,el('p','Scan times are local to each stop. Dotted lines show planned travel.','note timeline-key'))
}
function sheetView(view){
  if(!current)return;
  for(const key of ['map','journey','facts']){
    $('#show-'+key).setAttribute('aria-pressed',String(key===view));
    $(key==='map'?'#map-section':'#'+key).hidden=key!==view
  }
  sheet.classList.toggle('map-view',view==='map');
  if(!sheet.open)sheet.showModal();
  if(view==='map')RelayMap.open();
  sheet.scrollTop=0
}
$('#show-map').onclick=$('#view-map').onclick=$('#map-preview').onclick=()=>sheetView('map');
$('#show-journey').onclick=$('#view-journey').onclick=()=>sheetView('journey');
$('#show-facts').onclick=$('#view-shipment').onclick=()=>sheetView('facts');
$('#hide-shipment').onclick=()=>sheet.close();
$('#save-shipment').onclick=()=>{if(current)toggleSaved(current.code)};
$('#check-date').onclick=()=>{
  if(!current)return;
  $('#deadline-subtitle').textContent=fmt(current.code)+' · '+current.destination+' · '+dateLabel(current);
  $('#target').value=current.freight.end||'';
  deadline.showModal()
};
$('#hide-deadline').onclick=()=>deadline.close();
$('#deadline-form').onsubmit=event=>{
  event.preventDefault();
  if(!current||!$('#target').value)return;
  deadline.close();
  submit('Will it arrive by '+prettyDate($('#target').value)+'?')
};

function listItem(code,order,error){
  const row=el('div',null,'saved-item');
  const open=el('button',null,'open-order');
  const small=el('div',null,'order-label');
  small.append(el('span',(order?order.freight.mode+' · ':'')+fmt(code)));
  if(order)small.append(statusLabel(order.history[0].status));
  open.append(small);
  if(order){
    open.append(el('strong',cityName(order.origin)+' → '+cityName(order.destination)));
    open.append(el('span',dateLabel(order)+'   ·   Last scan in '+cityName(order.history[0].city),'order-date'));
    open.setAttribute('aria-label','Open '+fmt(code)+' in chat');
    open.title='Open in chat';
    open.onclick=()=>{
      library.close();
      const draft=field.value;
      submit('What’s the latest status of '+fmt(code)+'?');
      field.value=draft;
      $('#shipment').closest('.chat').scrollIntoView({block:'nearest'})
    }
  }else{
    open.disabled=true;
    open.append(el('span',error||'Checking status…','order-date'))
  }
  row.append(open);
  if(order||saved.includes(code)){
    const button=el('button',null,'save');
    const selected=saved.includes(code);
    button.setAttribute('aria-pressed',String(selected));
    button.setAttribute('aria-label',(selected?'Remove ':'Save ')+fmt(code));
    button.title=selected?'Remove from saved':'Save shipment';
    button.append($('#save-shipment svg').cloneNode(true),el('span',selected?'Saved':'Save'));
    button.onclick=()=>{
      if(!toggleSaved(code))return;
      if(listing==='saved'){
        const next=row.nextElementSibling||row.previousElementSibling;
        row.remove();
        if(!saved.length){showList('saved');$('#show-saved').focus()}
        else {$('#list-status').textContent='Saved in this browser';next?.querySelector('.open-order')?.focus()}
      }else{
        const fresh=listItem(code,order,error);
        row.replaceWith(fresh);fresh.querySelector('.save').focus()
      }
    };
    row.append(button)
  }
  return row
}
async function showList(type,force=false){
  listing=type;
  const savedView=type==='saved',version=++listVersion;
  const list=$('#shipment-list'),status=$('#list-status'),refresh=$('#refresh-list');
  const codes=savedView?[...saved]:sampleCodes;
  $('#show-saved').setAttribute('aria-pressed',String(savedView));
  $('#show-samples').setAttribute('aria-pressed',String(!savedView));
  list.replaceChildren();library.scrollTop=0;
  refresh.hidden=!codes.length;
  if(!codes.length){
    status.textContent='';
    const box=el('div',null,'no-saved');
    const action=el('button','Browse samples','link');action.onclick=()=>showList('samples');action.hidden=!sampleCodes.length;
    box.append(el('strong',savedView?'No saved shipments yet':'No sample codes published'),el('p','Select Save after checking a code to compare shipments here.'),action);
    list.append(box);return
  }
  refresh.disabled=true;status.textContent='Checking shipments…';
  const missing=[];
  for(const code of codes){
    const cached=snapshots.get(code);
    const order=!force&&cached&&Date.now()-cached.when<45000?cached.order:null;
    const row=listItem(code,order);list.append(row);
    if(!order)missing.push({code,row})
  }
  // Limit concurrency so the local workflow remains available to calls.
  async function load(){
    while(missing.length&&version===listVersion){
      const {code,row}=missing.shift();
      try{
        const order=await api('lookup',{code});
        if(order.code!==code||!order.freight||!order.history.length)throw Error('No shipment details available.');
        snapshot(order);
        if(version===listVersion&&row.isConnected)row.replaceWith(listItem(code,order))
      }catch(err){
        if(version===listVersion&&row.isConnected)row.replaceWith(listItem(code,null,err.message))
      }
    }
  }
  await Promise.all([load(),load()]);
  if(version===listVersion){
    status.textContent='Select a route to open it in chat';
    refresh.disabled=false
  }
}
$('#library-button').onclick=()=>{library.showModal();showList(saved.length?'saved':'samples')};
$('#close-library').onclick=()=>library.close();
library.onclose=()=>{listVersion++};
$('#show-saved').onclick=()=>showList('saved');
$('#show-samples').onclick=()=>showList('samples');
$('#refresh-list').onclick=()=>showList(listing,true);
window.addEventListener('storage',e=>{
  if((e.key===saveKey||e.key===null)&&remember){
    loadSaved();paintBookmarks();if(library.open)showList(listing)
  }
});
loadSaved();paintBookmarks();
