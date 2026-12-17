const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict')
const script=fs.readFileSync('theme.js','utf8')
let cookie='',storage={}
function page(fan){
 const root={style:{},dataset:{}},nodes=fan?{fanTheme:{}}:{casaTheme:{}}
 const media={matches:false,addEventListener(_,fn){this.update=fn}}
 const context={window:{addEventListener(){}},document:{documentElement:root,getElementById:k=>nodes[k],get cookie(){return cookie},set cookie(c){cookie=c},addEventListener(){}},
 matchMedia:()=>media,localStorage:{getItem:k=>storage[k],setItem:(k,v)=>storage[k]=v},setInterval(fn){context.check=fn}}
 vm.runInNewContext(script,context)
 return {root,nodes,media,context,theme:()=>root.dataset.r3theme}
}
const dash=page(false),app=page(true)
assert.equal(dash.nodes.casaTheme.value,'browser')
assert.equal(app.nodes.fanTheme.value,'casa')
function set(el,v){el.value=v;el.onchange()}
set(dash.nodes.casaTheme,'dark');app.context.check();assert.equal(app.theme(),'dark')
set(app.nodes.fanTheme,'light');assert.equal(app.theme(),'light')
assert.equal(page(true).theme(),'light')
set(app.nodes.fanTheme,'browser');app.media.matches=true;app.media.update();assert.equal(app.theme(),'dark')
set(dash.nodes.casaTheme,'light');app.context.check();assert.equal(app.theme(),'dark')
set(app.nodes.fanTheme,'casa');assert.equal(app.theme(),'light')
assert(fs.readFileSync('index.html','utf8').includes(script))
console.log('Dashboard, browser changes, inherited theme, overrides and reload passed')
