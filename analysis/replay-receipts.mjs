// Offline, fresh receipt-trie replay from retained public-chain bytes. No provider/signer exists.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {Worker,isMainThread,parentPort,workerData} from 'node:worker_threads';
import {fileURLToPath} from 'node:url';

const here=path.dirname(fileURLToPath(import.meta.url));
const resolvedProject=path.resolve(here,'../experiment');
const require=createRequire(path.join(resolvedProject,'package.json'));
const {Trie}=require('@ethereumjs/trie');
const {encodeRlp,concat,getBytes,hexlify,toBeHex,version:ethersVersion}=require('ethers');
const sha=bytes=>crypto.createHash('sha256').update(bytes).digest('hex');
const integer=value=>BigInt(value)===0n?'0x':toBeHex(BigInt(value));
const lower=value=>typeof value==='string'?value.toLowerCase():value;
const equalHex=(a,b)=>lower(a)===lower(b);
function encodeReceipt(receipt){
  let encoded=encodeRlp([integer(receipt.status),integer(receipt.cumulativeGasUsed),receipt.logsBloom,receipt.logs.map(log=>[log.address,log.topics,log.data])]);
  if(BigInt(receipt.type)!==0n)encoded=concat([toBeHex(BigInt(receipt.type)),encoded]);
  return encoded;
}
function matchingTransaction(actual,retained){
  for(const field of ['hash','from','to','input'])assert.equal(lower(actual[field]),lower(retained[field]),'ledger/block transaction '+field);
  for(const field of ['nonce','value','gas'])assert.equal(BigInt(actual[field]),BigInt(retained[field]),'ledger/block transaction '+field);
}
async function check(file,ledgerRows,finalizedHeight){
  const bytes=fs.readFileSync(file),proof=JSON.parse(bytes),block=proof.block;
  const info={file:path.basename(file),sourceSha256:sha(bytes),sourceBytes:bytes.length,blockHash:block.hash,blockNumber:block.number,receiptCount:proof.receipts.length,producerVerifiedFlag:proof.verified};
  assert(equalHex(block.hash,proof.blockHash),'retained block hash disagreement');
  assert.equal(BigInt(block.number),BigInt(proof.blockNumber),'retained block number disagreement');
  assert.equal(proof.receipts.length,block.transactions.length,'receipt/transaction cardinality');
  const receipts=[...proof.receipts].sort((a,b)=>Number(BigInt(a.transactionIndex)-BigInt(b.transactionIndex)));
  const receiptByHash=new Map(),transactionByHash=new Map(),logIds=new Set();
  const trie=new Trie();let cumulative=0n,logCount=0;
  for(let index=0;index<receipts.length;index++){
    const receipt=receipts[index],transaction=block.transactions[index];
    assert.equal(Number(BigInt(receipt.transactionIndex)),index,'nonconsecutive receipt transaction index');
    assert(equalHex(receipt.transactionHash,transaction.hash),'receipt/transaction hash');
    assert(equalHex(receipt.blockHash,block.hash),'receipt block hash');
    assert.equal(BigInt(receipt.blockNumber),BigInt(block.number),'receipt block number');
    assert.equal(BigInt(receipt.cumulativeGasUsed)-cumulative,BigInt(receipt.gasUsed),'cumulative charged gas increment');
    cumulative=BigInt(receipt.cumulativeGasUsed);
    assert(!receiptByHash.has(lower(receipt.transactionHash)),'duplicate receipt transaction hash');
    for(const log of receipt.logs){
      assert.equal(log.removed??false,false,'removed log');
      if(log.transactionHash!==undefined)assert(equalHex(log.transactionHash,receipt.transactionHash),'log transaction hash');
      if(log.blockHash!==undefined)assert(equalHex(log.blockHash,block.hash),'log block hash');
      if(log.blockNumber!==undefined)assert.equal(BigInt(log.blockNumber),BigInt(block.number),'log block number');
      if(log.transactionIndex!==undefined)assert.equal(BigInt(log.transactionIndex),BigInt(index),'log transaction index');
      if(log.logIndex!==undefined){const id=BigInt(log.logIndex).toString();assert(!logIds.has(id),'duplicate log index within block');logIds.add(id);}
      logCount++;
    }
    receiptByHash.set(lower(receipt.transactionHash),receipt);transactionByHash.set(lower(transaction.hash),transaction);
    await trie.put(getBytes(encodeRlp(integer(index))),getBytes(encodeReceipt(receipt)));
  }
  const root=hexlify(trie.root());assert(equalHex(root,block.receiptsRoot),'fresh receipt trie root differs from retained header');
  assert(equalHex(root,proof.receiptsRoot),'fresh root differs from retained declared root');
  const matched=[];
  for(const row of ledgerRows){
    assert(BigInt(row.receipt.blockNumber)<=BigInt(finalizedHeight),'ledger receipt exceeds retained finalized checkpoint');
    const receipt=receiptByHash.get(lower(row.hash)),transaction=transactionByHash.get(lower(row.hash));
    assert(receipt&&transaction,'ledger hash absent from raw block receipts');
    assert(equalHex(encodeReceipt(receipt),encodeReceipt(row.receipt)),'ledger/raw receipt consensus encoding');
    for(const field of ['gasUsed','effectiveGasPrice','cumulativeGasUsed','transactionIndex','blockNumber'])assert.equal(BigInt(receipt[field]),BigInt(row.receipt[field]),'ledger/raw receipt '+field);
    assert(equalHex(receipt.blockHash,row.receipt.blockHash),'ledger/raw receipt block hash');
    matchingTransaction(transaction,row.tx);matched.push(row.hash);
  }
  return {...info,status:'PASS',freshReceiptsRoot:root,logCount,matchedLedgerHashes:matched};
}

