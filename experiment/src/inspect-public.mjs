// Read-only inspection. No key, signing or broadcast method is used.
import fs from 'node:fs';import {Contract,keccak256,formatEther,TypedDataEncoder} from 'ethers';import {CHAIN,WALLET,USDC,MERCHANT,RPCS,PUBLIC_RPCS,ABI,provider} from './common.mjs';
const reports=[];
for(const [i,rpc] of RPCS.entries()){const p=provider(rpc);try{
 if(BigInt(await p.send('eth_chainId',[]))!==BigInt(CHAIN))throw Error('chain mismatch');
 const block=await p.send('eth_getBlockByNumber',['finalized',false]),tag=block.number,token=new Contract(USDC,ABI,p);
 const [eth,nonce,code,balance,name,decimals,merchantCode,domain]=await Promise.all([p.send('eth_getBalance',[WALLET,tag]),p.send('eth_getTransactionCount',[WALLET,'pending']),p.send('eth_getCode',[USDC,tag]),token.balanceOf(WALLET,{blockTag:tag}),token.name({blockTag:tag}),token.decimals({blockTag:tag}),p.send('eth_getCode',[MERCHANT,tag]),token.DOMAIN_SEPARATOR({blockTag:tag})]);
 const version='2',computed=TypedDataEncoder.hashDomain({name,version,chainId:CHAIN,verifyingContract:USDC});if(computed.toLowerCase()!==domain.toLowerCase())throw Error('unverified EIP712 domain version');
 reports.push({rpc:PUBLIC_RPCS[i],transport:rpc,chainId:CHAIN,blockNumber:parseInt(tag,16),blockHash:block.hash,blockTimestamp:parseInt(block.timestamp,16),wallet:WALLET,ethWei:BigInt(eth).toString(),eth:formatEther(BigInt(eth)),pendingNonce:parseInt(nonce,16),asset:USDC,tokenBalanceBaseUnits:balance.toString(),tokenName:name,tokenVersion:version,domainVerifiedAgainstOnchainSeparator:true,tokenDecimals:Number(decimals),tokenCodeHash:keccak256(code),tokenDomainSeparator:domain,merchant:MERCHANT,merchantIsContract:merchantCode!=='0x',status:'verified_read_only'});
 }catch(e){reports.push({rpc:PUBLIC_RPCS[i],status:'failed',reason:e.shortMessage||e.code||e.name});}finally{await p.destroy();}
 console.log(JSON.stringify(reports.at(-1)));
}
fs.writeFileSync('evidence/public-inspection.json',JSON.stringify({observedUtc:new Date().toISOString(),reports},null,2));if(reports.every(r=>r.status==='failed'))process.exitCode=1;
