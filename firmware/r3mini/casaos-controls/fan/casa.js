(() => {
 function mount(){
  const target=document.querySelector('#app .out-container .main-content > .contextmenu-canvas')
  if(!target||document.getElementById('r3Appearance'))return
  const row=document.createElement('section')
  row.id='r3Appearance'
  row.innerHTML='<label for="casaTheme">Appearance</label><select id="casaTheme"><option value="browser">Browser default</option><option value="light">Light</option><option value="dark">Dark</option></select><a target="_blank" rel="noopener noreferrer" id="r3FanLink">Fan Control ↗</a><a target="_blank" rel="noopener noreferrer" id="r3WidgetLink">Widget ↗</a>'
  const host=location.hostname==='localhost'?'localhost':'127.0.0.1'
  const url='http://'+host+':8891/'
  row.querySelector('#r3FanLink').href=url+'#fan'
  row.querySelector('#r3WidgetLink').href=url+'#widget'
  if(location.hostname!==host){
   const note=document.createElement('small')
   note.textContent='For fan access and shared themes, open CasaOS and Fan Control through the same localhost SSH tunnel.'
   row.append(note)
  }
  target.prepend(row)
  window.r3Theme.bind()
 }
 let scheduled=false
 new MutationObserver(()=>{
  if(!scheduled&&!document.getElementById('r3Appearance')){
   scheduled=true
   requestAnimationFrame(()=>{scheduled=false;mount()})
  }
 }).observe(document.body,{childList:true,subtree:true})
 mount()
})()
