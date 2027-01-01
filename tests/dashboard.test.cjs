/*
 * Dependency-free client logic harness. Run against a generated demo report.
 * This is not a full browser rendering/accessibility test.
 */
const {readFileSync}=require('node:fs');
const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const crypto=require('node:crypto');
const path=process.env.REELSIGNAL_DEMO_REPORT || 'demo-output/report.html';
const html=readFileSync(path,'utf8');
const source=html.match(/<script>([\s\S]*?)<\/script>/)[1];

function harness(){
  const mk=(value,name,platform)=>({cells:[{dataset:{value}}],dataset:{platform},textContent:name,hidden:false});
  const rows=[mk('7','Alpha','youtube'),mk('','Beta','instagram'),mk('12','Gamma','instagram')];
  const body={rows,appendChild(row){ const i=rows.indexOf(row); rows.splice(i,1);rows.push(row); }};
  const listeners={};
  let sort=null;
  const h={dataset:{sort:'number'},cellIndex:0,getAttribute(){return sort},setAttribute(_,v){sort=v},removeAttribute(){sort=null},closest(){return table}};
  const table={tBodies:[body], querySelectorAll(){return sort?[h]:[]}};
  const button={parentElement:h, addEventListener(_,fn){listeners.sort=fn}};
  const search={value:'',addEventListener(_,fn){listeners.search=fn}};
  const platform={value:'',addEventListener(_,fn){listeners.platform=fn}};
  const visible={textContent:'3'};
  const document={
    querySelectorAll(q){if(q==='th[data-sort] button')return[button];if(q==='#post-table tbody tr')return rows;return[]},
    querySelector(q){return({'#post-search':search,'#platform-filter':platform,'#visible-count':visible})[q]||null;}
  };
  vm.runInNewContext(source,{document});
  return {rows,search,platform,visible,listeners};
}
test('report hash allows exactly the embedded script',()=>{
  const hash=crypto.createHash('sha256').update(source).digest('base64');
  assert.ok(html.includes('sha256-'+hash));
});
test('numeric sorting desc/asc preserves unknowns at end',()=>{
  const x=harness();x.listeners.sort();
  assert.deepEqual(x.rows.map(r=>r.cells[0].dataset.value),['12','7','']);
  x.listeners.sort();
  assert.deepEqual(x.rows.map(r=>r.cells[0].dataset.value),['7','12','']);
});
test('platform filter and case-insensitive search',()=>{
  const x=harness();x.platform.value='instagram';x.listeners.platform();
  assert.equal(x.visible.textContent,'2');
  x.search.value='gAM';x.listeners.search();
  assert.equal(x.visible.textContent,'1');
  assert.deepEqual(x.rows.filter(r=>!r.hidden).map(r=>r.textContent),['Gamma']);
});
