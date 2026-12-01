import test from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {Engine} from '../worker/engine.js';
import {canonical,parseJSON,clone} from '../worker/codec.js';
export function memoryStorage(){
 const events=[],blobs=new Map();return {
  events, blobs,
  store:{async read(){return events.map(clone);},async append(expected,event){if(events.length!==expected.count||(events.at(-1)?.digest??'0'.repeat(64))!==expected.head)return false;events.push(clone(event));return true;}},
  artifacts:{async put(digest,bytes){if(blobs.has(digest)&&Buffer.compare(Buffer.from(blobs.get(digest)),Buffer.from(bytes)))throw Object.assign(new Error(),{code:'ARTIFACT_CORRUPT'});blobs.set(digest,bytes.slice());},async get(digest){if(!blobs.has(digest))throw Object.assign(new Error(),{code:'PATH_UNSAFE'});return blobs.get(digest);}}
 };
}
export const contract=()=>({project_id:'example',goal:'Deliver bounded work',original_request:'Make it correct',decision_owner:'owner',constraints:['No external actions'],tasks:[{id:'one',title:'First artifact',dependencies:[],acceptance:[{id:'text',kind:'file_contains',value:'hello'},{id:'review',kind:'manual_review',prompt:'Check details'}]},{id:'two',title:'Follow on',dependencies:['one'],acceptance:[{id:'json',kind:'json_equals',key:'ok',value:true}]}]});
const step=(action,args={},actor='owner',role='human',now=1000)=>({action,args,actor,role,now});
const claim=(actor='maker',task_id='one',now=1000)=>step('claim_task',{task_id,contract_revision:1,lease_seconds:300},actor,'worker',now);
const upload=(content='hello',revision=1)=>step('ingest_artifact',{task_id:'one',contract_revision:revision,filename:'output.txt',content},'maker','worker');
const checks=()=>step('run_checks',{task_id:'one',contract_revision:1,artifact_revision:1},'maker','worker');
const review=(actor='reviewer')=>step('submit_review',{task_id:'one',contract_revision:1,artifact_revision:1,check_id:'review',outcome:'pass',detail:'Synthetic review'},actor,'reviewer');
const decide=(outcome='accepted')=>step('decide',{task_id:'one',contract_revision:1,artifact_revision:1,outcome,reason:'Owner inspected bytes'});
async function actual(steps){const io=memoryStorage(),out=[];for(const op of steps){const e=new Engine({...io,actor:op.actor,role:op.role,clock:()=>op.now});try{out.push({ok:op.action==='snapshot'?await e.snapshot():op.action==='read'?await e.artifactView(op.args):await e.execute(op.action,op.args)});}catch(e){if(!e.code)throw e;out.push({error:e.code,message:e.message.slice(e.code.length+2)});}}return parseJSON(canonical(out));}
function oracle(steps){const r=spawnSync('python3',['tests/oracle.py'],{input:canonical({mode:'steps',steps}),encoding:'utf8'});assert.equal(r.status,0,r.stderr);return parseJSON(r.stdout);}
const scenarios={
 'complete owner/worker/reviewer workflow':[step('create_contract',contract()),claim(),upload(),checks(),review(),decide(),step('read',{task_id:'one',contract_revision:1,artifact_revision:1}),claim('next','two')],
 'role, claim and self-review failures':[step('create_contract',contract()),claim(),claim('other'),upload(),checks(),review('maker'),step('decide',decide().args,'maker','worker'),decide(),step('snapshot')],
 'leases expire and refresh':[step('create_contract',contract()),claim(),claim('other','one',1299),claim('other','one',1300),upload(),step('snapshot',{},'viewer','viewer',1601)],
 'revisions invalidate artifact and evidence':[step('create_contract',contract()),claim(),upload(),checks(),review(),decide(),step('revise_contract',{contract:contract(),expected_revision:1,reason:'Clarify contract'}),checks(),upload(),step('snapshot')],
 'replacement artifacts cannot inherit evidence':[step('create_contract',contract()),claim(),upload(),checks(),review(),decide(),upload('hello revised'),decide(),step('read',{task_id:'one',contract_revision:1,artifact_revision:1})],
 'request decisions has no approval power':[step('create_contract',contract()),step('request_decision',{task_id:'one',question:'Which output?'},'maker','worker'),claim('maker','two')],
 'refusals carry the same recovery text':[step('create_contract',contract()),step('create_contract',contract()),claim('maker','two'),claim('maker','missing'),upload(),checks(),claim(),claim('other'),step('ingest_artifact',upload().args,'other','worker'),upload(),step('run_checks',{task_id:'one',contract_revision:1,artifact_revision:2},'maker','worker'),step('read',{task_id:'one',contract_revision:1,artifact_revision:3}),step('claim_task',{task_id:'one',contract_revision:4,lease_seconds:300},'maker','worker'),step('read',{task_id:'one',contract_revision:4,artifact_revision:1}),step('revise_contract',{contract:contract(),expected_revision:3,reason:'Late'}),step('revise_contract',{contract:contract(),expected_revision:1,reason:'Clarify contract'}),step('run_checks',{task_id:'one',contract_revision:2,artifact_revision:1},'maker','worker'),step('read',{task_id:'one',contract_revision:2,artifact_revision:1})],
 'a dependency decided again blocks checks on the dependent artifact':[step('create_contract',contract()),claim(),upload(),checks(),review(),decide(),claim('maker','two'),step('ingest_artifact',{task_id:'two',contract_revision:1,filename:'two.json',content:'{"ok":true}'},'maker','worker'),decide('rejected'),step('run_checks',{task_id:'two',contract_revision:1,artifact_revision:1},'maker','worker'),step('snapshot')],
};
for(const [name,steps] of Object.entries(scenarios))test('Python parity: '+name,async()=>assert.deepEqual(await actual(steps),oracle(steps)));
test('validation failures match canonical engine',async()=>{
 const mutations=[c=>c.tasks[0].dependencies.push('missing'),c=>c.tasks[0].dependencies.push('two'),c=>c.decision_owner='imposter',c=>c.extra='no',c=>c.tasks[0].acceptance[0].kind='shell',c=>c.tasks[0].acceptance[0].value='',c=>c.demo=1,c=>c.tasks[0].id='bad/id',c=>c.tasks[0].acceptance.push(c.tasks[0].acceptance[0])];
 for(const mutate of mutations){const c=contract();mutate(c);const steps=[step('create_contract',c)];assert.deepEqual(await actual(steps),oracle(steps));}
});
test('competing claims append only one winner; ledger replay detects corruption',async()=>{
 const io=memoryStorage();const owner=new Engine({...io,actor:'owner',role:'human',clock:()=>1000});await owner.execute('create_contract',contract());
 const results=await Promise.allSettled(['a','b','c','d'].map(actor=>new Engine({...io,actor,role:'worker',clock:()=>1000}).execute('claim_task',claim().args)));
 assert.equal(results.filter(r=>r.status==='fulfilled').length,1);assert.ok(results.filter(r=>r.status==='rejected').every(r=>r.reason.code==='LEASE_CONFLICT'));assert.equal(io.events.length,2);
 io.events[0].payload=io.events[0].payload.replace('Deliver bounded','Tampered bounded');await assert.rejects(()=>owner.snapshot(),e=>e.code==='LEDGER_CORRUPT');
});
test('immutable artifact corruption is stale and blocks checks',async()=>{
 const io=memoryStorage();let engine;for(const op of scenarios['complete owner/worker/reviewer workflow'].slice(0,3)){engine=new Engine({...io,actor:op.actor,role:op.role,clock:()=>1000});await engine.execute(op.action,op.args);}
 const s=await engine.snapshot();io.blobs.set(s.tasks[0].artifact.sha256,new TextEncoder().encode('changed'));
 assert.equal((await engine.snapshot()).tasks[0].status,'stale');await assert.rejects(()=>engine.execute('run_checks',checks().args),e=>e.code==='ARTIFACT_CHANGED');
});

