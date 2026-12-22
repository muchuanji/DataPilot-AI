// Minimal DOM test harness for rendering behavior; not a browser visual test.
const vm=require('node:vm'), fs=require('node:fs'), assert=require('node:assert/strict');
class Node {
 constructor(tag){this.tagName=tag;this.children=[];this.style={};this.value='';this.listeners={};this._text='';}
 append(...nodes){this.children.push(...nodes)}
 replaceChildren(...nodes){this.children=nodes;this._text=''}
 set textContent(v){this._text=String(v);this.children=[]}
 get textContent(){return this._text+this.children.map(c=>c.textContent).join('')}
 addEventListener(name,fn){this.listeners[name]=fn}
}
const nodes=new Map();
const document={createElement:tag=>new Node(tag),createTextNode:text=>{const n=new Node('#text');n.textContent=text;return n},getElementById:id=>{if(!nodes.has(id))nodes.set(id,new Node('div'));return nodes.get(id)}};
const ctx=vm.createContext({document,console});
const code=fs.readFileSync('datapilot/static/app.js','utf8');
vm.runInContext(code.slice(0,code.indexOf("$('mode').addEventListener('change',setModeHint)")),ctx);
const find=(node,tag)=>[...(node.tagName===tag?[node]:[]),...node.children.flatMap(x=>find(x,tag))];
const evidence=[{id:'E1',tool:'run_sql',result:{columns:['month','orders','mom_pct'],rows:[['2026-01',100,null],['2026-02',85,-15],['2026-03',102,20]],sql:'SELECT ...'}}];
const data={mode:'llm',report:'## 已执行的计算\n\n| month | mom_pct |\n|---|---|\n| 2026-02 | -15 |\n\n- **已核对** <img src=x onerror=alert(1)>',trace:[{tool:'run_sql',status:'error',message:'unknown field',arguments:{sql:'bad'}},{tool:'run_sql',status:'ok',evidence:'E1',recovered_from:1}],evidence,verification:{accepted_claims:1,rejected_claims:0},chart:{evidence_id:'E1',label:'month',value:'mom_pct'}};
ctx.data=data;vm.runInContext('renderResult(data)',ctx);
assert.equal(find(nodes.get('report'),'table').length,1);
assert.equal(find(nodes.get('report'),'img').length,0);
assert.ok(nodes.get('report').textContent.includes('<img'));
assert.ok(nodes.get('chart-subtitle').textContent.includes('mom_pct'));
const chart=nodes.get('chart');
const all=(node)=>[node,...node.children.flatMap(all)];
assert.equal(all(chart).filter(n=>String(n.className).includes('negative')).length,1);
assert.ok(nodes.get('evidence-list').textContent.includes('unknown field'));
const select=find(chart,'select')[0];select.value='0';select.listeners.change();
assert.ok(nodes.get('chart-subtitle').textContent.includes('orders'));
console.log('Frontend DOM checks passed: Markdown table, text-only user content, preferred metric, signed bar, error details, metric switching.');
