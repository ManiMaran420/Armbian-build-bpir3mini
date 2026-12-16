const $ = id => document.getElementById(id);
let busy = false;
const confirmations = {reset:"Reset the modem? Mobile data will disconnect.",disable:"Disable the radio?",puk:"Verify the PUK and new PIN. Continue?",pin:"Verify the PIN. Continue?", "send-sms":"Send this SMS? Operator charges may apply.", "delete-sms":"Delete this message?",mode:"Change the network mode?",bands:"Change the allowed bands?"};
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
    $("details").textContent = Object.entries({...info,...signal}).map(([k,v])=>k.replace(/^modem\./,"")+": "+v).join("\n");
  } catch(e) { $("badge").textContent = "Modem unavailable"; $("details").textContent = e.message; for(const key of ["connection","network","quality"]) $(key).textContent="—"; }
}
async function perform(action) {
  if(busy || (confirmations[action] && !confirm(confirmations[action]))) return;
  busy = true;
  document.querySelectorAll("button").forEach(b=>b.disabled=true);
  $("result").textContent = "Working…";
  const data={action,apn:$("apn").value,ip:$("ip").value,roaming:$("roaming").checked,
    mode:$("mode").value,bands:$("bands").value,operator:$("operator").value,
    number:$("number").value,message:$("message").value,id:$("smsid").value,
    pin:$("pin").value,puk:$("puk").value};
  try { const r=await api("/api/action",data); $("result").textContent=typeof r.result==="string"?(r.result||"Done."):JSON.stringify(r.result,null,2); }
  catch(e) { $("result").textContent=e.message; }
  finally { $("pin").value=""; $("puk").value=""; busy=false; document.querySelectorAll("button").forEach(b=>b.disabled=false); refresh(); }
}
document.querySelectorAll("[data-action]").forEach(b=>b.addEventListener("click",()=>perform(b.dataset.action)));
$("refresh").addEventListener("click",refresh);
refresh();setInterval(refresh,10000);
