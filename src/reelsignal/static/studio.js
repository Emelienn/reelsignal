'use strict';

const $ = id => document.getElementById(id);
const token = document.querySelector('meta[name="reelsignal-token"]').content;
const MAX_SIZE = 4*1024*1024, MAX_FILES=16;
let selected = [], outputs = null, previewURL = null, busy=false;

function showError(message) {
  $('error').textContent=String(message);
  $('error').hidden=false;
  $('status').textContent='Report not created. Review the error and try again.';
}
function clearError(){ $('error').textContent=''; $('error').hidden=true; }
function cleanupResult(){
  outputs=null;
  $('result').hidden=true;
  $('preview').removeAttribute('src');
  if (previewURL) URL.revokeObjectURL(previewURL);
  previewURL=null;
}
function buttons(){
  $('run').disabled=busy || !selected.length;
  $('demo').disabled=busy;
  $('clear').disabled=busy || (!selected.length && !outputs);
  $('files').disabled=busy;
}
function selectFiles(files){
  if (busy) return;
  clearError();
  cleanupResult();
  selected=[];
  const list=Array.from(files);
  if(list.length>MAX_FILES || list.reduce((sum,f)=>sum+f.size,0)>MAX_SIZE){
    $('files').value='';
    renderFiles();
    showError('Choose up to 16 files totaling at most 4 MiB. Use CLI for larger data.');
    return;
  }
  if(list.some(f=>!(/\.(csv|json)$/i).test(f.name))){
    $('files').value='';
    renderFiles();
    showError('Only CSV and JSON files are supported.');
    return;
  }
  selected=list;
  renderFiles();
  $('status').textContent=selected.length?'Ready. Set comparison options and build report.':'Choose files or try the synthetic demo.';
}
function renderFiles(){
  const target=$('file-list');
  target.replaceChildren();
  for(const file of selected){
    const li=document.createElement('li');
    li.textContent=file.name+' · '+Math.max(.1,file.size/1024).toFixed(1)+' KiB';
    target.appendChild(li);
  }
  if(!selected.length){
    const li=document.createElement('li');
    li.textContent='No files selected';
    target.appendChild(li);
  }
  buttons();
}
function readNumber(id, positive=false, integer=false){
  const input=$(id);
  if(input.value.trim()==='') throw new Error('Fill in '+id);
  const number=Number(input.value);
  const limit=integer?1e15:100000;
  if(!Number.isFinite(number)||number<0||number>limit||(positive&&number<=0)||(integer&&!Number.isSafeInteger(number))){
    throw new Error('Invalid value for '+id);
  }
  return number;
}
function options(){
  return {
    age_hours:$('mode').value==='latest'?null:readNumber('age'),
    tolerance_hours:readNumber('tolerance'),
    window_hours:readNumber('window',true),
    forecast_hours:readNumber('horizon'),
    min_reach:readNumber('min-reach',false,true),
    min_views:readNumber('min-views',false,true),
    timeline_hours:$('timeline').value.trim(),
    segment_by:Array.from(document.querySelectorAll('.dimension:checked')).map(x=>x.value),
    delimiter:$('delimiter').value,
    decimal_comma:$('decimal-comma').checked,
    skip_invalid:$('skip-invalid').checked
  };
}
async function documentText(file){
  // Fatal decode prevents invalid UTF-8 bytes silently becoming replacement chars.
  let content;
  try {content=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());}
  catch {throw new Error(file.name+': expected UTF-8 text');}
  return {name:file.name,content};
}
async function build(demo=false){
  if(busy) return;
  busy=true;
  clearError();cleanupResult();buttons();
  $('status').textContent='Analyzing measured snapshots locally…';
  try {
    const opts=options();
    let mapping=null;
    if(!demo && $('mapping').value.trim()){
      try {mapping=JSON.parse($('mapping').value);} catch {throw new Error('Custom mapping must be valid JSON.');}
    }
    const files=demo?[]:await Promise.all(selected.map(documentText));
    const response=await fetch('/api/report',{
      method:'POST',headers:{'Content-Type':'application/json','X-ReelSignal-Token':token},
      body:JSON.stringify({demo,files,options:opts,mapping}),cache:'no-store',credentials:'omit',
      referrerPolicy:'no-referrer'
    });
    let data;
    try{data=await response.json();}catch{throw new Error('Studio returned an unreadable response.');}
    if(!response.ok||!data.ok) throw new Error(data.error||'Local analysis failed');
    outputs=data.outputs;
    $('snapshot-count').textContent=String(data.counts.snapshots);
    $('post-count').textContent=String(data.counts.selected)+'/'+String(data.counts.posts_total);
    $('excluded-count').textContent=String(data.counts.excluded);
    $('notice-count').textContent=String(data.notices);
    $('demo-indicator').hidden=!data.demo;
    previewURL=URL.createObjectURL(new Blob([outputs['report.html']],{type:'text/html;charset=utf-8'}));
    $('preview').src=previewURL;
    $('result').hidden=false;
    $('status').textContent='Report ready. Review the selected sample, limitations, and download the files.';
  }catch(error){showError(error.message||error);}
  finally{busy=false;buttons();}
}
function download(name){
  if(!outputs||!Object.hasOwn(outputs,name))return;
  const type=name.endsWith('.html')?'text/html':name.endsWith('.json')?'application/json':'text/csv';
  const url=URL.createObjectURL(new Blob([outputs[name]],{type:type+';charset=utf-8'}));
  const a=document.createElement('a');
  a.href=url;
  a.download=name;
  document.body.appendChild(a);a.click();a.remove();
  // Give the browser time to consume the object URL for its save dialog.
  setTimeout(()=>URL.revokeObjectURL(url),30_000);
}
$('files').addEventListener('change',e=>selectFiles(e.target.files));
$('drop-zone').addEventListener('dragover',e=>{ e.preventDefault(); if(!busy)$('drop-zone').classList.add('active'); });
$('drop-zone').addEventListener('dragleave',()=> $('drop-zone').classList.remove('active'));
$('drop-zone').addEventListener('drop',e=>{
  e.preventDefault();$('drop-zone').classList.remove('active');$('files').value='';selectFiles(e.dataTransfer.files);
});
$('mode').addEventListener('change',()=>{$('age').disabled=$('mode').value==='latest';});
$('run').addEventListener('click',()=>build(false));
$('demo').addEventListener('click',()=>build(true));
$('clear').addEventListener('click',()=>{
  if(busy)return;
  selected=[];$('files').value='';$('mapping').value='';clearError();cleanupResult();renderFiles();
  $('status').textContent='Session cleared. Choose files or try the demo.';
});
for(const button of document.querySelectorAll('[data-download]'))button.addEventListener('click',()=>download(button.dataset.download));
window.addEventListener('pagehide',()=>{if(previewURL)URL.revokeObjectURL(previewURL);});
buttons();