test('artifact JSON parsing and text bytes preserve Python semantics',async()=>{
 const cases=[['hello\ufeff','hello'],['\ufeffhello','\ufeff'],['😀','\ud83d']];
 for(const [content,needle] of cases){const c=contract();c.tasks[0].acceptance=[{id:'text',kind:'file_contains',value:needle}];const steps=[step('create_contract',c),claim(),upload(content),checks(),step('read',{task_id:'one',contract_revision:1,artifact_revision:1})];assert.deepEqual(await actual(steps),oracle(steps));}
 for(const content of ['{"ok":false,"ok":true}','{"ok":true,"unused":'+ '['.repeat(65)+'0'+']'.repeat(65)+'}','{"ok":true,"unused":NaN}','{"ok":true,"unused":1e999}','\ufeff{"ok":true}']){const c=contract();c.tasks[0].acceptance=[{id:'json',kind:'json_equals',key:'ok',value:true}];const steps=[step('create_contract',c),claim(),upload(content),checks()];assert.deepEqual(await actual(steps),oracle(steps));}
});

test('a top-level JSON float is never mistaken for an object with a value field',async()=>{const c=contract();c.tasks[0].acceptance=[{id:'json',kind:'json_equals',key:'value',value:1}];const steps=[step('create_contract',c),claim(),upload('1.0'),checks()];assert.deepEqual(await actual(steps),oracle(steps));});

