const $ = s => document.querySelector(s);
const fmt = n => n == null ? '—' : (n / 100).toLocaleString('en-IN', { style: 'currency', currency:'INR' });
const title = code => code.replace(/^R_/, '').replaceAll('_', ' ').toLowerCase().replace(/^./, c => c.toUpperCase());
const node = (tag, text, cls='') => {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = cls;
  return el;
};
const readOnly=document.body.hasAttribute('data-readonly');
if(readOnly){
  const mode=$('#mode');
  mode.options[1].value='Shadow';
  mode.options[1].text='All';
  mode.value='Shadow';
  mode.lastElementChild.remove();
  $('.upload input').disabled=true;
}
let cases = [], current, opened, page = 0;
const fields = {number:'Invoice number',issued:'Issue date',supplier:'Supplier',gstin:'Supplier GSTIN',cgst:'CGST',sgst:'SGST',igst:'IGST',total:'Total'};
const money = ['total','cgst','sgst','igst'];

function notice(text=''){
  $('#notice').hidden = !text;
  $('#notice').textContent = text;
}
async function request(url, options){
  const res = await fetch(url,options);
  if (!res.ok) throw Error((await res.json()).detail || 'Request failed');
  return res.json();
}

async function refresh(selected){
  cases = await request('/queue');
  const dropdown = $('#reason'), last = dropdown.value;
  dropdown.length = 1;
  for (const reason of new Set(cases.flatMap(d=>d.reasons))) dropdown.add(new Option(title(reason),reason));
  dropdown.value = last;
  renderQueue(selected);
}
function renderQueue(selected){
  const mode = $('#mode').value;
  const q = $('#search').value.toLowerCase();
  const reason = $('#reason').value;
  const rows = cases.filter(d => {
    const i = d.result.invoice;
    return (mode==='History' ? d.outcome : !d.outcome && (mode==='Shadow'||d.decision==='REVIEW'))
      && (!reason || d.reasons.includes(reason))
      && [i.number,i.supplier].some(s=>(s||'').toLowerCase().includes(q));
  });
  $('#count').textContent = rows.length;
  $('#list').replaceChildren();
  rows.forEach(d=>{
    const i = d.result.invoice, b=node('button',''), row=node('div','','row');
    b.id='d'+d.id;
    row.append(node('span',i.supplier || 'Unknown supplier'), node('span',fmt(i.total)));
    b.append(row,node('small',(i.number||'No number')+'  ·  '+(i.issued||'No date')),
      node('span',d.outcome||title(d.reasons[0]||'Proposed'),d.reasons.length && !d.outcome?'badge risk':'badge'));
    b.onclick=()=>openDocument(d);
    $('#list').append(b);
  });
  if (rows.length) openDocument(rows.find(d=>d.id===selected)||rows[0]);
  else {
    current=null;
    $('#inside').replaceChildren(node('h2','No matching invoices'));
    $('footer').hidden=true;
    $('#source').style.visibility='hidden';
  }
}
function showPage(index,span){
  if(!current || index<0 || index>=current.pages)return;
  page=index;
  $('#page').textContent=(page+1)+' / '+current.pages;
  $('#prev').disabled=!page;
  $('#next').disabled=page+1>=current.pages;
  $('#preview').src='/image/'+current.id+'/'+page;
  const marker=$('#mark');
  marker.hidden=!span;
  if(span){
    const [x,y,x2,y2]=span.box;
    Object.assign(marker.style,{left:x*100+'%',top:y*100+'%',width:(x2-x)*100+'%',height:(y2-y)*100+'%'});
  }
}
async function openDocument(d){
  current=d;
  notice();
  opened=new Date().toISOString();
  $('#source').style.visibility='visible';
  $('nav .active')?.classList.remove('active');
  $('#d'+d.id).classList.add('active');
  const panel=$('#inside'), i=d.result.invoice;
  panel.replaceChildren();
  panel.scrollTop=0;
  $('footer').hidden=!!d.outcome;
  $('#meta').textContent=d.mode+' · '+(d.quality*100).toFixed(1)+'% read quality';
  showPage(0);
  const head=node('div','','title');
  head.append(node('h2',i.number||'Missing number'),node('span',d.outcome|| (d.reasons.length?'Needs review':'Proposed'),d.reasons.length?'badge risk':'badge'));
  const summary=node('div','','summary');
  const traceButton=node('button','View trace','view-trace');
  if(typeof showTrace==='function')traceButton.onclick=()=>showTrace(d.id);
  else {
    traceButton.textContent='About traces';
    traceButton.onclick=()=>notice('Run LedgerLens locally to inspect live stage timings and export a redacted trace.');
  }
  summary.append(node('span',(i.supplier||'Unknown supplier')+'  ·  '+fmt(i.total)),traceButton);
  panel.append(head,summary);
  if(d.reasons.length){
    const reasons=node('div','','issue');
    reasons.append(node('strong',d.reasons.map(title).join(' · ')));
    d.findings.forEach(f=>reasons.append(node('div',f.code+' · '+f.message)));
    if(d.result.conflicts.length){
      const disputed=d.result.conflicts.map(k=>fields[k]||title(k)).join(', ');
      reasons.append(node('strong','Check the original document · '+disputed));
      const editable=d.result.conflicts.every(k=>Object.hasOwn(fields,k));
      reasons.append(node('div',editable
        ? 'Conflicting fields are blank. Verify and enter each value before approval.'
        : 'A conflict needs a separate review. Escalate this invoice.'));
    }
    panel.append(reasons);
  }
  panel.append(node('h3','Extracted fields'),node('p','Select a field to locate its source. Amounts in INR.','sub'));
  const form=node('div','','fields');
  for (const [field,label] of Object.entries(fields)){
    const wrap=node('label',label), input=node('input','');
    input.name=field;
    input.value=i[field]==null?'':money.includes(field)?(i[field]/100).toFixed(2):i[field];
    if(d.result.conflicts.includes(field)){
      input.placeholder='Verify source';
      input.classList.add('disputed');
    }
    input.defaultValue=input.value;
    input.readOnly=readOnly||!!d.outcome;
    input.onfocus=()=>{
      const span=d.result.sources[field];
      showPage(span?.page??page,span);
    };
    wrap.append(input);
    form.append(wrap);
  }
  panel.append(form,node('h3','Bank match · '+title(d.proposal.status)));
  if(!d.proposal.candidates.length)panel.append(node('p','No eligible debit found within 90 days.','sub'));
  d.proposal.candidates.forEach(t=>{
    const evidence=node('div','','evidence');
    evidence.append(node('strong',t.ref+'  ·  '+fmt(t.paise)+'  ·  '+Math.round(t.score*100)+'/100'),
      node('div',t.narration+'  ·  +'+t.days+' days'),
      node('small',Object.entries(t.parts).filter(([,v])=>v).map(([k,v])=>title(k)+' +'+Math.round(v*100)).join(' · ')));
    if(t.group.length)evidence.append(node('div','Grouped with '+t.group.join(', ')));
    panel.append(evidence);
  });
  if(d.outcome){
    const audit=await request('/audit/'+d.id);
    if (current!==d) return;
    panel.append(node('h3','Review history'));
    for (const event of audit){
      const data=JSON.parse(event.payload);
      panel.append(node('div',event.actor+' · '+event.action+' · '+event.at,'evidence'));
      if(data.after)for(const k of Object.keys(fields)){
        if(data.before[k]!==data.after[k])panel.append(node('p',fields[k]+': '+data.before[k]+' → '+data.after[k]+(money.includes(k)?' paise':'')));
      }
    }
  }
}
async function act(action){
  if(readOnly||!current||current.outcome)return;
  const edits={};
  for(const input of document.querySelectorAll('.fields input')){
    if(input.value===input.defaultValue) continue;
    let val=input.value.trim();
    if(money.includes(input.name)&&val){
      if(!/^-?\d{1,10}(\.\d{1,2})?$/.test(val))return notice('Enter amounts with up to two decimals.');
      const [whole,fraction='']=val.split('.');
      val=whole+fraction.padEnd(2,'0');
    }
    edits[input.name]=val;
  }
  const actor=$('#actor').value;
  if(!actor.trim())return notice('Enter a reviewer name.');
  try{
    await request('/review/'+current.id,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({actor,action,edits,opened})});
    notice();
    await refresh();
  }catch(e){notice(e.message);}
}
$('#prev').onclick=()=>showPage(page-1);
$('#next').onclick=()=>showPage(page+1);
$('#search').oninput=$('#mode').onchange=$('#reason').onchange=()=>renderQueue();
const actions=['Duplicate','Escalated','Rejected','Approved'];
document.querySelectorAll('#actions button').forEach((b,n)=>{
  b.textContent=['Duplicate','Escalate','Reject','Approve'][n];
  b.title='Alt + '+(n+1);
  b.onclick=()=>act(actions[n]);
});
document.onkeydown=e=>{
  if($('#journey').open)return;
  if(e.altKey && /^Digit[1-4]$/.test(e.code)){
    e.preventDefault();
    act(actions[+e.code.slice(-1)-1]);
  }
};
$('.upload input').onchange=async e=>{
  const file=e.target.files[0];
  if(!file)return;
  const data=new FormData();
  data.set('file',file);
  notice('Reading locally…');
  try{
    const r=await request('/upload',{method:'POST',body:data});
    $('#mode').value=r.reviewed?'History':'Shadow';
    $('#reason').value='';$('#search').value='';
    await refresh(r.id);
    if(r.existing)notice(r.reviewed?'Already reviewed. Showing the recorded decision.':'Already in the inbox. Showing the original.');
  }catch(e){notice(e.message);}
  finally{e.target.value='';}
};
if(readOnly){
  $('.upload').remove();
  $('footer').replaceChildren();
}
refresh().catch(e=>notice(e.message));