if(!isMainThread){
  parentPort.on('message',async job=>{
    if(job.stop){parentPort.close();return;}
    try{parentPort.postMessage({result:await check(job.file,job.ledgerRows,workerData.finalizedHeight)});}
    catch(error){parentPort.postMessage({failure:{file:path.basename(job.file),status:'FAIL',error:error.message}});}
  });
}else{
  const snapshot=path.resolve(process.argv[2]??path.join(resolvedProject,'snapshots/20261206T090200Z'));
  const out=path.resolve(process.argv[3]??here);fs.mkdirSync(out,{recursive:true});
  const files=fs.readdirSync(path.join(snapshot,'receipt-proofs')).filter(f=>f.endsWith('.json')).sort().map(f=>path.join(snapshot,'receipt-proofs',f));
  const ledgerBytes=fs.readFileSync(path.join(snapshot,'ledger-evidence.json')),ledger=JSON.parse(ledgerBytes);
  const finalityBytes=fs.readFileSync(path.join(snapshot,'finality.json')),finality=JSON.parse(finalityBytes);
  assert(finality.allFinalized,'retained finality gate incomplete');assert.equal(finality.transactionCount,ledger.length);
  const byBlock=new Map();for(const row of ledger){assert(row.tx&&row.receipt,'unknown retained ledger observation');const key=lower(row.receipt.blockHash);if(!byBlock.has(key))byBlock.set(key,[]);byBlock.get(key).push(row);}
  const startedUtc=new Date().toISOString(),resultFile=path.join(out,'root-results.jsonl'),failureFile=path.join(out,'failures.jsonl');
  fs.writeFileSync(resultFile,'');fs.writeFileSync(failureFile,'');
  let next=0,checked=0,passed=0,totalReceipts=0,totalLogs=0,totalBytes=0,finishedWorkers=0;
  const matched=new Set(),failures=[];
  const writeStatus=state=>{
    const report={state,startedUtc,updatedUtc:new Date().toISOString(),blocksChecked:checked,blocksTarget:files.length,blocksPassed:passed,receiptCount:totalReceipts,logCount:totalLogs,sourceBytesRead:totalBytes,matchedLedgerTransactions:matched.size,ledgerTransactions:ledger.length,failureCount:failures.length};
    const temporary=path.join(out,'progress.tmp.json');fs.writeFileSync(temporary,JSON.stringify(report,null,2));fs.renameSync(temporary,path.join(out,'progress.json'));console.log(JSON.stringify(report));
    return report;
  };
  const workers=Array.from({length:2},()=>new Worker(fileURLToPath(import.meta.url),{workerData:{finalizedHeight:finality.finalizedBlock.number},resourceLimits:{maxOldGenerationSizeMb:1536}}));
  writeStatus('RUNNING_OFFLINE_FRESH_ROOT_REPLAY');
  const dispatch=worker=>{
    if(next>=files.length){worker.postMessage({stop:true});return;}
    const file=files[next++],hash=path.basename(file,'.json');worker.postMessage({file,ledgerRows:byBlock.get(lower(hash))??[]});
  };
  await Promise.all(workers.map(worker=>new Promise((resolve,reject)=>{
    worker.on('message',message=>{
      checked++;
      if(message.result){const value=message.result;passed++;totalReceipts+=value.receiptCount;totalLogs+=value.logCount;totalBytes+=value.sourceBytes;for(const hash of value.matchedLedgerHashes){assert(!matched.has(hash),'ledger transaction matched more than once');matched.add(hash);}fs.appendFileSync(resultFile,JSON.stringify(value)+'\n');}
      else{failures.push(message.failure);fs.appendFileSync(failureFile,JSON.stringify(message.failure)+'\n');}
      if(checked%50===0||checked===files.length)writeStatus('RUNNING_OFFLINE_FRESH_ROOT_REPLAY');dispatch(worker);
    });
    worker.on('error',reject);worker.on('exit',code=>code===0?resolve():reject(Error('Receipt replay worker exit '+code)));dispatch(worker);
  })));
  const missing=ledger.filter(row=>!matched.has(row.hash)).map(row=>row.hash);
  const report={...writeStatus(failures.length===0&&missing.length===0&&passed===files.length?'PASS':'FAIL'),completedUtc:new Date().toISOString(),offline:true,networkRequests:0,newSignatures:0,newTransactions:0,trustScope:'Fresh reconstruction of receipt commitments from retained raw public-block receipts against retained headers; not a new network/finality query or independent Ethereum-consensus proof.',ledgerEvidenceSha256:sha(ledgerBytes),retainedFinalitySha256:sha(finalityBytes),scriptSha256:sha(fs.readFileSync(fileURLToPath(import.meta.url))),rootResultsSha256:sha(fs.readFileSync(resultFile)),nodeVersion:process.version,ethersVersion,trieVersion:JSON.parse(fs.readFileSync(path.join(resolvedProject,'node_modules/@ethereumjs/trie/package.json'))).version,missingLedgerHashes:missing,failures};
  fs.writeFileSync(path.join(out,'verification.json'),JSON.stringify(report,null,2));if(report.state!=='PASS')process.exitCode=1;
}
