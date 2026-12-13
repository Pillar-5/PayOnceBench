import fs from 'node:fs';import path from 'node:path';import assert from 'node:assert/strict';import {fork,spawn} from 'node:child_process';import {once} from 'node:events';import {createInterface} from 'node:readline';import {randomUUID} from 'node:crypto';import {sha} from './common.mjs';
const original=path.resolve('../data/recovery'),dir=path.resolve('runs/component-'+new Date().toISOString().replaceAll(/[:.]/g,'-'));fs.mkdirSync(dir,{recursive:true});
const python=process.env.STUDY_PYTHON||'python';
const observer=spawn(python,['scripts/witness.py','--root',dir],{stdio:['ignore','pipe','pipe']});const lines=createInterface({input:observer.stdout});observer.stderr.pipe(process.stderr);const [line]=await once(lines,'line'),ready=JSON.parse(line);const witnessUrl='http://127.0.0.1:'+ready.port;
async function call(endpoint,data){const r=await fetch(witnessUrl+endpoint,{method:'POST',headers:{authorization:'Bearer '+ready.token,'content-type':'application/json'},body:JSON.stringify(data)});assert(r.ok);return r.json();}
const results=[];const phases=['normal','completed','result_stage','journal'];
try{for(let block=0;block<5;block++){
 const {height}=JSON.parse(fs.readFileSync(original+'/main-block-'+block+'.json'));const source=fs.readFileSync(original+'/independent-source/block-'+height+'.json');
 for(const configuration of ['B0','B1','B2','B3'])for(const phase of phases)for(let repetition=0;repetition<2;repetition++){
  const id=randomUUID(),trialDir=dir+'/'+id;fs.mkdirSync(trialDir+'/public-source',{recursive:true});fs.copyFileSync(original+'/public-source/block-'+height+'.json',trialDir+'/public-source/block-'+height+'.json');fs.writeFileSync(trialDir+'/independent.json',source);
  const c={id,dir:trialDir,database:trialDir+'/intents.sqlite',configuration,height,assetId:null,priceWei:null,witnessUrl,witnessToken:ready.token};let finalResult;const attempts=[];
  for(let attempt=0;attempt<(phase==='normal'?1:2);attempt++){
   const child=fork('src/measurement-worker.mjs',[],{stdio:['ignore','ignore','pipe','ipc']});const errors=[];child.stderr.on('data',b=>errors.push(b.toString()));await once(child,'message');
   await call('/register',{id,pid:child.pid,source:trialDir+'/independent.json',database:c.database,journal:trialDir+'/service.jsonl',killPhase:phase});
   const completed=new Promise(resolve=>{child.on('message',m=>{if(m.completed)finalResult=m;});child.once('exit',(code,signal)=>resolve({pid:child.pid,code,signal}));});child.send(c);attempts.push(await completed);
  }
  assert(finalResult?.completed,'no actual recovered output');assert.equal(finalResult.result.purchaseId,id);
  const snap=await call('/snapshot',{id}),W=snap.events.filter(x=>x.phase==='completed').length;
  const journal=fs.existsSync(trialDir+'/service.jsonl')?fs.readFileSync(trialDir+'/service.jsonl','utf8').trim().split('\n').filter(Boolean).map(JSON.parse):[];const S=journal.filter(x=>x.event==='execution').length;
  assert.equal(!!snap.kill,phase!=='normal');assert.equal(attempts.length,phase==='normal'?1:2);
  const expectedW=phase==='normal'?1:(phase==='completed'||['B0','B1'].includes(configuration)?2:1);
  const expectedS=phase==='completed'?1:phase==='result_stage'?(configuration==='B0'||configuration==='B1'?1:0):phase==='journal'?(configuration==='B0'||configuration==='B1'?2:1):1;
  assert.equal(W,expectedW);assert.equal(S,expectedS);
  const row={id,cohort:'component',configuration,phase,block,repetition,height,sourceSha256:sha(source),attempts,W,S,completedOutput:finalResult.result,cachedRecovery:finalResult.cached,kill:snap.kill,verified:true};results.push(row);fs.appendFileSync(dir+'/episodes.jsonl',JSON.stringify(row)+'\n');
 }
 console.log(JSON.stringify({blockCompleted:block,total:results.length}));
}fs.writeFileSync(dir+'/verification.json',JSON.stringify({actualComponentExecutions:true,onchainPayments:false,episodes:results.length,allVerified:results.length===160,completedUtc:new Date().toISOString(),node:process.version},null,2));console.log(JSON.stringify({completed:true,directory:dir,episodes:results.length}));}
finally{observer.kill();lines.close();}
