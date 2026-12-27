'use strict';
// Approximate city centers for the test network. These are never vehicle coordinates.
const routeModel=(()=>{
  const cities={
    'Miami, FL':[25.762,-80.192], 'Atlanta, GA':[33.749,-84.388], 'Boston, MA':[42.36,-71.059],
    'Long Beach, CA':[33.77,-118.194], 'Honolulu, HI':[21.307,-157.858],
    'Chicago, IL':[41.878,-87.63], 'Cleveland, OH':[41.5,-81.694], 'Pittsburgh, PA':[40.441,-79.996],
    'Harrisburg, PA':[40.275,-76.884], 'New York, NY':[40.713,-74.006],
    'San Diego, CA':[32.716,-117.161], 'Irvine, CA':[33.685,-117.827], 'Los Angeles, CA':[34.052,-118.244],
    'Phoenix, AZ':[33.448,-112.074], 'Kingman, AZ':[35.19,-114.053], 'Las Vegas, NV':[36.17,-115.14],
    'Austin, TX':[30.267,-97.743], 'Amarillo, TX':[35.222,-101.831], 'Pueblo, CO':[38.254,-104.61],
    'Denver, CO':[39.74,-104.99], 'Seattle, WA':[47.606,-122.332], 'Tacoma, WA':[47.253,-122.444],
    'Olympia, WA':[47.038,-122.901], 'Portland, OR':[45.516,-122.679]
  };
  function project(lat,lon){
    const radians=lat*Math.PI/180;
    return {x:(lon+180)/360,y:(1-Math.asinh(Math.tan(radians))/Math.PI)/2}
  }
  function build(order){
    if(!order?.history?.length||!order.freight)return null;
    const p=order.freight,scan=order.history[0],done=scan.status==='Delivered';
    const stops=[];
    function add(city){
      let point=stops[stops.length-1];
      if(!point||point.city!==city){
        point={city,scans:[],...(cities[city]?project(...cities[city]):{})};
        stops.push(point)
      }
      return point
    }
    const origin=add(order.origin);
    origin.origin=true;
    for(const event of [...order.history].reverse())add(event.city).scans.push(event);
    const latest=stops[stops.length-1];
    latest.latest=true;latest.index=stops.length-1;
    // Terminal and final delivery share one city at this map's precision.
    const next=p.next;
    const terminal=p.arrival&&next?.startsWith(p.arrival);
    if(!done&&next&&!terminal&&!next.startsWith('Delivery in ')&&next!==order.destination){
      add(next).next=true
    }
    const destination=add(order.destination);
    destination.destination=true;
    if(terminal&&!done)destination.terminal=p.arrival;
    for(const [i,point] of stops.entries()){
      point.index=i;
      point.planned=i>latest.index;
      point.major=!!(point.origin||point.latest||point.destination);
      point.kind=point.latest?(done?'delivered':'current'):point.origin?'start':point.destination?'end':point.next?'next':'past';
      point.roles=[point.origin?'Origin':'',point.latest?(point.origin?'last scan':'Last scan'):'',point.destination?(point.latest?'destination':'Destination'):'',
        point.next?'Next stop':'',!point.major&&!point.next?'Earlier scan':''].filter(Boolean).join(' and ')
    }
    return {code:order.code,stops,origin,latest,destination,p,scan,done,known:stops.every(s=>Number.isFinite(s.x))}
  }
  function fit(stops,width,height,small){
    const xs=stops.map(p=>p.x),ys=stops.map(p=>p.y);
    const x1=Math.min(...xs),x2=Math.max(...xs),y1=Math.min(...ys),y2=Math.max(...ys);
    const px=small?48:width<420?44:82,py=small?43:62;
    const scale=Math.min(256*2**10,(width-2*px)/(x2-x1||1e-7),(height-2*py)/(y2-y1||1e-7));
    return {x:(x1+x2)/2,y:(y1+y2)/2,scale:Math.max(512,scale)}
  }
  return {project,build,fit}
})();
if(typeof module!=='undefined')module.exports=routeModel;
const RelayMap=typeof document==='undefined'?null:(()=>{
  let route=null,selected=null;
  const preview=$('#map-preview'),frame=$('#map-frame'),info=$('#map-info'),cards=$('#map-stops');
  const svgNode=(tag,attrs)=>{
    const node=document.createElementNS('http://www.w3.org/2000/svg',tag);
    for(const [name,value] of Object.entries(attrs))node.setAttribute(name,value);
    return node
  };
  const clamp=(n,lo,hi)=>Math.max(lo,Math.min(hi,n));
  const city=s=>s.city.split(',')[0];
  const stamp=scan=>scan.local_time||time(scan.at);
  function describe(point,role){
    const event=role==='Origin'?(point.scans.find(scan=>scan.status==='Picked up')||point.scans[0]):
      role==='Destination'&&!route.done?null:point.scans[point.scans.length-1];
    const title=(role||point.roles)+' · '+point.city;
    const parts=[];
    if(event){
      parts.push(event.status+' · '+stamp(event)+'.');
      if(event.note)parts.push(event.note);
      if(point.latest&&point.destination&&!route.done)parts.push('In the destination city. Delivery is still pending.')
    }
    if(role==='Origin'&&!event)parts.push('Shipped '+prettyDate(route.p.start)+'.');
    if(role==='Destination'&&point.latest&&!route.done)parts.push('In the destination city. Delivery is still pending.');
    if(point.next)parts.push('Planned stop. No arrival scan yet.');
    if(point.terminal)parts.push(point.terminal+' · '+(route.p.hub_time?'Estimated arrival '+route.p.hub_time+'.':'Arrival pending.'));
    if(point.destination&&!route.done)parts.push(route.p.end?'Final delivery estimated for '+prettyDate(route.p.end)+'.':'Final delivery date pending.');
    info.replaceChildren(el('strong',title),el('span',parts.join(' ')))
  }
  function highlight(point,focus=false,role=''){
    selected=point;
    const picked=role||(point.latest?'Last scan':point.origin?'Origin':point.destination?'Destination':'');
    for(const button of cards.children)button.setAttribute('aria-pressed',String(button.dataset.role===picked));
    describe(point,role);
    if(focus&&big.view){
      // Focus a city while zoomed, but retain the full route in the overview.
      if(big.zoom>1){big.view.x=point.x;big.view.y=point.y;big.render()}
      else if(big.panned)big.fit();
      else big.select()
    }
  }
  function buildCards(){
    const {origin,latest,destination,p,scan,done}=route;
    cards.replaceChildren();
    for(const [point,role,detail,cls] of [
      [origin,'Origin',shortDate(p.start),'start'],
      [latest,'Last scan',scan.status,done?'delivered':'current'],
      [destination,'Destination',done?'Delivered '+shortDate(p.end):p.end?'Est. '+shortDate(p.end):'Date pending','end']
    ]){
      const button=el('button',null,'map-card '+cls);
      button.dataset.role=role;
      button.append(el('span',role),el('strong',point.city),el('span',detail));
      button.onclick=()=>highlight(point,true,role);
      cards.append(button)
    }
  }
  // Simplified geographic context under the public basemap, also visible offline.
  // Shorelines and regional borders are for orientation only.
  const outlines=[
    ['land',[-176,72],[-176,58],[-154,58],[-133,55],[-128,51],[-123.5,48.5],[-122.3,48.1],[-122.46,47.8],[-122.38,47.59],[-122.55,47.2],[-122.8,47.1],[-122.66,47.8],[-123.05,48.14],[-124.7,48.4],[-124.28,46.9],[-124,46.26],[-124.1,44.65],[-124.55,43.1],[-124.13,41.7],[-124.4,40.45],[-123.8,39.5],[-122.45,37.8],[-122.4,37.35],[-121.8,36.7],[-120.65,35.17],[-120.5,34.45],[-119.48,34.4],[-118.9,34.04],[-118.53,34.04],[-118.41,33.75],[-118.16,33.76],[-117.9,33.58],[-117.5,33.29],[-117.26,32.88],[-117.13,32.54],[-116.6,31.8],[-114.5,28],[-112,26],[-110,22.8],[-110,24.6],[-112.9,28.5],[-114.8,31.7],[-113.6,31.3],[-111,28],[-109,26],[-106,23],[-104,19],[-90,12],[-89,22],[-97,20],[-97.7,24],[-97.1,25.95],[-97.4,27.5],[-95.1,29.25],[-93.1,29.75],[-90.5,29.16],[-89.2,29.1],[-89.5,30.2],[-87.35,30.35],[-85.7,30.08],[-85.3,29.7],[-84.2,30.05],[-83.07,29.16],[-82.8,28.15],[-82.6,27.5],[-81.9,26.47],[-81.1,25.14],[-80.5,25.23],[-80.13,25.9],[-80.04,26.8],[-80.58,28.42],[-81.43,30.5],[-81.05,31.94],[-79.95,32.78],[-78.1,33.9],[-76.5,34.7],[-75.5,35.55],[-75.95,36.9],[-76.38,37.96],[-76.5,39.38],[-75.98,38],[-75.5,37.2],[-75.12,38.75],[-75.6,39.57],[-74.87,39.04],[-74.15,39.75],[-73.95,40.7],[-72.1,41.3],[-71.4,41.46],[-70.67,41.68],[-69.96,41.77],[-70.8,41.89],[-71.06,42.37],[-70.67,42.65],[-70.72,43.15],[-69.1,44.1],[-67,44.7],[-62,46],[-65,49],[-57,54],[-54,72]],
    ['land',[-158.27,21.58],[-158,21.71],[-157.66,21.32],[-157.83,21.26],[-158.13,21.31]],
    ['land',[-156.7,20.93],[-156.42,20.96],[-155.98,20.75],[-156.38,20.57]],
    ['land',[-156.05,19.72],[-155.84,20.27],[-155.1,19.97],[-154.82,19.46],[-155.7,18.91]],
    ['land',[-159.78,22.12],[-159.5,22.23],[-159.31,21.91],[-159.7,21.9]],
    ['water',[-87.92,44.7],[-87.6,43.4],[-87.6,41.91],[-87.04,41.64],[-86.3,42.17],[-86.1,43.1],[-86.5,44.1],[-85.35,45.42],[-85.6,46.08],[-86.94,45.84]],
    ['water',[-84.8,45.85],[-83.4,44.9],[-83.8,43.75],[-82.87,43.99],[-82.4,43],[-81.6,43.3],[-81.7,44.69],[-79.84,45.42],[-81,46.14],[-83.7,46.05]],
    ['water',[-83.45,41.72],[-82.5,41.4],[-81.71,41.51],[-80.1,42.14],[-78.87,42.89],[-79.23,42.88],[-81.44,42.67],[-82.53,42]],
    ['water',[-79.8,43.3],[-78.6,43.35],[-77.5,43.24],[-76.1,43.52],[-76.28,44.17],[-78.6,43.93],[-79.5,43.59]],
    ['edge',[-124,46.25],[-123.2,46.1],[-122.77,45.62],[-121.5,45.71],[-119.1,46.0],[-117,46],[-117,49]],
    ['edge',[-124.3,42],[-120,42],[-120,39],[-114.63,35],[-114.45,34.4],[-114.5,33],[-114.73,32.72],[-117.1,32.54]],
    ['edge',[-120,42],[-111,42],[-111,41],[-109.05,41],[-109.05,31.34],[-111.1,31.34],[-114.8,32.5]],
    ['edge',[-114.63,35],[-114.73,36.09],[-114.05,36.2],[-114.05,42]],
    ['edge',[-114,37],[-94.6,37]],['edge',[-109.05,41],[-102.05,41],[-102.05,37],[-103,37],[-103,32],[-106.5,32]],
    ['edge',[-103,36.5],[-100,36.5],[-100,34.57],[-97.6,33.9],[-95.3,33.9],[-94.05,33.5],[-94,29.7]],
    ['edge',[-87.52,41.72],[-87.52,39.3],[-87.95,38.7],[-88.1,37.9],[-85.7,38.3],[-84.82,39.1],[-83.2,38.6],[-82.58,38.44],[-81.6,39.3],[-80.65,40.65],[-80.52,40.64],[-80.52,42]],
    ['edge',[-84.8,39.1],[-84.8,41.7],[-87.52,41.7]],['edge',[-84.8,41.7],[-83.45,41.72]],
    ['edge',[-80.52,39.72],[-75.8,39.72],[-75.08,40.1],[-75.15,40.95],[-74.7,41.35],[-73.92,40.97]],
    ['edge',[-79.76,42],[-75.36,42],[-74.7,41.35]],['edge',[-73.7,41],[-73.3,42.8],[-73.4,44.9]],
    ['edge',[-87.6,35],[-83.1,35],[-80.9,35.1],[-79,34.89],[-78.6,33.8]],
    ['edge',[-85.6,35],[-85,32.5],[-85,31],[-87.6,31]],
    ['edge',[-85,31],[-81.5,30.71]],['edge',[-83.1,35],[-82,34],[-81.1,32]],
    ['edge',[-89.3,36.5],[-83.8,36.6],[-75.9,36.56]]
  ].map(([type,...coords])=>[type,coords.map(([lon,lat])=>routeModel.project(lat,lon))]);
  function renderer(host,small){
    const base=svgNode('svg',{class:'geo-base','aria-hidden':'true'});
    const paths=svgNode('svg',{class:'geo-path','aria-hidden':'true'});
    const raster=el('span',null,'geo-tiles'),pins=el('span',null,'geo-pins');
    host.replaceChildren(base,raster,paths,pins);
    const cache=new Map();
    let drag=null,scheduled=false,size='',fitted=null;
    const map={view:null,zoom:1,render,fit,select,clear};
    function clear(){
      map.view=null;fitted=null;size='';drag=null;cache.clear();
      for(const layer of [base,raster,paths,pins])layer.replaceChildren()
    }
    function fit(){
      if(!route?.known||host.clientWidth<100||host.clientHeight<100)return;
      const w=host.clientWidth,h=host.clientHeight;
      size=w+'x'+h;
      fitted=routeModel.fit(route.stops,w,h,small);
      map.view={...fitted};map.zoom=1;map.panned=false;
      render()
    }
    new ResizeObserver(()=>{
      if(host.clientWidth&&host.clientHeight&&size!==host.clientWidth+'x'+host.clientHeight)fit()
    }).observe(host);
    function tiles(width,height,at){
      // The public service receives only standard map tile coordinates.
      const z=clamp(Math.round(Math.log2(at.scale/256)),2,11);
      const count=2**z,side=at.scale/count;
      const left=width/2-at.x*at.scale,top=height/2-at.y*at.scale;
      const needed=new Set();
      for(let i=Math.max(0,Math.floor(-left/side));i<Math.min(count,Math.ceil((width-left)/side));i++){
        for(let j=Math.max(0,Math.floor(-top/side));j<Math.min(count,Math.ceil((height-top)/side));j++){
          const key=z+'/'+j+'/'+i;
          needed.add(key);
          let tile=cache.get(key);
          if(!tile){
            tile=el('img');tile.alt='';tile.draggable=false;
            tile.referrerPolicy='no-referrer';
            tile.onload=()=>tile.classList.add('ready');
            tile.onerror=()=>{tile.hidden=true};
            tile.src='https://basemap.nationalmap.gov/arcgis/rest/services/USGSTopo/MapServer/tile/'+key;
            cache.set(key,tile);raster.append(tile)
          }
          const x=Math.round(left+side*i),y=Math.round(top+side*j);
          Object.assign(tile.style,{left:x+'px',top:y+'px',width:Math.round(left+side*(i+1))-x+'px',height:Math.round(top+side*(j+1))-y+'px'})
        }
      }
      for(const [key,tile] of cache)if(!needed.has(key)){tile.remove();cache.delete(key)}
    }
    function render(){
      if(!route?.known||!map.view||host.clientWidth<100)return;
      const w=host.clientWidth,h=host.clientHeight,at=map.view;
      const pos=p=>({x:Math.round(w/2+(p.x-at.x)*at.scale),y:Math.round(h/2+(p.y-at.y)*at.scale)});
      const xy=p=>p.x+','+p.y;
      const pts=route.stops.map(pos);
      base.replaceChildren();paths.replaceChildren();pins.replaceChildren();
      for(const [kind,points] of outlines){
        base.append(svgNode(kind==='edge'?'polyline':'polygon',{class:kind,points:points.map(p=>xy(pos(p))).join(' ')}))
      }
      tiles(w,h,at);
      // Each line is a connection between city centers, never an inferred vehicle position.
      for(let i=1;i<pts.length;i++){
        const coords=xy(pts[i-1])+' '+xy(pts[i]);
        const style=route.stops[i].planned?'future':'recorded';
        for(const part of ['halo','stroke'])paths.append(svgNode('polyline',{class:style+' '+part,points:coords}))
      }
      const here=pts[route.latest.index];
      // A tall pin would hide a nearby point on nearly vertical routes.
      const compact=pts.some(pt=>pt!==here&&Math.abs(here.x-pt.x)<24&&here.y-pt.y>=0&&here.y-pt.y<44);
      const occupied=pts.map(({x,y},i)=>[x-10,y-(route.stops[i].latest&&!compact?30:11),x+10,y+11]);
      if(small)occupied.push([w-118,0,w,39],[w-42,h-20,w,h]);
      else occupied.push([w-55,0,w,126],[0,h-38,183,h],[w-48,h-22,w,h]);
      function collision(rect){
        return occupied.some(box=>rect[0]<box[2]+3&&rect[2]>box[0]-3&&rect[1]<box[3]+3&&rect[3]>box[1]-3)
      }
      const order=[...route.stops].sort((a,b)=>Number(!!b.latest)-Number(!!a.latest)||Number(b.major)-Number(a.major));
      for(const point of order){
        const {x,y}=pts[point.index];
        const marker=el(small?'span':'button',null,'geo-marker '+point.kind);
        if(point.latest&&compact)marker.classList.add('compact');
        marker.dataset.index=point.index;
        marker.style.left=x+'px';marker.style.top=y+'px';
        marker.append(el('span',null,'geo-dot'));
        if(!small){
          marker.type='button';marker.setAttribute('aria-label',point.roles+' · '+point.city);
          marker.title=point.roles+' · '+point.city;
          marker.onclick=()=>highlight(point,true)
        }
        pins.append(marker);
        if((small&&!point.major)||x<0||x>w||y<0||y>h)continue;
        const title=el('span',city(point),'geo-label '+point.kind);
        marker.append(title);
        const a=title.offsetWidth,b=title.offsetHeight;
        const below=[-a/2,14],above=[-a/2,-b-(point.latest&&!compact?34:15)];
        const sides=[[16,-b/2],[-a-16,-b/2]];
        const vertical=pts.some(pt=>pt!==pts[point.index]&&Math.abs(pt.x-x)<a*.7&&Math.abs(pt.y-y)<110);
        const options=[...(vertical?[...sides,above,below]:point.latest?[below,above,...sides]:[above,below,...sides]),...sides.map(([dx])=>[dx,14]),...sides.map(([dx])=>[dx,-b-15])];
        let fallback;
        for(const [dx,dy] of options){
          const l=clamp(Math.round(x+dx),6,w-a-6),t=Math.round(y+dy);
          const rect=[l,t,l+a,t+b];
          if(t<5||t+b>h-5)continue;
          if(!fallback)fallback=rect;
          if(!collision(rect)){fallback=rect;break}
        }
        if(!fallback||(!point.major&&collision(fallback))){title.remove();continue}
        occupied.push(fallback);
        title.style.left=fallback[0]-x+16+'px';title.style.top=fallback[1]-y+16+'px'
      }
      if(!small){
        $('#map-plus').disabled=map.zoom>=8;
        $('#map-minus').disabled=map.zoom<=1;
        select()
      }
    }
    function select(){
      for(const marker of pins.children)marker.setAttribute('aria-pressed',String(+marker.dataset.index===selected?.index))
    }
    if(!small){
      function zoom(factor){
        if(!fitted||!selected)return;
        map.zoom=clamp(map.zoom*factor,1,8);
        if(map.zoom===1)return fit();
        map.view={x:selected.x,y:selected.y,scale:fitted.scale*map.zoom};
        render()
      }
      $('#map-plus').onclick=()=>zoom(2);
      $('#map-minus').onclick=()=>zoom(.5);
      $('#map-fit').onclick=fit;
      host.addEventListener('pointerdown',event=>{
        if(!map.view||event.button!==0||!event.isPrimary||event.target.closest('.geo-marker'))return;
        drag={x:event.clientX,y:event.clientY,at:{...map.view},id:event.pointerId};
        host.setPointerCapture(event.pointerId)
      });
      host.addEventListener('pointermove',event=>{
        if(!drag||event.pointerId!==drag.id||!fitted)return;
        const dx=(drag.x-event.clientX)/drag.at.scale,dy=(drag.y-event.clientY)/drag.at.scale;
        map.panned=true;
        const mx=host.clientWidth*.58/fitted.scale,my=host.clientHeight*.58/fitted.scale;
        map.view.x=clamp(drag.at.x+dx,fitted.x-mx,fitted.x+mx);
        map.view.y=clamp(drag.at.y+dy,fitted.y-my,fitted.y+my);
        if(!scheduled){scheduled=true;requestAnimationFrame(()=>{scheduled=false;render()})}
      });
      host.addEventListener('lostpointercapture',()=>{drag=null})
    }
    return map
  }
  const small=renderer($('#small-map'),true),big=renderer($('#large-map'),false);
  function load(order){
    const next=routeModel.build(order);
    if(route&&next&&route.code===next.code&&route.scan.at===next.scan.at&&
       JSON.stringify(route.stops)===JSON.stringify(next.stops)&&JSON.stringify(route.p)===JSON.stringify(next.p))return;
    route=next;selected=null;
    small.clear();big.clear();info.replaceChildren();cards.replaceChildren();
    preview.hidden=!route?.known;
    $('.road').hidden=!!route?.known;
    frame.hidden=!route?.known;
    if(!route)return;
    if(route.known){
      preview.setAttribute('aria-label','Expand shipment map from '+route.origin.city+' to '+route.destination.city+'. Last scan in '+route.latest.city);
      small.fit()
    }
  }
  function open(){
    if(!route)return;
    if(!route.known){
      info.textContent='A city on this route has no map coordinates. '+route.origin.city+' → '+route.destination.city+'. Last scan in '+route.latest.city+' on '+stamp(route.scan)+'.';
      return
    }
    buildCards();highlight(route.latest);big.fit()
  }
  return {load,open}
})();
