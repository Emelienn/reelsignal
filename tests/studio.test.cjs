/* Dependency-free DOM/fetch logic harness; not a visual browser test. */
const {readFileSync}=require('node:fs');
const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const path=require('node:path');
const src=readFileSync(path.join(__dirname,'../src/reelsignal/static/studio.js'),'utf8');

function fakeElement(){
  return {
    value:'', checked:false, disabled:false, hidden:false, textContent:'', src:'', children:[],events:{},
    classList:{add(){},remove(){}},
    addEventListener(name,fn){this.events[name]=fn;},
    replaceChildren(){this.children=[];},
    appendChild(x){this.children.push(x);},
    removeAttribute(x){delete this[x];},
    click(){this.clicked=true;},
    remove(){this.removed=true;}
  };
}
function harness(){
  const nodes=Object.fromEntries(['error','status','result','preview','run','demo','clear','files','file-list','mode','age','tolerance','window','horizon','min-reach','min-views','timeline','delimiter','decimal-comma','skip-invalid','mapping','drop-zone','snapshot-count','post-count','excluded-count','notice-count','demo-indicator'].map(k=>[k,fakeElement()]));
  const values={mode:'age',age:'24',tolerance:'2',window:'24',horizon:'24','min-reach':'0','min-views':'0',timeline:'8,24,48',delimiter:'auto'};
  for(const [k,v] of Object.entries(values))nodes[k].value=v;
  const body=fakeElement();
  const calls=[], urls=[], revoked=[];
  const outputs={'report.html':'<!doctype html><h1>demo</h1>','report.json':'{}','posts.csv':'views\n50','history.csv':'views\n10\n50'};
  const context=vm.createContext({
    document:{
      getElementById(id){return nodes[id];},
      querySelector(){return {content:'fixture-token'};},
      querySelectorAll(q){return q==='.dimension:checked'?[{value:'hook'},{value:'series'}]:[];},
      createElement(){return fakeElement();},body
    },
    window:{addEventListener(){}},
    URL:{createObjectURL(blob){const url='blob:'+(urls.length+1);urls.push({url,blob});return url;},revokeObjectURL(url){revoked.push(url);}},
    Blob,TextDecoder,setTimeout(fn){fn();},
    fetch:async(url,params)=>{calls.push({url,params});return {ok:true,json:async()=>({ok:true,counts:{snapshots:2,posts_total:1,selected:1,excluded:0},
      notices:0,demo:JSON.parse(params.body).demo,outputs})};}
  });
  vm.runInContext(src,context);
  function run(code){return vm.runInContext(code,context);}
  function choose(...files){ context.testFiles=files; return run('selectFiles(testFiles)'); }
  return {nodes,body,context,calls,urls,revoked,run,choose};
}
function file(name,text){
  const bytes=new TextEncoder().encode(text);
  return {name,size:bytes.byteLength,arrayBuffer:async()=>bytes.buffer};
}
test('file selection preserves names as text and rejects invalid extensions',()=>{
  const x=harness();
  x.choose(file('<img src=x>.csv','views'));
  assert.equal(x.nodes['run'].disabled,false);
  assert.match(x.nodes['file-list'].children[0].textContent,/<img src=x>/);
  x.choose(file('bad.exe','x'));
  assert.equal(x.nodes['run'].disabled,true);
  assert.equal(x.nodes.error.hidden,false);
});
test('real build serializes uploaded UTF-8 data and options to exact loopback route',async()=>{
  const x=harness();
  x.choose(file('observations.json','[{"label":"Тест"}]'));
  x.nodes.mapping.value='{"views":"Plays"}';
  await x.run('build(false)');
  assert.equal(x.calls.length,1);
  const c=x.calls[0];
  const body=JSON.parse(c.params.body);
  assert.equal(c.url,'/api/report');
  assert.equal(c.params.headers['X-ReelSignal-Token'],'fixture-token');
  assert.equal(c.params.credentials,'omit');
  assert.equal(body.files[0].content,'[{"label":"Тест"}]');
  assert.equal(body.files[0].name,'observations.json');
  assert.equal(body.mapping.views,'Plays');
  assert.equal(body.options.age_hours,24);
  assert.deepEqual(body.options.segment_by,['hook','series']);
  assert.equal(x.nodes['snapshot-count'].textContent,'2');
  assert.equal(x.nodes['post-count'].textContent,'1/1');
  assert.equal(x.nodes.result.hidden,false);
  assert.equal(x.nodes.preview.src,'blob:1');
});
test('download uses local object URLs, clear removes results and mapping',async()=>{
  const x=harness();
  x.choose(file('metrics.csv','views\n12'));
  x.nodes.mapping.value='{"views":"Plays"}';
  await x.run('build(false)');
  x.run("download('history.csv')");
  assert.equal(x.body.children[0].download,'history.csv');
  assert.equal(x.body.children[0].clicked,true);
  assert.equal(await x.urls[1].blob.text(),'views\n10\n50');
  assert.deepEqual(x.revoked,['blob:2']);
  x.nodes.clear.events.click();
  assert.equal(x.nodes.mapping.value,'');
  assert.equal(x.nodes.result.hidden,true);
  assert.equal(x.nodes.run.disabled,true);
  assert.deepEqual(x.revoked,['blob:2','blob:1']);
});
test('synthetic demo ignores selected files and mapping',async()=>{
  const x=harness();
  x.choose(file('private.csv','views\n100'));
  x.nodes.mapping.value='invalid mapping';
  await x.run('build(true)');
  const body=JSON.parse(x.calls[0].params.body);
  assert.deepEqual(body.files,[]);
  assert.equal(body.mapping,null);
  assert.equal(body.demo,true);
  assert.equal(x.nodes['demo-indicator'].hidden,false);
});
test('invalid UTF-8 fails before any fetch',async()=>{
  const x=harness();
  x.choose({name:'invalid.csv',size:1,arrayBuffer:async()=>Uint8Array.of(0xff).buffer});
  await x.run('build(false)');
  assert.equal(x.calls.length,0);
  assert.match(x.nodes.error.textContent,/UTF-8/);
  assert.equal(x.nodes.run.disabled,false);
});
test('invalid mapping or numeric values fail before any fetch',async()=>{
  const x=harness();
  x.choose(file('metrics.csv','views\n12'));
  x.nodes.mapping.value='{bad';
  await x.run('build(false)');
  assert.equal(x.calls.length,0);
  assert.match(x.nodes.error.textContent,/mapping/);
  x.nodes.mapping.value='';
  x.nodes.age.value='';
  await x.run('build(false)');
  assert.equal(x.calls.length,0);
  assert.match(x.nodes.error.textContent,/age/);
});