test('artifact review context matches Python and keeps current evidence distinct from a prior decision',async()=>{
 const steps=[...scenarios['complete owner/worker/reviewer workflow'].slice(0,6),checks(),step('read',{task_id:'one',contract_revision:1,artifact_revision:1,include_review_context:true})];
 const observed=await actual(steps),expected=oracle(steps);assert.deepEqual(observed,expected);
 const view=observed.at(-1).ok,context=view.review_context;
 assert.equal(view.status,'checks_passed');assert.equal(canonical(context.acceptance),canonical(contract().tasks[0].acceptance));assert.equal(canonical(context.dependencies),'{}');
 assert.deepEqual(Object.keys(context.evidence).sort(),['review','text']);assert.equal(context.evidence.text.id,'e7-text');assert.equal(context.evidence.review.id,'e5');
 assert.equal(context.decision.id,'e6');assert.equal(context.decision.outcome,'accepted');assert.ok(context.decision.evidence_ids.includes('e4-text'));assert.ok(!context.decision.evidence_ids.includes('e7-text'));
});

test('artifact review context is opt-in, boolean, and preserves currentness refusals',async()=>{
 const setup=scenarios['complete owner/worker/reviewer workflow'].slice(0,6),plain=await actual([...setup,step('read',{task_id:'one',contract_revision:1,artifact_revision:1})]),disabled=await actual([...setup,step('read',{task_id:'one',contract_revision:1,artifact_revision:1,include_review_context:false})]);
 assert.deepEqual(plain,disabled);assert.equal(Object.hasOwn(plain.at(-1).ok,'review_context'),false);
 for(const value of [null,0,1,'true',[],{}]){const result=await actual([...setup,step('read',{task_id:'one',contract_revision:1,artifact_revision:1,include_review_context:value})]);assert.equal(result.at(-1).error,'BAD_INPUT');}
 const stale=await actual([...setup,step('read',{task_id:'one',contract_revision:2,artifact_revision:1,include_review_context:true})]);assert.equal(stale.at(-1).error,'STALE_CONTRACT');
});

test('an owner review basis rejects evidence refreshed after inspection and accepts a fresh basis',async()=>{
 const io=memoryStorage();for(const op of scenarios['complete owner/worker/reviewer workflow'].slice(0,5))await new Engine({...io,actor:op.actor,role:op.role,clock:()=>op.now}).execute(op.action,op.args);
 const owner=new Engine({...io,actor:'owner',role:'human',clock:()=>1000}),maker=new Engine({...io,actor:'maker',role:'worker',clock:()=>1000});
 const inspected=await owner.artifactView({task_id:'one',contract_revision:1,artifact_revision:1,include_review_context:true});
 await maker.execute('run_checks',checks().args);
 const args={...decide().args,expected_review_basis:inspected.review_context.review_basis};
 await assert.rejects(()=>owner.execute('decide',args),error=>error.code==='STALE_REVIEW');
 const unchanged=await owner.snapshot();assert.equal(unchanged.tasks[0].decisions.length,0);assert.equal(unchanged.tasks[0].status,'checks_passed');
 const fresh=await owner.artifactView({task_id:'one',contract_revision:1,artifact_revision:1,include_review_context:true});
 const accepted=await owner.execute('decide',{...args,expected_review_basis:fresh.review_context.review_basis});assert.equal(accepted.tasks[0].status,'accepted');
});

