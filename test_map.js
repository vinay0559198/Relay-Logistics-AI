// Run with node test_map.js (uses local Python to read only the existing samples).
const {build,fit}=require('./route-map.js');
const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict');
const data=JSON.parse(execFileSync('python3',['-B','-c',
  'import json,orders;print(json.dumps([orders.lookup(c) for c in ["71582463","56329174","83265041","39476152","62943817","48217635","88644785"]]))'
],{cwd:__dirname,encoding:'utf8'}));
for(const order of data){
  const model=build(order);
  const {origin,latest,destination,stops}=model;
  assert.ok(model.known);
  assert.equal(origin.city,order.origin);
  assert.equal(latest.city,order.history[0].city);
  assert.equal(destination.city,order.destination);
  assert.equal(stops.flatMap(stop=>stop.scans).length,order.history.length);
  assert.equal(stops.filter(s=>s.latest).length,1);
  assert.equal(stops.some(s=>s.planned&&s.scans.length),false);
  for(const [w,h,mini] of [[320,196,true],[440,220,true],[270,270,false],[760,330,false]]){
    const bounds=fit(stops,w,h,mini);
    for(const s of stops){
      assert.ok(Math.abs(s.x-bounds.x)*bounds.scale<w/2-35);
      assert.ok(Math.abs(s.y-bounds.y)*bounds.scale<h/2-35);
    }
  }
  console.log(order.code,stops.map(s=>s.kind+' '+s.city).join(' / '));
}
assert.deepEqual(build(data[0]).stops.map(s=>s.planned),[false,false,false,true,true]);
assert.equal(build(data[1]).stops.length,3);
assert.equal(build(data[2]).latest.origin,true);
assert.equal(build(data[2]).destination.terminal,'Port of Honolulu');
assert.equal(build(data[3]).latest.destination,true);
assert.equal(build(data[3]).done,true);
assert.equal(build(data[4]).latest.destination,true);
assert.equal(build(data[4]).done,false);
assert.equal(build({...data[0],destination:'Unknown'}).known,false);
assert.equal(build(null),null);