const stages = {
  'read':'Read document',
  'rules.extract':'Extract · exact labels',
  'local.extract':'Extract · classifier',
  'rules.match':'Match · exact labels',
  'rules.validate':'Validate · exact labels',
  'local.match':'Match · classifier',
  'local.validate':'Validate · classifier',
  'route':'Quality gate'
};
const origins = {seed:'Demo batch · cache enabled', upload:'Local upload', batch:'Folder import', legacy:'Earlier record'};
const duration = us => us<1000 ? us+' µs' : us<1e6 ? (us/1000).toFixed(2)+' ms' : (us/1e6).toFixed(2)+' s';
const countLabel = (n, word) => n+' '+word+(n===1?'':'s');

function timingChart(trace){
  const chart=node('section','','chart');
  const head=node('div','','title');
  const controls=node('div','','chart-switch');
  const active=node('button','Active work'), elapsed=node('button','Elapsed');
  controls.append(active,elapsed);
  head.append(node('h3','Stage timings'),controls);
  const rows=node('div','');
  const note=node('p','','trace-note');
  chart.append(head,rows,note);
  const total=trace.spans.reduce((sum,s)=>sum+s.duration_us,0);
  function draw(wall){
    active.setAttribute('aria-pressed',String(!wall));
    elapsed.setAttribute('aria-pressed',String(wall));
    rows.replaceChildren();
    const scale=Math.max(1,wall?trace.elapsed_us:total);
    for (const span of trace.spans){
      const row=node('div','','span-row');
      const track=node('div','','track');
      const bar=node('div','',span.name.startsWith('rules.')?'rules-bar':'local-bar');
      bar.style.width=(100*span.duration_us/scale)+'%';
      bar.style.left=(wall?100*span.offset_us/scale:0)+'%';
      track.append(bar);
      row.append(node('span',stages[span.name]),track,node('span',duration(span.duration_us)));
      rows.append(row);
    }
    note.textContent=wall
      ? 'From the start of reading to the routing decision. Gaps include batch work on other documents and unmeasured setup.'
      : 'Bars show each stage’s share of active work. Exact labels provide a comparison. The quality gate uses the classifier.';
  }
  active.onclick=()=>draw(false);
  elapsed.onclick=()=>draw(true);
  draw(false);
  return chart;
}

