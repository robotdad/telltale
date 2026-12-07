const test=require('node:test');
const assert=require('node:assert/strict');
const {highlightChunks,wordCount,evidenceHeadline,apiError,analysisScope}=require('../prose_detector/backend/web/app.js');

test('short-text scope is explicit and auth/busy errors are actionable',()=>{
  assert.match(analysisScope({status:'scored',scored_words:6,windows:[{kind:'whole_short'}]},200),/Exploratory short-text.*6 words/);
  assert.match(analysisScope({status:'unsupported_length',canonical_words:6,windows:[]},200),/Not scored/);
  assert.match(apiError(401),/Sign into.*access gateway/);
  assert.match(apiError(503),/busy/);
});

test('AI headline uses presence flag independently of highlight fraction and coverage category',()=>{
  const result={status:'scored',flagged:true,document_classification:{complete:true,ai_highlight_fraction:.112,label:'Mixed'}};
  assert.equal(evidenceHeadline(result).label,'AI detected');
  result.document_classification.ai_highlight_fraction=.01;result.document_classification.label='Human';
  assert.equal(evidenceHeadline(result).label,'AI detected');
  result.flagged=false;assert.equal(evidenceHeadline(result).label,'No AI detected');
  result.document_classification.complete=false;assert.equal(evidenceHeadline(result).label,'Incomplete analysis');
  result.status='unsupported_length';result.flagged=null;assert.equal(evidenceHeadline(result).label,'Not scored');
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
