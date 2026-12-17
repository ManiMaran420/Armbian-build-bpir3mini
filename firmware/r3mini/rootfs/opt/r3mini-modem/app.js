const $ = id => document.getElementById(id);
let busy = false;
const confirmations = {ussd:"Submit this code to your carrier? It may change services or incur charges.","cell-lock":"Lock the requested cell? Data may not reconnect.","cell-unlock":"Clear the selected cell lock?","vendor-bands":"Run band control? The radio may disconnect.","cells":"Read vendor diagnostics? This temporarily disconnects cellular.","at":"Run this raw AT command? It may change persistent modem settings.","flash-start":"Start firmware upgrade? Do not interrupt power or USB.",reset:"Reset the modem? Mobile data will disconnect.",disable:"Disable the radio?",puk:"Verify the PUK and new PIN. Continue?",pin:"Verify the PIN. Continue?", "send-sms":"Send this SMS? Operator charges may apply.", "delete-sms":"Delete this message?",mode:"Change the network mode?",bands:"Change the allowed bands?"};
async function api(url, body) {
  const options = body ? {method:"POST",headers:{"Content-Type":"application/json","X-R3Mini-Request":"1"},body:JSON.stringify(body)} : {};
  const response = await fetch(url,options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Request failed");
  return data;
}
async function refresh() {
  if (busy) return;
  try {
    const {info, signal} = await api("/api/status");
    $("badge").textContent = "Modem detected";
    $("connection").textContent = info["modem.generic.state"] || "—";
    $("network").textContent = info["modem.3gpp.operator-name"] || info["modem.generic.access-technologies.value[1]"] || "—";
    $("quality").textContent = (info["modem.generic.signal-quality.value"] || "—") + "%";
    const readings=Object.entries(signal||{}).filter(([k,v])=>/\.(rsrp|rsrq|snr|sinr|rssi)$/.test(k)&&v!=='--');
    $('signals').replaceChildren();
    $('signals').textContent=readings.length?'':'No measurements. Enable signal monitoring under Modem tools → Maintenance.';
    for(const [key,value] of readings){
      const row=document.createElement('div'),name=document.createElement('span'),number=document.createElement('strong');
      row.className='line';name.textContent=key.split('.').slice(-2).join(' ').toUpperCase();
      number.textContent=value+(/(rsrp|rssi)$/.test(key)?' dBm':' dB');
      row.append(name,number);$('signals').append(row);
    }
    $("details").textContent = Object.entries({...info,...signal}).map(([k,v])=>k.replace(/^modem\./,"")+": "+v).join("\n");
  } catch(e) { $("signals").textContent="Unavailable"; $("badge").textContent = "Modem unavailable"; $("details").textContent = e.message; for(const key of ["connection","network","quality"]) $(key).textContent="—"; }
}
let page='',items=[],generation=0;
const family={lte:'LTE',sa:'5G SA',nsa:'5G NSA'};
const value=id=>$(id).value;
function renderInbox(){
  const q=value('filter').toLowerCase();
  $('rows').replaceChildren();
  for(const [id,s] of items){
    const number=s['sms.content.number']||'',text=s['sms.content.text']||'';
    const date=s['sms.properties.timestamp']||s['sms.content.timestamp']||'—';
    if(![number,text,date].join(' ').toLowerCase().includes(q))continue;
    const row=$('rows').insertRow();
    for(const v of [number||'Unknown',date,text])row.insertCell().textContent=v;
    const actions=row.insertCell();
    if(/^\+?\d{3,15}$/.test(number)){
      const reply=document.createElement('button'); reply.textContent='Reply';
      reply.onclick=()=>{if(value('message')&&!confirm('Discard the current draft?'))return;
        $('number').value=number;$('message').value='';counter();location.hash='send'};
      actions.append(reply);
    }
    const save=document.createElement('button');save.textContent='Save as .txt file';
    save.onclick=()=>{
      const a=document.createElement('a');
      a.href=URL.createObjectURL(new Blob([[number,date,text].join('\n')],{type:'text/plain;charset=utf-8'}));
      a.download='sms-'+id+'.txt';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
    };actions.append(save);
    const del=document.createElement('button');del.className='danger';del.textContent='Delete';
    del.onclick=()=>perform('delete-sms',String(id));actions.append(del);
  }
  $('count').textContent=$('rows').rows.length+' of '+items.length+' received messages';
}
function payload(action,id){
  const fields={
    ussd:['code'],connect:['apn','ip'],mode:['mode'],bands:['bands'],register:['operator'],pin:['pin'],puk:['pin','puk'],
    'send-sms':['number','message'],'vendor-bands':['vendorbands'],at:['at'],
    'cell-lock':['cellkind','freq','pci','scs','nrband'],'cell-unlock':['cellkind'],'flash-start':['flashconfirm']
  };
  const data={action};
  for(const name of fields[action]||[])data[name]=value(name);
  if(action==='connect')data.roaming=$('roaming').checked;
  if(action==='delete-sms')data.id=id;
  if(action==='vendor-bands')data.bandkind=page;
  if(['at','cells','vendor-bands','cell-lock','cell-unlock','flash-start'].includes(action))data.maintenance=$('maintenance').checked;
  if(action==='flash-start')data.stablepower=$('stablepower').checked;
  return data;
}
async function perform(action,id){
  if(busy)return;
  const data=payload(action,id), start=generation;
  if(action==='send-sms'&&(!/^\+?\d{3,15}$/.test(data.number)||!data.message.trim())){
    $('result').textContent='Enter a valid recipient and message.';return;
  }
  const warning=action==='send-sms'?'Send SMS to '+data.number+'? Operator charges may apply.':
    action==='delete-sms'?'Permanently delete SMS '+id+' from the modem?':confirmations[action];
  if(warning&&!confirm(warning))return;
  busy=true;
  document.querySelectorAll('button').forEach(b=>b.disabled=true);
  $('result').textContent='Working…';
  let reload=false;
  try{
    const {result}=await api('/api/action',data);
    if(action==='sms'){
      if(page==='inbox'&&generation===start){
        items=result.filter(([,s])=>s['sms.properties.state']==='received'||s['sms.properties.pdu-type']==='deliver').sort((a,b)=>($('recent').checked?-1:1)*(Number(a[0])-Number(b[0])));
        renderInbox();
      }
      $('result').textContent='Inbox refreshed.';
    }else{
      if(action==='delete-sms'){items=items.filter(([n])=>String(n)!==id);renderInbox();reload=true}
      if(action==='send-sms'&&value('message')===data.message){$('message').value='';counter()}
      $('result').textContent=typeof result==='string'?(result||'Done.'):JSON.stringify(result,null,2);
    }
  }catch(e){$('result').textContent=e.message}
  finally{
    for(const id of ['pin','puk','flashconfirm'])$(id).value='';
    $('maintenance').checked=false;$('stablepower').checked=false;
    busy=false;document.querySelectorAll('button').forEach(b=>b.disabled=false);
    if(page==='inbox'&&(reload||generation!==start))perform('sms');else refresh();
  }
}
function counter(){$('length').textContent=Array.from(value('message')).length+' / 500 characters'}
function route(){
  generation++;
  const candidate=location.hash.slice(1);
  page=['status','radio','sim','lte','sa','nsa','inbox','send','ussd','smsconfig','tools','maintenance','firmware'].includes(candidate)?candidate:'status';
  const group=['radio','sim'].includes(page)?'status':['inbox','send','ussd','smsconfig'].includes(page)?'sms':
    ['firmware','maintenance'].includes(page)?'tools':family[page]?'bands':page;
  document.querySelectorAll('[id^="page-"]').forEach(el=>el.hidden=el.id!=='page-'+(group==='bands'?'bands':page));
  document.querySelectorAll('[id^="nav-"]').forEach(el=>el.classList.toggle('selected',el.id==='nav-'+group));
  document.querySelectorAll('.tabs a').forEach(el=>el.classList.toggle('on',el.hash==='#'+page));
  $('guard').hidden=!(group==='bands'||page==='tools'||page==='firmware');
  $('maintenance').checked=false;$('stablepower').checked=false;$('vendorbands').value='';
  $('family').textContent='Quectel RM520N-GL · '+(family[page]||'');
  bandLabel();items=[];$('rows').replaceChildren();$('filter').value='';$('count').textContent='';
  if(!busy)$('result').textContent='Ready.';
  if(page==='inbox')perform('sms');
}
function bandLabel(){document.querySelector('[data-action="vendor-bands"]').textContent=value('vendorbands').trim()?'Apply bands':'Read bands'}
$('vendorbands').oninput=bandLabel;
$('message').oninput=counter;
$('clearDraft').onclick=()=>{if(!value('message')||confirm('Clear this draft?')){$('message').value='';$('number').value='';counter()}};
$('filter').oninput=renderInbox;
document.querySelectorAll('[data-action]').forEach(b=>b.onclick=()=>perform(b.dataset.action));
$('refresh').onclick=refresh;
window.onhashchange=route;
route();refresh();setInterval(()=>{if(!document.hidden)refresh()},10000);