function renderTrace(data, key, body){
  const t=data.trace;
  const context=node('p',origins[data.source]+'  ·  '+data.mode+'  ·  '+countLabel(data.pages,'page'),'trace-context');
  const stats=node('div','','trace-stats');
  const metrics=t
    ? [['Active work',duration(t.spans.reduce((sum,s)=>sum+s.duration_us,0))],['Elapsed',duration(t.elapsed_us)]]
    : [['Policy time',duration(data.policy_us)]];
  metrics.push(['Decision',data.decision==='REVIEW'?'Needs review':'Proposed']);
  for (const [label,value] of metrics){
    const card=node('div','');
    card.append(node('small',label),node('strong',value));
    stats.append(card);
  }
  body.replaceChildren(context,stats);
  if(t) body.append(timingChart(t));
  else body.append(node('p','This record predates tracing. Only the policy total was recorded. Add a new synthetic invoice to inspect individual stages.','evidence'));
  const outcome=node('div','','trace-outcome');
  const items=[
    ['Source evidence',countLabel(data.fields,'field')+' · '+countLabel(data.conflicts,'conflict')],
    ['Bank match',title(data.match)+' · '+countLabel(data.candidates,'candidate')],
    ['Checks',countLabel(data.findings,'finding')+' · '+countLabel(data.reasons,'review reason')],
    ['Human review',(data.review||(readOnly?'Disabled in preview':'Pending'))+(data.review_us==null?'':' · '+duration(data.review_us)+' since open')]
  ];
  for(const [name,value] of items){
    const row=node('div','');
    row.append(node('span',name), node('strong',value));
    outcome.append(row);
  }
  body.append(outcome);
  const bottom=node('div','','trace-bottom');
  const info=node('div','');
  if(t)info.append(node('code',t.trace_id));
  info.append(node('p','No invoice values, file paths or reviewer names.','trace-note'));
  const link=node('a','Save JSON');
  link.href='/trace/'+key;
  link.download='ledgerlens-trace.json';
  const downloads=node('div','','trace-links');
  downloads.append(link);
  if(t && !readOnly){
    const otlp=node('a','Save OTLP');
    otlp.href='/trace/'+key+'/otlp';
    otlp.download='ledgerlens-otlp.json';
    otlp.title='OpenTelemetry JSON with fresh IDs and rebased times';
    downloads.append(otlp);
  }
  bottom.append(info,downloads);
  body.append(bottom);
}

$('#close-trace').onclick=()=>$('#journey').close();
let traceRequest=0;
async function showTrace(key){
  const token=++traceRequest, dialog=$('#journey'), body=$('#trace-body');
  body.textContent='Loading trace…';
  dialog.showModal();
  try{
    const data=await request('/trace/'+key);
    if(dialog.open && token===traceRequest)renderTrace(data,key,body);
  }catch{
    if(token===traceRequest)body.textContent='Trace unavailable. Close and try again.';
  }
}
