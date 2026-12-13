import fs from 'node:fs';import assert from 'node:assert/strict';import {Trie} from '@ethereumjs/trie';import {encodeRlp,concat,getBytes,hexlify,toBeHex} from 'ethers';
const integer=v=>BigInt(v)===0n?'0x':toBeHex(BigInt(v));
export async function verifyReceiptCommitment(p,blockHash,dir){
 fs.mkdirSync(dir,{recursive:true});const file=dir+'/'+blockHash+'.json';if(fs.existsSync(file)){const prior=JSON.parse(fs.readFileSync(file));if(prior.verified)return prior;}
 const block=await p.send('eth_getBlockByHash',[blockHash,true]);let receipts;try{receipts=await p.send('eth_getBlockReceipts',[block.number]);}catch{receipts=[];for(const tx of block.transactions)receipts.push(await p.send('eth_getTransactionReceipt',[tx.hash]));}
 const trie=new Trie(),ordered=[...receipts].sort((a,b)=>Number(BigInt(a.transactionIndex)-BigInt(b.transactionIndex)));assert.equal(ordered.length,block.transactions.length);
 for(let i=0;i<ordered.length;i++){const r=ordered[i];assert.equal(Number(BigInt(r.transactionIndex)),i);assert.equal(r.blockHash,blockHash);assert.equal(r.transactionHash,block.transactions[i].hash);const fields=[integer(r.status),integer(r.cumulativeGasUsed),r.logsBloom,r.logs.map(l=>[l.address,l.topics,l.data])];let encoded=encodeRlp(fields);if(BigInt(r.type)!==0n)encoded=concat([toBeHex(BigInt(r.type)),encoded]);await trie.put(getBytes(encodeRlp(integer(i))),getBytes(encoded));}
 const root=hexlify(trie.root()),verified=root.toLowerCase()===block.receiptsRoot.toLowerCase();const proof={blockHash,blockNumber:block.number,receiptsRoot:block.receiptsRoot,computedReceiptsRoot:root,receiptCount:receipts.length,verified,block,receipts};fs.writeFileSync(file,JSON.stringify(proof));assert(verified,'canonical public receipt root mismatch');return proof;
}
