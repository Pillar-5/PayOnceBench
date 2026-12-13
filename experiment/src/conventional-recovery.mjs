// Merchant recovery using its recorded receipt and ordinary public token logs only.
import {Interface} from 'ethers';import {WALLET,MERCHANT,authorization,log} from './common.mjs';import {confirmedTransfer} from './payment-proof.mjs';
export async function conventionalRecovery(p,old,original,asset,dir,id){
 const candidates=new Set(old.tx?[old.tx]:[]),topic=new Interface(['event Transfer(address indexed from,address indexed to,uint256 value)']).getEvent('Transfer').topicHash;
 const head=Number(BigInt(await p.send('eth_blockNumber',[]))),from=old.fromBlock,word=x=>'0x'+x.toLowerCase().slice(2).padStart(64,'0');let logCalls=0;
 for(let first=from;first<=head;first+=50){const logs=await p.send('eth_getLogs',[{address:asset.address,fromBlock:'0x'+first.toString(16),toBlock:'0x'+Math.min(first+49,head).toString(16),topics:[topic,word(WALLET),word(MERCHANT)]}]);logCalls++;for(const l of logs)candidates.add(l.transactionHash);}
 log(dir+'/baseline-recovery.jsonl',{purchaseId:id,event:'ordinary_public_log_lookup',fromBlock:from,toBlock:head,logCalls,candidates:candidates.size,authorizationKey:authorization(original).key});
 for(const hash of candidates){const receipt=await p.send('eth_getTransactionReceipt',[hash]);if(!receipt)continue;const tx=await p.send('eth_getTransactionByHash',[hash]);if(tx&&confirmedTransfer(tx,receipt,original))return hash;}
 return null;
}
