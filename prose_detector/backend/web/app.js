/* No external services or automatic browser storage. Source stays in memory. */
'use strict';

function wordCount(text) { return (text.match(/\S+/gu) || []).length; }

function apiError(status,body={}) {
  if (status===401 || status===403) return 'Access was denied. Sign into the site’s access gateway, then reload this app. No new analysis was returned.';
  if (status===503) return 'The detector is busy with another analysis. Wait for it to finish, then try again. No new analysis was returned.';
  return body.message || body.error || `Request failed (${status}). No new analysis was returned.`;
}

function analysisScope(result,nominal) {
  if (result.status!=='scored') return `Not scored · ${result.canonical_words} words · ${nominal}-word window selected`;
  if (result.windows.some(w=>w.kind==='whole_short')) return `Exploratory short-text analysis · ${result.scored_words} words · below the nominal ${nominal}-word window`;
  return `${nominal}-word windows · ${result.windows.length} windows · ${result.scored_words} words scored`;
}

function evidenceHeadline(result) {
  if (result.status !== 'scored' || result.flagged == null) return {label:'Not scored',detail:'There is not enough supported text for a detector judgement.',kind:'unscored'};
  if (result.flagged) return {label:'AI detected',detail:'AI evidence crossed the detector cutoff. The highlights below show where; their coverage is not the probability that this text is AI.',kind:'ai'};
  if (!result.document_classification?.complete) return {label:'Incomplete analysis',detail:'The detector did not cover the entire text. No whole-document judgement is available.',kind:'unscored'};
  return {label:'No AI detected',detail:'No AI evidence crossed the detector cutoff. This does not establish human authorship.',kind:'no-ai'};
}

function highlightChunks(text, highlights) {
  let unicodeOffsets;
  const toUTF16 = value => {
    if (!unicodeOffsets) {
      unicodeOffsets = [0];
      for (const c of text) unicodeOffsets.push(unicodeOffsets.at(-1) + c.length);
    }
    return unicodeOffsets[value];
  };
  const ranges = highlights.map(h => ({
    start: h.start_utf16 ?? toUTF16(h.start), end: h.end_utf16 ?? toUTF16(h.end), score: h.score
  })).sort((a,b) => a.start-b.start);
  const chunks = []; let cursor = 0;
  for (const range of ranges) {
    if (!Number.isInteger(range.start) || !Number.isInteger(range.end) || range.start < cursor || range.end <= range.start || range.end > text.length) throw new Error('Invalid highlight coordinates in detector response.');
    if (range.start > cursor) chunks.push({text:text.slice(cursor,range.start),highlighted:false});
    chunks.push({text:text.slice(range.start,range.end),highlighted:true,score:range.score});
    cursor=range.end;
  }
  if (cursor<text.length) chunks.push({text:text.slice(cursor),highlighted:false});
  return chunks;
}

if (typeof module !== 'undefined') module.exports={wordCount,highlightChunks,evidenceHeadline,apiError,analysisScope};

