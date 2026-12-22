const $ = id => document.getElementById(id);
let csvText=null, modelReady=false, busy=false, generation=0;
const format=v=>v==null?'—':typeof v==='number'?(Math.abs(v)>0&&Math.abs(v)<.001?v.toExponential(4):v.toLocaleString('zh-CN',{maximumFractionDigits:4})):String(v);
function el(tag,cls,text){const node=document.createElement(tag);if(cls)node.className=cls;if(text!==undefined)node.textContent=text;return node;}
async function api(path,body){
  const r=await fetch(path,{method:body?'POST':'GET',headers:body?{'Content-Type':'application/json'}:{},body:body?JSON.stringify(body):undefined});
  const data=await r.json();if(!r.ok)throw new Error(typeof data.detail==='string'?data.detail:'请求失败，请检查数据和输入。');return data;
}
function error(message){$('error').textContent=message;$('error').hidden=!message;}
function table(columns,rows){const tbl=el('table');const thead=el('thead');const tr=el('tr');columns.forEach(c=>tr.append(el('th',null,c)));thead.append(tr);tbl.append(thead);const tbody=el('tbody');rows.forEach(row=>{const rr=el('tr');row.forEach(v=>rr.append(el('td',null,format(v))));tbody.append(rr)});tbl.append(tbody);return tbl;}
async function loadProfile(){
  const p=await api('/api/profile',{csv_text:csvText});
  $('rows').textContent=format(p.rows);$('cols').textContent=p.columns.length;
  $('missing').textContent=format(p.missing_cells);$('duplicate').textContent=format(p.duplicates);
  $('dataset-detail').textContent=format(p.rows)+' 行 · '+p.columns.length+' 列';
  const cols=p.columns.map(c=>c.name);$('preview').replaceChildren(table(cols,p.preview.map(r=>cols.map(c=>r[c]))));
  const schema=el('div','schema');p.columns.forEach(c=>schema.append(el('span',null,c.name+' · '+c.type)));$('schema').replaceChildren(schema);
}
function setModeHint(){
  const isLlm=$('mode').value==='llm';
  $('mode-hint').textContent=isLlm?(modelReady?'LLM 已配置 · 工具结果发送至模型':'LLM 尚未配置'):'规则驱动 · 不发送外部请求';
}
function inline(target, text){
  for(const part of String(text).split(/(\*\*[^*]+\*\*|`[^`]+`)/)){
    if(part.startsWith('**')&&part.endsWith('**'))target.append(el('strong',null,part.slice(2,-2)));
    else if(part.startsWith('`')&&part.endsWith('`'))target.append(el('code',null,part.slice(1,-1)));
    else target.append(document.createTextNode(part));
  }
}
function markdown(target, content){
  const lines=String(content||'').split('\n');
  const cells=line=>line.trim().replace(/^\||\|$/g,'').split('|').map(x=>x.trim());
  for(let i=0;i<lines.length;i++){
    const line=lines[i].trim(); if(!line)continue;
    // Only parse simple markdown into DOM text nodes; never inject HTML.
    if(line.startsWith('|')&&lines[i+1]&&/^\s*\|[\s:|\-]+\|\s*$/.test(lines[i+1])){
      const columns=cells(line), rows=[];i+=2;
      while(i<lines.length&&lines[i].trim().startsWith('|')){const r=cells(lines[i]);if(r.length===columns.length)rows.push(r);i++;}
      i--;const wrap=el('div','table-wrap report-table');wrap.append(table(columns,rows));target.append(wrap);continue;
    }
    const h=line.match(/^(#{1,5})\s+(.+)/);if(h){const heading=el(h[1].length<=2?'h3':'h4','report-heading');inline(heading,h[2]);target.append(heading);continue;}
    const p=el('p',line.startsWith('- ')?'report-bullet':'report-line');inline(p,line);target.append(p);
  }
}
function renderChart(data){
  const {evidence=[]}=data; const chart=$('chart');chart.replaceChildren();chart.className='chart-body';
  const choices=[];
  for(const item of evidence){
    if(item.tool==='run_sql'){
      const {columns,rows}=item.result;
      if(!rows.length||columns.length<2)continue;
      const labelIndex=columns.findIndex((_,i)=>rows.some(r=>typeof r[i]==='string'));
      const defaultLabel=columns[labelIndex<0?0:labelIndex];
      const label=data.chart?.evidence_id===item.id&&columns.includes(data.chart?.label)?data.chart.label:defaultLabel;
      for(let i=0;i<columns.length;i++){if(columns[i]!==label&&rows.some(r=>typeof r[i]==='number')&&rows.every(r=>r[i]===null||typeof r[i]==='number'))choices.push({e:item.id,label,value:columns[i],name:item.id+' · '+columns[i]});}
    }else choices.push({e:item.id,stat:true,name:item.id+' · '+item.tool});
  }
  if(!choices.length){$('chart-subtitle').textContent='暂无适合绘制的序列';chart.append(el('p','empty','请查看证据表获取查询结果。'));return;}
  const selected=data.chart||{};
  let index=choices.findIndex(c=>c.e===selected.evidence_id&&((c.stat&&selected.stat)||c.value===selected.value));
  if(index<0)index=0;
  const chooser=el('select','chart-select');
  choices.forEach((c,i)=>{const opt=el('option',null,c.name);opt.value=String(i);chooser.append(opt)});chooser.value=String(index);
  const controls=el('div','chart-controls');controls.append(el('label',null,'显示指标'),chooser);chart.append(controls);
  const content=el('div','chart-content');chart.append(content);
  function bars(values){
    const nums=values.map(x=>x[1]).filter(x=>typeof x==='number');
    const min=Math.min(0,...nums),max=Math.max(0,...nums),span=max-min||1,zero=(-min/span)*100;
    for(const [label,value] of values){
      const rr=el('div','bar-row');const lbl=el('div','bar-label',format(label));lbl.title=format(label);rr.append(lbl);
      const track=el('div','bar-track'),bar=el('div','bar-fill'+(value<0?' negative':''));
      if(typeof value==='number'){bar.style.left=Math.min(zero,(value-min)/span*100)+'%';bar.style.width=Math.abs(value/span*100)+'%';track.append(bar);}
      if(min<0){const axis=el('div','zero-axis');axis.style.left=zero+'%';track.append(axis);}
      rr.append(track,el('div','bar-value',format(value)));content.append(rr);
    }
  }
  function draw(){
    content.replaceChildren();const c=choices[Number(chooser.value)];const item=evidence.find(x=>x.id===c.e);
    if(c.stat){
      const r=item.result;$('chart-subtitle').textContent='统计工具结果 · '+item.id;
      if(item.tool==='welch_test'){
        bars([[r.a,r.mean_a],[r.b,r.mean_b]]);
        content.append(el('p','chart-note','两组样本均值；显著性以检验结果为准。'));
      }
      const grid=el('div','kv');Object.entries(r).filter(([,v])=>typeof v==='number').slice(0,14).forEach(([k,v])=>{const box=el('div','kv-item');box.append(el('small',null,k),el('strong',null,format(v)));grid.append(box)});content.append(grid);return;
    }
    const {columns,rows}=item.result;const a=columns.indexOf(c.label),b=columns.indexOf(c.value);
    $('chart-subtitle').textContent=c.value+' · '+item.id;
    bars(rows.slice(0,20).map(r=>[r[a],r[b]]));content.append(el('p','chart-note','展示返回结果前 '+Math.min(rows.length,20)+' 行，NULL 不绘制。'));
  }
  chooser.addEventListener('change',draw);draw();
}
function renderResult(data){
  $('result-mode').textContent=data.mode==='llm'?'LLM Agent':'离线规则';$('result-mode').className='pill';
  const report=$('report');report.className='report-body';report.replaceChildren();
  if(data.mode==='llm'&&data.verification&&data.evidence.length){
    const v=data.verification;const status=el('div','verify-status');
    status.append(el('strong',null,'证据引用校验'),el('span',null,'通过 '+(v.accepted_claims||0)+' · 拒绝 '+(v.rejected_claims||0)));
    status.append(el('p','chart-note','数值来自实际工具；定性解读及 SQL 语义仍需人工审核。'));report.append(status);
  }
  markdown(report,data.report);
  const trace=$('trace');trace.replaceChildren();data.trace.forEach(t=>{const n=el('span','trace-pill '+t.status,(t.status==='ok'?'✓ ':'! ')+t.tool+(t.evidence?' · '+t.evidence:'')+(t.recovered_from?' · 修正成功':''));if(t.message)n.title=t.message;trace.append(n)});
  if(!data.trace.length)trace.append(el('span','empty-inline','未执行工具'));
  const list=$('evidence-list');list.replaceChildren();
  data.evidence.forEach((e,i)=>{const d=el('details','evidence-block');d.open=i===0;d.append(el('summary',null,e.id+' · '+e.tool));const c=el('div','evidence-content');if(e.result.sql)c.append(el('pre',null,e.result.sql));if(e.result.rows){const wrap=el('div','table-wrap');wrap.append(table(e.result.columns,e.result.rows));c.append(wrap);if(e.result.truncated)c.append(el('p','chart-note','结果仅保留前 100 行。'))}else c.append(el('pre',null,JSON.stringify(e.result,null,2)));d.append(c);list.append(d);});
  if(data.trace.some(t=>t.status==='error')){
    const failures=el('details','evidence-block');failures.append(el('summary',null,'查看失败调用与修正记录'));
    const body=el('div','evidence-content');
    data.trace.filter(t=>t.status==='error').forEach(t=>{body.append(el('p',null,t.message||'工具执行失败'));if(t.arguments)body.append(el('pre',null,JSON.stringify(t.arguments,null,2)));});
    failures.append(body);list.append(failures);
  }
  renderChart(data);
}
function clearResult(){renderResult({mode:$('mode').value,report:'数据源已更新，请重新发起分析。',evidence:[],trace:[]});$('result-mode').textContent='待分析';}
$('mode').addEventListener('change',setModeHint);
document.querySelectorAll('[data-question]').forEach(b=>b.addEventListener('click',()=>{$('question').value=b.dataset.question;$('question').focus()}));
$('file').addEventListener('change',async e=>{const file=e.target.files[0];if(!file)return;error('');if(file.size>2000000){error('文件超过 2 MB。');return;}const old=csvText;csvText=await file.text();try{await loadProfile();generation++;$('dataset-name').textContent=file.name;clearResult();}catch(err){csvText=old;error(err.message)}finally{e.target.value='';}});
$('reset').addEventListener('click',async()=>{const old=csvText;csvText=null;try{await loadProfile();generation++;$('dataset-name').textContent='orders.csv';clearResult();error('');}catch(e){csvText=old;error(e.message)}});
$('run').addEventListener('click',async()=>{
 if(busy)return;const q=$('question').value.trim();if(!q){error('请输入分析问题。');return;}const use_llm=$('mode').value==='llm';
 if(use_llm&&!modelReady){error('请先在服务器配置 LLM_API_KEY 和 LLM_MODEL，再重启服务。');return;}
 if(use_llm&&csvText&&!confirm('LLM 模式可能将字段信息、SQL 和查询结果发送到配置的模型服务。确认此数据可对外发送？'))return;
 busy=true;const rev=generation;error('');$('run').disabled=true;$('run').textContent='分析中…';
 try{const result=await api('/api/analyze',{csv_text:csvText,question:q,use_llm});if(rev===generation)renderResult(result)}catch(e){error(e.message)}finally{busy=false;$('run').disabled=false;$('run').textContent='开始分析 ↗'}
});
(async()=>{try{const health=await api('/api/health');modelReady=health.llm_configured;if(modelReady)$('mode').value='llm';$('status').textContent=modelReady?'LLM 引擎已配置 · v0.2':'本地分析引擎 · v0.2';setModeHint();await loadProfile()}catch(e){error(e.message)}})();
