// Startup checks only. No signer, payment request, SDK retry or settlement receipt synthesis.
import fs from 'node:fs';import path from 'node:path';import assert from 'node:assert/strict';
import {ASSETS,MERCHANT,sha,log} from './common.mjs';
const primary='https://rpc.sepolia.ethpandaops.io',observer='https://sepolia.gateway.tenderly.co';
export async function startupRead(url,method,params,dir){
 assert(['eth_getTransactionReceipt','eth_getBlockByNumber','eth_call'].includes(method),'startup verifier is read only');
 for(let attempt=0;;attempt++){
  try{const response=await fetch(url,{method:'POST',headers:{'content-type':'application/json','connection':'close'},body:JSON.stringify({jsonrpc:'2.0',id:1,method,params}),signal:AbortSignal.timeout(30000)});
   if(!response.ok){const e=Error('startup read HTTP '+response.status);e.transient=response.status===429||response.status>=500;throw e;}
   const body=await response.json();if(body.error){const e=Error('startup RPC error '+body.error.code);e.rpcError=true;throw e;}assert(Object.hasOwn(body,'result'));return body.result;
  }catch(e){const retryable=e.transient===true||(!e.rpcError&&!String(e.code??'').startsWith('ERR_ASSERT')&&(e.name==='TypeError'||e.name==='TimeoutError'||e.name==='AbortError'||['ECONNRESET','ETIMEDOUT','EAI_AGAIN','ENOTFOUND'].includes(e.cause?.code||e.code)));
   if(!retryable)throw e;if(attempt>=5){const exhausted=Error('Startup read transport retry budget exhausted',{cause:e});exhausted.code='STARTUP_READ_TRANSPORT_RETRY_EXHAUSTED';throw exhausted;}
   log(dir+'/startup-verification.jsonl',{event:'startup_read_transport_retry',method,provider:url,attempt:attempt+1,errorCode:e.cause?.code||e.code||e.name,notBenchmarkRetry:true});await new Promise(r=>setTimeout(r,Math.min(1000*2**attempt,10000)));
  }
 }
}
export async function startupReceipt(hash,dir){
 const receipt=await startupRead(primary,'eth_getTransactionReceipt',[hash],dir);assert(receipt,'setup receipt absent');assert.equal(receipt.transactionHash,hash);assert.equal(BigInt(receipt.status),1n);
 const block=await startupRead(observer,'eth_getBlockByNumber',[receipt.blockNumber,false],dir);assert.equal(block.hash,receipt.blockHash);return {status:Number(BigInt(receipt.status))};
}
export async function startupOperation(operation,dir,label){for(let attempt=0;;attempt++){try{return await operation();}catch(e){if(attempt>=5||!['ECONNRESET','ETIMEDOUT','EAI_AGAIN','ENOTFOUND','NETWORK_ERROR','TIMEOUT'].includes(e.code))throw e;log(dir+'/startup-verification.jsonl',{event:'startup_operation_transport_retry',label,attempt:attempt+1,errorCode:e.code,notBenchmarkRetry:true});await new Promise(r=>setTimeout(r,Math.min(1000*2**attempt,10000)));}}}
export async function prepareRetainedReturns(plan,dir,budget,completed){
 const cacheDir=dir+'/startup-return-cache';fs.mkdirSync(cacheDir,{recursive:true});
 const rows=budget.db.prepare('SELECT hash,purchase,kind,nonce FROM ledger ORDER BY nonce').all();
 const proofDir=dir+'/operational-reconciliations',files=fs.readdirSync(proofDir).filter(f=>f.endsWith('.json')).sort().reverse();let proof,proofFile;
 for(const file of files){const value=JSON.parse(fs.readFileSync(path.join(proofDir,file)));if(value.ledgerCount===rows.length&&value.allKnownSignedHashesCanonicallyMined&&value.safeToResumeSameScope&&value.records?.length===rows.length){proof=value;proofFile=path.join(proofDir,file);break;}}
 assert(proof,'complete actual reconciliation evidence required before startup');assert([sha(fs.readFileSync('transaction-plan.json')),plan.supersedesApprovedPlanSha256].includes(proof.planSha256));
 const proofSha=sha(fs.readFileSync(proofFile));const receiptMap=new Map();for(let i=0;i<rows.length;i++){const r=proof.records[i],row=rows[i];assert.equal(r.hash,row.hash);assert.equal(r.nonce,row.nonce);assert.equal(row.nonce,plan.observedPendingNonce+i);assert.equal(r.receipt.transactionHash,row.hash);receiptMap.set(row.hash,r.receipt);}
 const tips=await Promise.all([primary,observer].map(url=>startupRead(url,'eth_getBlockByNumber',['finalized',false],dir)));const height=tips.reduce((n,b)=>BigInt(b.number)<n?BigInt(b.number):n,BigInt(tips[0].number));
 const anchorNumber='0x'+height.toString(16),anchors=await Promise.all([primary,observer].map(url=>startupRead(url,'eth_getBlockByNumber',[anchorNumber,false],dir)));assert.equal(anchors[0].hash,anchors[1].hash);const anchor={number:anchorNumber,hash:anchors[0].hash};
 const checkedAnchors=new Map();
 async function checkAnchor(a){const key=a.number+':'+a.hash;if(!checkedAnchors.has(key))checkedAnchors.set(key,(async()=>{for(const url of [primary,observer])assert.equal((await startupRead(url,'eth_getBlockByNumber',[a.number,false],dir)).hash,a.hash,'finalized cache anchor changed');})());await checkedAnchors.get(key);}
 const verified=new Set(),tasks=plan.taskSpecs.filter(t=>completed.has(t.id));let cursor=0,checked=0,reused=0,fresh=0;
 await Promise.all(Array.from({length:4},async()=>{while(cursor<tasks.length){const task=tasks[cursor++],payments=rows.filter(r=>r.purchase===task.id&&r.kind.startsWith('payment:'));if(!payments.length){verified.add(task.id);continue;}
  const row=rows.find(r=>r.kind==='maintenance:'+task.id);if(!row)continue; // Original collector handles genuinely owed capital returns.
  const receipt=receiptMap.get(row.hash);assert.equal(BigInt(receipt.status),1n);const cacheFile=path.join(cacheDir,row.hash+'.json');let entry;
  if(fs.existsSync(cacheFile)){const retained=JSON.parse(fs.readFileSync(cacheFile));entry=retained.evidence;assert.equal(sha(JSON.stringify(entry)),retained.sha256);assert.equal(entry.hash,row.hash);assert.equal(entry.taskId,task.id);assert.equal(entry.asset,ASSETS[task.assetId].address);assert.equal(entry.receiptBlockHash,receipt.blockHash);assert.equal(entry.receiptBlockNumber,receipt.blockNumber);assert.equal(BigInt(entry.balanceHex),0n);assert(BigInt(receipt.blockNumber)<=BigInt(entry.anchor.number));await checkAnchor(entry.anchor);reused++;
  }else{
   // The actual reconciliation checked this receipt's canonical inclusion. Recheck the canonical block before the historical state read.
   for(const url of [primary,observer])assert.equal((await startupRead(url,'eth_getBlockByNumber',[receipt.blockNumber,false],dir)).hash,receipt.blockHash);
   const data='0x70a08231'+MERCHANT.slice(2).toLowerCase().padStart(64,'0');const balanceHex=await startupRead(primary,'eth_call',[{to:ASSETS[task.assetId].address,data},receipt.blockNumber],dir);assert.equal(BigInt(balanceHex),0n,'treasury nonzero at actual return block');
   entry={checkedUtc:new Date().toISOString(),taskId:task.id,hash:row.hash,asset:ASSETS[task.assetId].address,receiptBlockHash:receipt.blockHash,receiptBlockNumber:receipt.blockNumber,balanceHex,anchor,receiptReconciliationFile:proofFile,receiptReconciliationSha256:proofSha,primary,observer,notBenchmarkRetry:true};
   if(BigInt(receipt.blockNumber)<=height){await checkAnchor(anchor);const tmp=cacheFile+'.tmp';fs.writeFileSync(tmp,JSON.stringify({evidence:entry,sha256:sha(JSON.stringify(entry))}));fs.renameSync(tmp,cacheFile);}fresh++;
  }
  verified.add(task.id);checked++;if(checked%50===0)log(dir+'/startup-verification.jsonl',{event:'retained_returns_progress',checked,total:tasks.length,reused,fresh});
 }}));
 await checkAnchor(anchor);log(dir+'/startup-verification.jsonl',{event:'retained_returns_verified',checked,completedTasks:tasks.length,reused,fresh,finalizedAnchor:anchor,proofFile,measuredPaymentBehaviorUnchanged:true});return task=>verified.has(task.id);
}