if (typeof document !== 'undefined') {
  const $ = id => document.getElementById(id);
  const state = {models:[],result:null,text:'',busy:false};
  const percent = value => value == null ? '—' : `${(100*value).toFixed(1)}%`;
  const node = (tag, text, className) => {
    const el=document.createElement(tag); if (text !== undefined) el.textContent=text;
    if (className) el.className=className; return el;
  };
  function message(text) { $('message').textContent=text; }
  function updateCount() {
    $('word-count').textContent=`${wordCount($('source').value).toLocaleString()} words`;
    $('analyze').disabled=state.busy || !state.models.length || !wordCount($('source').value);
  }
  function invalidateResults(reason) {
    state.result=null;state.text='';$('active-result').replaceChildren();$('result-tabs').replaceChildren();$('results').hidden=true;$('empty').hidden=false;$('download').disabled=true;
    if (reason) message(reason);
  }
  function lockInputs(locked) {
    document.querySelectorAll('.input-panel input,.input-panel select,.input-panel textarea,#clear').forEach(el=>{el.disabled=locked;});
  }
  function comparisons() {
    const selected=new Set([...document.querySelectorAll('#model-options input:checked')].map(el=>el.value));
    $('model-options').replaceChildren();
    for (const model of state.models.filter(m=>m.id !== $('model').value)) {
      const label=node('label'), input=node('input');input.type='checkbox';input.value=model.id;input.checked=selected.has(model.id);
      label.append(input,node('span',model.id));$('model-options').append(label);
    }
    const model=state.models.find(m=>m.id === $('model').value);
    $('cutoff').placeholder=`Saved cutoff: ${model?.cutoff ?? 0.5}`;
    $('cutoff').value='';
  }
  function renderResult(key) {
    const result=state.result.results[key], container=$('active-result');container.replaceChildren();
    for (const tab of $('result-tabs').children) { const active=tab.dataset.key===key;tab.setAttribute('aria-selected',String(active));tab.tabIndex=active?0:-1; }
    container.setAttribute('role','tabpanel');container.setAttribute('aria-labelledby',`tab-${key}`);
    const body=node('div',undefined,'result-content');
    body.append(node('p',key,'model-id'));
    const headline=evidenceHeadline(result),judgement=node('div',undefined,`judgement judgement-${headline.kind}`);
    judgement.append(node('p','DETECTOR JUDGEMENT','judgement-label'),node('h3',headline.label),node('p',headline.detail,'judgement-detail'));
    body.append(judgement);
    const summary=result.document_classification, stats=node('div',undefined,'stats');
    const stat=(value,label)=>{ const el=node('div',undefined,'stat');el.append(node('strong',value),node('span',label));stats.append(el); };
    stat(percent(summary.ai_highlight_fraction),'characters highlighted');
    stat(percent(summary.analyzed_character_fraction),'analyzed coverage');
    stat(String(result.highlights.length),'highlighted passages');body.append(stats);
    let note;
    if (result.status !== 'scored') note='This text is too short for the selected window. Use a longer passage, or explicitly enable exploratory short-text analysis.';
    else if (!summary.complete) note='Analysis is incomplete. Unscored text is not evidence of human authorship.';
    else if (result.flagged) note='Evidence crossed the cutoff. Highlights show where the model picked up a signal; they do not establish authorship.';
    else note='No evidence crossed the cutoff. This does not establish human authorship.';
    body.append(node('p',note,'result-note'));
    if (summary.label) {
      const label=node('p',undefined,'result-note');label.append(node('span',`Coverage category · ${summary.label}`,'label-tag'),document.createTextNode('Separate from the detection judgement. Unhighlighted text is not established human.'));body.append(label);
    }
    const legend=node('p',undefined,'result-note');legend.append(node('span','', 'swatch'),document.createTextNode(` Evidence ≥ ${result.threshold} · ${analysisScope(result,state.result.window_words)}`));body.append(legend);
    const reading=node('div',undefined,'reading');reading.setAttribute('aria-label','Submitted text with detector evidence highlighted');
    for (const chunk of highlightChunks(state.text,result.highlights)) {
      if (chunk.highlighted) { const mark=node('mark',chunk.text);mark.tabIndex=0;mark.title=`Uncalibrated evidence: ${chunk.score}`;reading.append(mark); }
      else reading.append(document.createTextNode(chunk.text));
    }
    body.append(reading);container.append(body);
  }
  function renderResults() {
    $('empty').hidden=true;$('results').hidden=false;$('result-tabs').replaceChildren();
    const keys=Object.keys(state.result.results);
    keys.forEach((key,index)=>{
      const tab=node('button',key);tab.type='button';tab.dataset.key=key;tab.id=`tab-${key}`;tab.setAttribute('role','tab');tab.setAttribute('aria-controls','active-result');tab.addEventListener('click',()=>renderResult(key));
      tab.addEventListener('keydown',event=>{ if (['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) {event.preventDefault();const next=event.key==='Home'?0:event.key==='End'?keys.length-1:(index+(event.key==='ArrowRight'?1:-1)+keys.length)%keys.length;renderResult(keys[next]);$('result-tabs').children[next].focus();} });
      $('result-tabs').append(tab);
    });
    if (keys.length) renderResult(keys[0]);
    $('download').disabled=false;
  }
  async function loadFile(file) {
    if (!file || state.busy) return;
    if (!/\.(txt|md)$/i.test(file.name)) {message('Choose a UTF-8 .txt or .md file.');return;}
    if (file.size>8*1024*1024) {message('This file is too large. Use a text file up to 8 MB and two million characters.');return;}
    try {
      const text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
      if (text.length>2000000) throw new Error('Use a document of at most two million characters.');
      $('source').value=text;invalidateResults();message(`Opened ${file.name}. It has not been submitted.`);updateCount();
    } catch(error) {message(`Could not open file: ${error.message}`);}
    $('file').value='';
  }
  $('source').addEventListener('input',()=>{if(state.result) invalidateResults('Text changed. Analyze again for a judgement on this revision.');updateCount();});
  $('model').addEventListener('change',comparisons);
  $('labels').addEventListener('change',()=>{$('label-settings').hidden=!$('labels').checked;});
  $('file').addEventListener('change',event=>loadFile(event.target.files[0]));
  for (const event of ['input','change']) document.querySelector('.controls').addEventListener(event,()=>{if(state.result) invalidateResults('Analysis settings changed. Analyze again to apply them.');});
  const zone=$('drop-zone');
  for (const type of ['dragenter','dragover']) zone.addEventListener(type,event=>{event.preventDefault();zone.classList.add('drag');});
  for (const type of ['dragleave','drop']) zone.addEventListener(type,event=>{event.preventDefault();zone.classList.remove('drag');});
  zone.addEventListener('drop',event=>loadFile(event.dataTransfer.files[0]));
  $('clear').addEventListener('click',()=>{
    if (state.busy) return;
    $('source').value='';state.text='';state.result=null;$('active-result').replaceChildren();$('result-tabs').replaceChildren();$('results').hidden=true;$('empty').hidden=false;$('download').disabled=true;message('');updateCount();$('source').focus();
  });
  $('analyze').addEventListener('click',async()=>{
    if (state.busy) return;
    const text=$('source').value, model=$('model').value;
    const request={text,model_ids:[model,...[...document.querySelectorAll('#model-options input:checked')].map(el=>el.value)],policy:{mode:'independent'},window_words:Number($('window').value),form:$('form').value,short_text_policy:$('short').checked?'whole':'unsupported'};
    const cutoff=$('cutoff').value.trim();
    if (cutoff) {const value=Number(cutoff);if (!Number.isFinite(value)||value<0||value>1) {message('Evidence cutoff must be a number between zero and one.');return;}request.evidence_cutoffs={[model]:value};}
    if ($('labels').checked) {
      const ai=Number($('ai-fraction').value),human=Number($('human-fraction').value);
      if (!$('ai-fraction').value||!$('human-fraction').value||![ai,human].every(v=>Number.isFinite(v)&&v>=0&&v<=100)||ai+human<=100) {message('Document thresholds must be 0–100%, with their sum above 100% so the label regions do not overlap.');return;}
      request.document_policy={ai_minimum_fraction:ai/100,human_minimum_unhighlighted_fraction:human/100};
    }
    invalidateResults();state.busy=true;lockInputs(true);updateCount();$('analyze').textContent='Analyzing…';message('Analyzing your text. Selected models run one at a time; larger models and longer documents can take a few minutes.');
    try {
      const response=await fetch('v1/analyze',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(request)});
      let result;try {result=await response.json();} catch (_) {throw new Error(response.ok?'The detector returned an unreadable response.':apiError(response.status));}
      if (!response.ok) throw new Error(apiError(response.status,result));
      state.text=text;state.result=result;renderResults();message(`Analysis complete · ${result.elapsed_seconds.toFixed(1)} seconds. Downloading an analysis includes your submitted text.`);
    } catch(error) {message(`Analysis failed: ${error.message}. No result has been assumed. You can try again.`);}
    finally {state.busy=false;lockInputs(false);$('analyze').replaceChildren(document.createTextNode('Analyze text '),node('span','↗'));updateCount();}
  });
  $('download').addEventListener('click',()=>{
    if (!state.result) return;
    const blob=new Blob([JSON.stringify({format:'prose-analysis-v1',application:'Telltale',exported_at:new Date().toISOString(),text:state.text,analysis:state.result},null,2)],{type:'application/json'});
    const url=URL.createObjectURL(blob), link=node('a');link.href=url;link.download=`telltale-analysis-${new Date().toISOString().replace(/[:.]/g,'-')}.json`;link.hidden=true;document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),10000);
  });
  (async()=>{
    try {
      const response=await fetch('v1/models',{cache:'no-store'});if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const payload=await response.json();state.models=payload.models;
      if (!Array.isArray(state.models)||!state.models.length) throw new Error('No checkpoints configured');
      $('model').replaceChildren(...state.models.map(model=>{const option=node('option',model.id);option.value=model.id;return option;}));
      const c=state.models.find(m=>m.id==='encoder-ettin-mixed-v3-c-epoch-1');if(c) $('model').value=c.id;
      $('model').disabled=false;comparisons();updateCount();$('connection').textContent=`Connected · ${state.models.length} checkpoints`;
    } catch(error) {$('connection').textContent='Detector unavailable';message(`Could not load checkpoints: ${error.message}. Check the detector service connection.`);}
  })();
}