test('an accepted form tolerates identical reconfirmation but changed decisions require a fresh basis',async()=>{
 const io=memoryStorage();for(const op of scenarios['complete owner/worker/reviewer workflow']){if(op.action==='read'||op.action==='claim_task'&&op.args.task_id==='two')continue;await new Engine({...io,actor:op.actor,role:op.role,clock:()=>op.now}).execute(op.action,op.args);}
 const owner=new Engine({...io,actor:'owner',role:'human',clock:()=>1000}),base=decide().args;
 const acceptedForm=await owner.artifactView({task_id:'one',contract_revision:1,artifact_revision:1,include_review_context:true}),basis=acceptedForm.review_context.review_basis;
 const identical={...base,expected_review_basis:basis};await owner.execute('decide',identical);await owner.execute('decide',identical);assert.equal((await owner.snapshot()).tasks[0].decisions.length,3);
 const changed={...identical,reason:'A materially different owner rationale'};await owner.execute('decide',changed);await assert.rejects(()=>owner.execute('decide',identical),error=>error.code==='STALE_REVIEW');
 const afterChanged=await owner.artifactView({task_id:'one',contract_revision:1,artifact_revision:1,include_review_context:true}),changedBasis=afterChanged.review_context.review_basis;
 await owner.execute('decide',{...base,outcome:'rejected',reason:'Owner found a blocking issue',expected_review_basis:changedBasis});
 await assert.rejects(()=>owner.execute('decide',{...base,expected_review_basis:changedBasis}),error=>error.code==='STALE_REVIEW');
 const afterReject=await owner.artifactView({task_id:'one',contract_revision:1,artifact_revision:1,include_review_context:true});await owner.execute('decide',{...base,expected_review_basis:afterReject.review_context.review_basis});
 await assert.rejects(()=>owner.execute('decide',{...base,expected_review_basis:changedBasis}),error=>error.code==='STALE_REVIEW');
});

test('reviewed content distinguishes histories with matching event numbers in both engines',async()=>{
 async function reviewBasis({reason='Internal proof',detail='Inspected both columns',request='Prepare a reading-room copy',
                             filename='proof.csv',title='Export CSV',outcome='accepted'}={}){
  const agreement=contract(),registration=upload(),assertion=review(),decision=decide(outcome);
  agreement.original_request=request;
  agreement.tasks[0].title=title;
  registration.args.filename=filename;
  assertion.args.detail=detail;
  decision.args.reason=reason;
  const steps=[step('create_contract',agreement),claim(),registration,checks(),assertion,decision,
   step('read',{task_id:'one',contract_revision:1,artifact_revision:1,include_review_context:true})];
  const result=await actual(steps),context=result.at(-1).ok.review_context;
  assert.deepEqual(result.at(-1),oracle(steps).at(-1));
  assert.equal(context.decision.id,'e6');
  assert.equal(context.evidence.review.id,'e5');
  return context.review_basis;
 }
 const baseline=await reviewBasis();
 assert.equal(await reviewBasis(),baseline);
 for(const variation of [{reason:'Only the internal proof was accepted'},{detail:'Inspected the header only'},
                         {request:'Prepare an archive copy'},{filename:'archive.txt'},
                         {title:'Prepare the archive'},{outcome:'rejected'}]){
  assert.notEqual(await reviewBasis(variation),baseline,JSON.stringify(variation));
 }
});

test('fractional lease clocks expire at the exact boundary after canonical replay',async()=>{
 const args={task_id:'one',contract_revision:1,lease_seconds:60};
 const steps=[step('create_contract',contract(),'owner','human',1000.5),
  step('claim_task',args,'maker','worker',1000.5),
  step('snapshot',{},'reader','viewer',1060.49),
  step('claim_task',args,'other','worker',1060.49),
  step('claim_task',args,'other','worker',1060.5),
  step('snapshot',{},'reader','viewer',1120.5)];
 assert.deepEqual(await actual(steps),oracle(steps));
});
test('check-kind validation rejects non-string JSON values with canonical BAD_INPUT errors',async()=>{
 for(const kind of [[],['file_contains'],['sha256'],{}, {toString:null},null,0,true]){
  const c=contract();c.tasks[0].acceptance[0].kind=kind;const steps=[step('create_contract',c)];
  assert.deepEqual(await actual(steps),oracle(steps),'kind='+JSON.stringify(kind));
 }
});

