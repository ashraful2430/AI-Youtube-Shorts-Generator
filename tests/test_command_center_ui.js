// Renderer smoke only: deliberately does not claim browser or visual coverage.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
 constructor(tag='div'){this.tag=tag;this.children=[];this.textContent='';this.attributes={};this.classList={toggle:()=>true};}
 append(...items){this.children.push(...items);}
 after(n){this.append(n);}
 replaceChildren(...items){this.children=items;}
 setAttribute(k,v){this.attributes[k]=v;}
 removeAttribute(k){delete this.attributes[k];}
 pause(){} focus(){} select(){} load(){} scrollIntoView(){} showModal(){} close(){}
 get hash(){return this.href;}
 get disabled(){return this._disabled;} set disabled(v){this._disabled=v;}
}
const elements={},handlers={},docHandlers={},intervals=[],copied=[],opened=[];
const fixture={system:{},campaigns:[{id:'tyr',name:'Tyr',status:'ACTIVE',mode:'CONTROLLED PILOT',production_allowed:false,pilot:{max_outputs:2},local_assets:[],pending_downloads:8,clips:[{id:'clip1',title:'Sample',url:'/run/r1/same.mp4',path:'same.mp4',stage:'Review draft',duration:27}]}],jobs:[],history:[],settings:{root:'workspace'},checkpoint:'Checkpoint evidence'};
const context={console,location:{hash:'#workspace',origin:'http://127.0.0.1:8765'},navigator:{clipboard:{writeText:async t=>copied.push(t)}},data:{session:'tok',campaigns:[{id:'tyr',name:'Tyr',clips:[{id:'clip1',title:'Sample',path:'same.mp4',url:'/run/r1/same.mp4'}]}],run:{id:'r1',title:'Run',versions:[{name:'Duplicate',path:'same.mp4',url:'/run/r1/same.mp4'}]}},refresh:async()=>{},setTimeout:()=>{},setInterval:(fn,ms)=>intervals.push(ms),window:{addEventListener:(k,fn)=>handlers[k]=fn},document:{hidden:false,body:new Element(),createElement:t=>new Element(t),getElementById:id=>elements[id]??=new Element(),querySelector:()=>new Element(),querySelectorAll:q=>q==='#ccNav a'?elements.ccNav.children:[],addEventListener:(k,fn)=>docHandlers[k]=fn},fetch:async(url,opts)=>{if(opts?.method==='POST'&&url==='/api/open-folder')opened.push(JSON.parse(opts.body));return {ok:true,json:async()=>url==='/api/accounts'?[]:fixture};}};
const all=n=>[n,...n.children.flatMap(all)];
(async()=>{
 vm.runInNewContext(fs.readFileSync(require('node:path').join(__dirname,'../command-center.js'),'utf8'),context);
 await new Promise(resolve=>setImmediate(resolve));
 // exactly the two primary pages
 assert.equal(elements.ccNav.children.length,2);

 context.location.hash='#workspace';handlers.hashchange();
 assert.equal(elements.legacyStudio.hidden,true);
 const workspaceNodes=all(elements.ccPage);
 assert(workspaceNodes.find(n=>n.textContent==='What will you create?'));
 const start=workspaceNodes.find(n=>n.tag==='button'&&n.textContent==='Start task');
 assert(start&&start.disabled,'Start task must stay disabled until execution is actually connected');
 const copyPrompt=workspaceNodes.find(n=>n.tag==='button'&&n.textContent==='Copy prompt');
 await copyPrompt.onclick();
 assert(copied.at(-1).includes('Campaign: tyr'),'copied prompt must include the real campaign id');

 context.location.hash='#clips';handlers.hashchange();
 const clipsNodes=all(elements.ccPage);
 assert(clipsNodes.find(n=>n.textContent==='My Clips'));
 const reviewButtons=clipsNodes.filter(n=>n.tag==='button'&&n.textContent==='Review & edit');
 assert.equal(reviewButtons.length,1,'the same file (same.mp4) appears in both campaign clips and run.versions and must be deduplicated into one card, not two');
 const reviewButton=reviewButtons[0];
 reviewButton.onclick();
 const editorNodes=all(elements.ccPage);
 assert(editorNodes.find(n=>n.tag==='h2'&&n.textContent==='Make it better'),'editor should open for the selected clip');
 assert(editorNodes.find(n=>n.tag==='summary'&&n.textContent==='Editing tools - not connected'),'unimplemented editing controls must say so, not pretend to work');

 // old 8-page routes redirect instead of 404ing, so bookmarks still resolve
 for(const old of ['#video','#review','#overview','#campaigns','#analytics','#history','#settings','#missing']){
  context.location.hash=old;handlers.hashchange();
  assert(['workspace','clips'].includes(context.location.hash),'old route '+old+' must fall back to a real page, got '+context.location.hash);
 }

 // settings drawer opens via the gear icon
 context.location.hash='#workspace';handlers.hashchange();
 elements.settingsButton.onclick();
 assert.equal(elements.drawerTitle.textContent,'Settings');

 assert.deepEqual(intervals,[15000,300000]);
 console.log('2/2 route renderers passed; editor, dedup, settings drawer, disabled-start honesty, legacy-route fallback and polling checks passed. No rendered browser verification.');
})().catch(e=>{console.error(e);process.exitCode=1;});
