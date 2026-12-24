const $ = s => document.querySelector(s);
const fmt = n => n == null ? '—' : (n / 100).toLocaleString('en-IN', { style: 'currency', currency:'INR' });
const title = code => code.replace(/^R_/, '').replaceAll('_', ' ').toLowerCase().replace(/^./, c => c.toUpperCase());
const node = (tag, text, cls='') => {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = cls;
  return el;
};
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
  panel.append(head,node('p',(i.supplier||'Unknown supplier')+'  ·  '+fmt(i.total),'sub'));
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
    input.readOnly=!!d.outcome;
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
  if(!current||current.outcome)return;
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
refresh().catch(e=>notice(e.message));
