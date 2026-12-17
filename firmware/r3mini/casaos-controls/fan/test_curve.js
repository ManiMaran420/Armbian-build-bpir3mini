const fs=require('fs'),vm=require('vm'),assert=require('assert/strict')
const html=fs.readFileSync('index.html','utf8')
const script=html.split('<script>')[1].split('</script>')[0]
const nodes={days:{value:365},saved:{},ptTemp:{},ptPwm:{},enabled:{checked:true},record:{checked:true},
 tempOut:{},pwmOut:{},point0:{},point1:{},point2:{},point3:{},point4:{},apply:{},steps:{setPointerCapture(){},hasPointerCapture(){return true},getBoundingClientRect(){return {left:0,top:0,width:360,height:204}}}}
for(let n=0;n<5;n++)Object.assign(nodes["point"+n],{style:{},setAttribute(){}})
let csv,policy
const ctx={$:id=>nodes[id],save:v=>policy=v,document:{createElement(){return {click(){}}}},
 Blob,URL:{createObjectURL(blob){csv=blob}},setTimeout(){}}
vm.runInNewContext(script.slice(script.indexOf('const defaults='),script.indexOf('let data,key'))+'mountEditor(save);exportRows([[100,53,null,65,2]],1000)',ctx)
nodes.steps.onpointerdown({type:'pointerdown',clientX:205,clientY:92})
nodes.steps.onpointermove({clientX:216,clientY:100})
nodes.apply.onclick()
assert.equal(policy.points.length,5)
assert.equal(policy.points[2][0],57)
assert.equal(policy.points[2][1],141)
assert.equal(policy.record,true)
nodes.point4.onclick()
assert(nodes.ptPwm.disabled)
assert.equal(vm.runInNewContext('pwmAt(defaults.points,50)',ctx),160)
csv.text().then(text=>assert.match(text,/1970-01-01T00:01:40.000Z,53,,65,2/))
