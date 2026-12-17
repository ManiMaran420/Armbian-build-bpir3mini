// Node-only DOM fixtures. No network calls.
const assert=require('node:assert/strict'),fs=require('fs'),vm=require('vm');
const read=f=>fs.readFileSync(f,'utf8');
function fixture(html){
 const nodes={};
 function element(){
   return {value:'',checked:false,hidden:false,textContent:'',rows:[],classList:{toggle(){}},
      replaceChildren(){this.rows=[]},insertRow(){const row=element();this.rows.push(row);return row},
      insertCell(){return this.insertRow()},append(b){this.rows.push(b)},showModal(){},close(){}};
 }
 for(const [,id] of html.matchAll(/\bid="([^"]+)"/g)){assert(!nodes[id],id);nodes[id]={...element(),id}}
 const buttons=[...html.matchAll(/data-action="([^"]+)"/g)].map(([,action])=>({...element(),dataset:{action}}));
 return {nodes,document:{getElementById(id){assert(nodes[id],id);return nodes[id]},createElement:element,
  querySelectorAll(q){return q==='button'||q==='[data-action]'?buttons:Object.keys(nodes).filter(k=>q.includes(k.split('-')[0]+'-')).map(k=>nodes[k])},
  querySelector(){return buttons.find(b=>b.dataset.action==='vendor-bands')}},
  location:{hash:'#status'},window:{},setInterval(){},confirm:()=>false};
}
(async()=>{
 for(const mode of ['fan','router']){
   const html=read('index.html').replace("'demo'","'"+mode+"'"),ctx=fixture(html);
   vm.runInNewContext(html.split('<script>')[1].split('</script>')[0],ctx);
   assert.match(ctx.fan({ready:true,CPU:41,state:2}),/5 min/);
   assert.match(ctx.router({carrier:'<img>',ports:['eth1']}),/&lt;img&gt;/);
   assert.equal(ctx.nodes['nav-'+mode].className,'selected');
 }
 const folder=fs.existsSync('modem/index.html')?'modem/':'../rootfs/opt/r3mini-modem/';
 const ctx=fixture(read(folder+'index.html')),n=ctx.nodes,calls=[];
 ctx.fetch=async(url,o)=>{
   const data=o.body?JSON.parse(o.body):{};
   if(data.action)calls.push(data);
   return {ok:true,json:async()=>({info:{},signal:{},result:data.action==='sms'?
    [['8',{'sms.properties.state':'received','sms.content.text':'<script>','sms.content.number':'+33123456'}],
     ['9',{'sms.properties.state':'sent'}]]:'OK'})}
 };
 vm.runInNewContext(read(folder+'app.js'),ctx);
 for(const page of ['sa','nsa','lte']){
    ctx.location.hash='#'+page;ctx.route();assert.equal(n['page-bands'].hidden,false);
    assert.equal(ctx.payload('vendor-bands').bandkind,page);
 }
 ctx.location.hash='#inbox';ctx.route();await new Promise(setImmediate);
 assert.equal(n.rows.rows.length,1);assert.equal(n.rows.rows[0].rows[2].textContent,'<script>');
 n.filter.value='nothing';ctx.renderInbox();assert.equal(n.rows.rows.length,0);
 n.filter.value='';ctx.renderInbox();n.rows.rows[0].rows[3].rows[0].onclick();assert.equal(n.number.value,'+33123456');
 ctx.location.hash='#send';ctx.route();n.message.value='hello';n.pin.value='1234';
 await ctx.perform('send-sms');assert.equal(calls.length,1);
 ctx.confirm=()=>true;await ctx.perform('send-sms');
 assert.deepEqual(calls.at(-1),{action:'send-sms',number:'+33123456',message:'hello'});
 assert.equal(n.message.value,'');ctx.confirm=()=>false;
 await ctx.perform('delete-sms','8');assert.equal(calls.length,2);
 console.log('Fan, router, LTE/SA/NSA, SMS filtering, reply, confirmation and payload checks passed');
})().catch(e=>{console.error(e);process.exitCode=1});
