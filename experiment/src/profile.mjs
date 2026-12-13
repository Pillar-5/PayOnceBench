import fs from 'node:fs';import assert from 'node:assert/strict';import {sha,CHAIN} from './common.mjs';
export function computeProfile(block,receipts){
 assert.equal(receipts.length,block.transactions.length);const hashes=new Set(block.transactions.map(t=>t.hash));assert.equal(hashes.size,block.transactions.length);let gas=0n,fees=0n,value=0n,success=0,reverted=0,contracts=0;const senders=new Set();
 for(const tx of block.transactions){senders.add(tx.from.toLowerCase());value+=BigInt(tx.value);if(tx.input!=='0x')contracts++;}
 for(const r of receipts){assert(hashes.delete(r.transactionHash));assert.equal(r.blockHash,block.hash);gas+=BigInt(r.gasUsed);fees+=BigInt(r.gasUsed)*BigInt(r.effectiveGasPrice);if(BigInt(r.status)===1n)success++;else if(BigInt(r.status)===0n)reverted++;else throw Error('Unknown receipt status');}
 assert.equal(hashes.size,0);let previous=0n;for(const r of [...receipts].sort((a,b)=>Number(BigInt(a.transactionIndex)-BigInt(b.transactionIndex)))){const cumulative=BigInt(r.cumulativeGasUsed);assert.equal(cumulative-previous,BigInt(r.gasUsed));previous=cumulative;}assert.equal(gas,previous);
 // Current Sepolia accounting distinguishes header block gas from charged receipt gas.
 // Never force equality: EIP-8037 explicitly changes this relation.
 let blobFees=0n;for(const r of receipts)if(r.blobGasUsed&&r.blobGasPrice)blobFees+=BigInt(r.blobGasUsed)*BigInt(r.blobGasPrice);
 return {chainId:CHAIN,blockNumber:Number(BigInt(block.number)),blockHash:block.hash,parentHash:block.parentHash,timestampUnix:Number(BigInt(block.timestamp)),transactionCount:block.transactions.length,successfulTransactions:success,revertedTransactions:reverted,contractInputTransactions:contracts,uniqueSenders:senders.size,headerGasUsed:BigInt(block.gasUsed).toString(),transactionGasCharged:gas.toString(),gasLimit:BigInt(block.gasLimit).toString(),transactionGasFeeWei:fees.toString(),blobFeeWei:blobFees.toString(),transactionValueWei:value.toString(),receiptsRoot:block.receiptsRoot};
}
export async function loadPublicProfile(p,height,directory){
 fs.mkdirSync(directory,{recursive:true});const file=directory+'/block-'+height+'.json';let source,mode;
 if(fs.existsSync(file)){source=JSON.parse(fs.readFileSync(file));mode='retained_public_snapshot';}else{
  const finalized=await p.send('eth_getBlockByNumber',['finalized',false]);assert(BigInt(height)<=BigInt(finalized.number),'requested block is not finalized');const block=await p.send('eth_getBlockByNumber',['0x'+height.toString(16),true]);
  let receipts;try{receipts=await p.send('eth_getBlockReceipts',[block.number]);}catch{receipts=[];for(const tx of block.transactions)receipts.push(await p.send('eth_getTransactionReceipt',[tx.hash]));}
  source={retrievedUtc:new Date().toISOString(),source:'public Ethereum Sepolia RPC',finalizedCheckpoint:{number:finalized.number,hash:finalized.hash},block,receipts};fs.writeFileSync(file,JSON.stringify(source));computeProfile(block,receipts);mode='live_public_RPC';
 }
 return {profile:computeProfile(source.block,source.receipts),sourceFile:file,sourceSha256:sha(fs.readFileSync(file)),sourceMode:mode};
}
