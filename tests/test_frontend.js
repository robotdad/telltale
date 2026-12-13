const test=require('node:test');
const assert=require('node:assert/strict');
const {initialModel,modelName,highlightChunks,wordCount,evidenceHeadline,coveragePercent,apiError,analysisScope}=require('../prose_detector/backend/web/app.js');

test('short-text scope is explicit and auth/busy errors are actionable',()=>{
  assert.match(analysisScope({status:'scored',scored_words:6,windows:[{kind:'whole_short'}]},200),/Exploratory short-text.*6 words/);
  assert.match(analysisScope({status:'unsupported_length',canonical_words:6,windows:[]},200),/Not scored/);
  assert.match(apiError(401),/Sign into.*access gateway/);
  assert.match(apiError(503),/busy/);
});

test('document summary uses coverage without changing the raw flag',()=>{
  const result={status:'scored',flagged:true,document_classification:{complete:true,ai_highlight_fraction:5/2017,highlighted_characters:5,analyzed_characters:2017}};
  assert.equal(evidenceHeadline(result).label,'Low AI-like evidence');
  assert.match(evidenceHeadline(result).detail,/0.25% of analyzed text marked/);
  assert.equal(result.flagged,true);
  const d=result.document_classification;
  for (const [marked,label] of [[0,'No'],[10,'Low'],[11,'Some'],[79,'Some'],[80,'Widespread'],[100,'Widespread']]) {
    d.highlighted_characters=marked;d.analyzed_characters=100;d.ai_highlight_fraction=marked/100;
    assert.ok(evidenceHeadline(result).label.startsWith(label));
  }
  d.policy={ai_minimum_fraction:.95,human_minimum_unhighlighted_fraction:.98};
  d.highlighted_characters=90;d.ai_highlight_fraction=.9;
  assert.equal(evidenceHeadline(result).kind,'some');
  d.complete=false;assert.equal(evidenceHeadline(result).label,'Incomplete analysis');
  result.status='unsupported_length';result.flagged=null;assert.equal(evidenceHeadline(result).label,'Not scored');
  assert.equal(coveragePercent(.000001),'<0.01%');
});

test('original text survives Unicode highlights, including browser UTF-16 offsets',()=>{
  const text='😀 alpha e\u0301 <script> & omega';
  const chunks=highlightChunks(text,[{start:2,end:7,start_utf16:3,end_utf16:8,score:.9}]);
  assert.equal(chunks.map(c=>c.text).join(''),text);
  assert.equal(chunks.find(c=>c.highlighted).text,'alpha');
  assert.equal(highlightChunks('😀 alpha',[{start:2,end:7,score:.9}])[1].text,'alpha');
});
test('invalid or overlapping offsets fail instead of shifting highlights',()=>{
  for (const ranges of [[{start_utf16:0,end_utf16:99}],[{start_utf16:2,end_utf16:3},{start_utf16:1,end_utf16:3}]]) assert.throws(()=>highlightChunks('abc',ranges));
});
test('empty and untouched text has no invented highlights',()=>{
  assert.deepEqual(highlightChunks('',[]),[]);
  assert.deepEqual(highlightChunks('<img src=x>',[]),[{text:'<img src=x>',highlighted:false}]);
  assert.equal(wordCount(' \n alpha\t beta 😀 '),3);
});

test('startup honors configured default rather than historical checkpoint ID',()=>{
  const models=[{id:'encoder-ettin-mixed-v3-c-epoch-1',display_name:'Telltale v1.0'}, {id:'expanded',display_name:'Telltale v1.1',default:true}];
  assert.equal(initialModel(models),'expanded');
  assert.equal(modelName(models[1]),'Telltale v1.1');
  assert.equal(initialModel(models.slice(0,1)),models[0].id);
});