const childUpload=()=>step('ingest_artifact',{task_id:'two',contract_revision:1,filename:'child.json',content:'{"ok":true}'},'next','worker');
const childChecks=artifact_revision=>step('run_checks',{task_id:'two',contract_revision:1,artifact_revision},'next','worker');
const childDecision=artifact_revision=>step('decide',{task_id:'two',contract_revision:1,artifact_revision,outcome:'accepted',reason:'Exact downstream revision inspected'});
const workflowScenarios={
 'identical dependency reacceptance preserves downstream acceptance':[
  ...scenarios['complete owner/worker/reviewer workflow'],childUpload(),childChecks(1),childDecision(1),decide(),step('snapshot')
 ],
 'rejecting and reaccepting a dependency requires downstream resubmission':[
  ...scenarios['complete owner/worker/reviewer workflow'],childUpload(),childChecks(1),childDecision(1),decide('rejected'),step('snapshot'),decide(),childChecks(1),childUpload(),childChecks(2),childDecision(2),step('snapshot')
 ],
 'rerunning checks invalidates the exact earlier acceptance and dependent work':[
  ...scenarios['complete owner/worker/reviewer workflow'],childUpload(),childChecks(1),childDecision(1),checks(),step('snapshot'),decide(),step('snapshot')
 ],
 'latest uncertain reviewer assertion supersedes an earlier passing review':[
  ...scenarios['complete owner/worker/reviewer workflow'],step('submit_review',{...review().args,outcome:'uncertain',detail:'A later review needs owner clarification'},'reviewer','reviewer'),decide(),step('snapshot'),review(),decide()
 ],
 'same-content upload replacement still requires fresh revision-bound evidence':[
  ...scenarios['complete owner/worker/reviewer workflow'].slice(0,6),upload(),decide(),step('read',{task_id:'one',contract_revision:1,artifact_revision:2}),step('run_checks',{...checks().args,artifact_revision:2},'maker','worker'),step('submit_review',{...review().args,artifact_revision:2},'reviewer','reviewer'),step('decide',{...decide().args,artifact_revision:2})
 ],
};
for(const [name,steps] of Object.entries(workflowScenarios))test('Python workflow parity: '+name,async()=>assert.deepEqual(await actual(steps),oracle(steps)));

test('UTF-8 upload limits use received bytes at the exact multibyte boundary',async()=>{
 for(const count of [32768,32769]){const c=contract();c.tasks[0].acceptance=[{id:'text',kind:'file_contains',value:'😀'}];const steps=[step('create_contract',c),claim(),upload('😀'.repeat(count)),checks(),step('snapshot')];assert.deepEqual(await actual(steps),oracle(steps));}
});

test('removing and later restoring a task does not revive its old acceptance',async()=>{
 const c=contract(),reduced={...c,tasks:[{...c.tasks[1],dependencies:[]}]};
 const steps=[...scenarios['complete owner/worker/reviewer workflow'].slice(0,6),step('revise_contract',{contract:reduced,expected_revision:1,reason:'Remove first task'}),step('revise_contract',{contract:c,expected_revision:2,reason:'Restore task as new work'}),step('snapshot')];assert.deepEqual(await actual(steps),oracle(steps));
});
test('complete contract replacement resets an omitted demo flag to the canonical default',async()=>{
 const synthetic={...contract(),demo:true};const steps=[step('create_contract',synthetic),step('revise_contract',{contract:contract(),expected_revision:1,reason:'Replace complete synthetic scope'}),step('snapshot')];
 assert.deepEqual(await actual(steps),oracle(steps));
});

test('upload preconditions preserve original text and reject a superseded write',async()=>{
 const io=memoryStorage();
 const owner=new Engine({...io,actor:'owner',role:'human',clock:()=>1000});
 const maker=new Engine({...io,actor:'maker',role:'worker',clock:()=>1000});
 await owner.execute('create_contract',contract());
 await maker.execute('claim_task',claim().args);
 const bytes='hello output\r\n';
 const {createHash}=await import('node:crypto');
 const hash=createHash('sha256').update(bytes).digest('hex');
 const request={...upload(bytes).args,expected_sha256:hash,expected_artifact_revision:0};
 await assert.rejects(maker.execute('ingest_artifact',{...request,content:bytes.trimEnd()}),{code:'REVIEWED_BYTES_CHANGED'});
 assert.equal(io.blobs.size,0);
 const saved=await maker.execute('ingest_artifact',request);
 await assert.rejects(maker.execute('ingest_artifact',request),{code:'STALE_REGISTRATION'});
 assert.equal((await maker.snapshot()).ledger_head,saved.ledger_head);
 assert.equal(io.blobs.size,1);
});
