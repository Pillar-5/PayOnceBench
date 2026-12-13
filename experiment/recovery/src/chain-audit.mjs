import fs from 'node:fs';import assert from 'node:assert/strict';import {Contract,Interface} from 'ethers';import {PERMIT2_ADDRESS} from '@x402/evm';import {ASSETS,WALLET,MERCHANT,USDC,WETH,ABI,WETH_ABI,authorization} from './common.mjs';
// Additional public state evidence, independent of middleware decisions and local intent labels.
export async function nonceEvidence(payloads,p,blockTag){
 const result=[];for(const payload of payloads){const a=authorization(payload);if(a.method==='eip3009'){
  const used=await new Contract(USDC,ABI,p).authorizationState(WALLET,a.nonce,{blockTag});result.push({authorizationKey:a.key,kind:'USDC.authorizationState',used,blockTag});
 }else{
  const nonce=BigInt(a.nonce),word=nonce>>8n,bit=nonce&255n,bitmap=await new Contract(PERMIT2_ADDRESS,['function nonceBitmap(address,uint256) view returns(uint256)'],p).nonceBitmap(WALLET,word,{blockTag});result.push({authorizationKey:a.key,kind:'Permit2.nonceBitmap',word:word.toString(),bit:bit.toString(),bitmap:bitmap.toString(),used:(bitmap&(1n<<bit))!==0n,blockTag});
 }}return result;
}
export async function auditCapital(plan,dir,p,ledger){
 const end=await p.send('eth_getBlockByNumber',['finalized',false]),start=plan.observedBlock.number,from=Number(BigInt(start))+1,to=Number(BigInt(end.number));
 const eth=BigInt(await p.send('eth_getBalance',[WALLET,end.number]));let explainedEth=BigInt(plan.observedBalanceWei),fees=0n;
 for(const row of ledger){const tx=row.tx,r=row.receipt;fees+=BigInt(r.gasUsed)*BigInt(r.effectiveGasPrice);if(BigInt(r.status)===1n){explainedEth-=BigInt(tx.value);if(row.kind==='unwrap'){const parsed=new Interface(WETH_ABI).parseTransaction({data:tx.input});assert.equal(parsed.name,'withdraw');explainedEth+=parsed.args[0];}}}
 explainedEth-=fees;const assets={},rawLogs={};const transferTopic=new Interface(ABI).getEvent('Transfer').topicHash;
 for(const asset of Object.values(ASSETS)){
  const token=new Contract(asset.address,asset.id==='USDC'?ABI:WETH_ABI,p),logs=[];
  for(let first=from;first<=to;first+=2000){const last=Math.min(first+1999,to),f='0x'+first.toString(16),l='0x'+last.toString(16),word='0x'+WALLET.toLowerCase().slice(2).padStart(64,'0');
   const sent=await p.send('eth_getLogs',[{address:asset.address,fromBlock:f,toBlock:l,topics:[transferTopic,word]}]),received=await p.send('eth_getLogs',[{address:asset.address,fromBlock:f,toBlock:l,topics:[transferTopic,null,word]}]);logs.push(...sent,...received);
  }
  const unique=[...new Map(logs.map(l=>[l.transactionHash+':'+l.logIndex,l])).values()];rawLogs[asset.id]=unique;let delta=0n;
  for(const l of unique){const fromAddress='0x'+l.topics[1].slice(-40),toAddress='0x'+l.topics[2].slice(-40),amount=BigInt(l.data);if(fromAddress.toLowerCase()===WALLET.toLowerCase())delta-=amount;if(toAddress.toLowerCase()===WALLET.toLowerCase())delta+=amount;}
  if(asset.id==='WETH')for(const row of ledger)if(BigInt(row.receipt.status)===1n){if(row.kind==='setup:1')delta+=BigInt(plan.wrapWei);if(row.kind==='unwrap')delta-=new Interface(WETH_ABI).parseTransaction({data:row.tx.input}).args[0];}
  const initial=BigInt(plan.assets[asset.id].observedTokenBalanceBaseUnits),wallet=await token.balanceOf(WALLET,{blockTag:end.number}),merchant=await token.balanceOf(MERCHANT,{blockTag:end.number});
  assets[asset.id]={initialBaseUnits:initial.toString(),allPublicTransferDelta:delta.toString(),expectedWalletBaseUnits:(initial+delta).toString(),observedWalletBaseUnits:wallet.toString(),merchantBaseUnits:merchant.toString(),matches:initial+delta===wallet,externalTransfers:unique.filter(l=>!ledger.some(row=>row.hash===l.transactionHash))};
 }
 const report={observedUtc:new Date().toISOString(),startBlock:plan.observedBlock,endBlock:{number:end.number,hash:end.hash},allLedgerGasFeeWei:fees.toString(),nativeExpectedWei:explainedEth.toString(),nativeObservedWei:eth.toString(),nativeResidualWei:(eth-explainedEth).toString(),assets,allMatched:eth===explainedEth&&Object.values(assets).every(a=>a.matches&&a.merchantBaseUnits==='0'),notes:['Token reconstruction includes all public wallet Transfer logs, including separately listed faucet/external funding.','Nonzero unexplained native residual requires investigation before a final claim.','Gross recycled payments are not net expenditure.']};
 fs.writeFileSync(dir+'/capital-public-logs.json',JSON.stringify(rawLogs));fs.writeFileSync(dir+'/capital-reconciliation.json',JSON.stringify(report,null,2));return report;
}
