(() => {
 const root=document.documentElement
 const system=matchMedia('(prefers-color-scheme: dark)')
 const choices=['browser','light','dark']
 const get=(k,fallback)=>{try{return localStorage.getItem(k)||fallback}catch{return fallback}}
 const put=(k,v)=>{try{localStorage.setItem(k,v)}catch{}}
 function casa(){
  let c
  try{c=document.cookie.split('; ').find(x=>x.startsWith('r3_casa_theme='))?.split('=')[1]}catch{}
  return choices.includes(c)?c:'browser'
 }
 function setCasa(v){
  if(!choices.includes(v))return
  try{document.cookie='r3_casa_theme='+v+'; Path=/; Max-Age=31536000; SameSite=Lax'}catch{}
  put('r3.casa',v)
 }
 function resolve(v){return v==='browser'?(system.matches?'dark':'light'):v}
 function refresh(){
  const fan=document.getElementById('fanTheme'),dash=document.getElementById('casaTheme')
  const pref=get('r3.fan','casa'),v=choices.includes(pref)?pref:'casa'
  const parent=casa()
  if(dash)dash.value=parent
  if(fan)fan.value=v
  const active=resolve(fan&&v!=='casa'?v:parent)
  root.dataset.r3theme=active
  root.style.colorScheme=active
  const sample=document.getElementById('casaSample')
  if(sample)sample.dataset.r3theme=resolve(parent)
  const info=document.getElementById('resolved')
  if(info)info.textContent=(v==='casa'?'CasaOS · ':v==='browser'?'Browser · ':'')+(active==='dark'?'Dark':'Light')
 }
 function bind(){
  const dash=document.getElementById('casaTheme'),fan=document.getElementById('fanTheme')
  if(dash)dash.onchange=()=>{setCasa(dash.value);refresh()}
  if(fan)fan.onchange=()=>{put('r3.fan',fan.value);refresh()}
  refresh()
 }
 window.r3Theme={bind,refresh}
 bind()
 system.addEventListener('change',refresh)
 window.addEventListener('storage',refresh)
 window.addEventListener('focus',refresh)
 document.addEventListener('visibilitychange',refresh)
 let last=casa()
 setInterval(()=>{if(!document.hidden&&last!==casa()){last=casa();refresh()}},1500)
})()
