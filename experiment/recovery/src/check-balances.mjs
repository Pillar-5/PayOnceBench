// Public, read-only balance snapshots. Never signs or broadcasts transactions.
import fs from 'node:fs';import {Contract,formatEther,formatUnits} from 'ethers';import {CHAIN,WALLET,USDC,WETH,ABI,WETH_ABI,provider,RPCS,PUBLIC_RPCS} from './common.mjs';
const observedUtc=new Date().toISOString(),reports=[];
for(const [index,rpc] of RPCS.entries()){
 const p=provider(rpc);
 try{
  if(BigInt(await p.send('eth_chainId',[]))!==BigInt(CHAIN))throw Error('wrong chain');
  const latest=await p.send('eth_getBlockByNumber',['latest',false]),finalized=await p.send('eth_getBlockByNumber',['finalized',false]);
  const usdc=new Contract(USDC,ABI,p),weth=new Contract(WETH,WETH_ABI,p),snapshots=[];
  for(const [tag,block] of [['latest',latest],['finalized',finalized]]){
   const [native,usd,wrapped]=await Promise.all([p.send('eth_getBalance',[WALLET,block.number]),usdc.balanceOf(WALLET,{blockTag:block.number}),weth.balanceOf(WALLET,{blockTag:block.number})]);
   snapshots.push({tag,blockNumber:Number(BigInt(block.number)),blockHash:block.hash,ethWei:BigInt(native).toString(),eth:formatEther(BigInt(native)),usdcBaseUnits:usd.toString(),usdc:formatUnits(usd,6),wethWei:wrapped.toString(),weth:formatEther(wrapped)});
  }
  reports.push({provider:PUBLIC_RPCS[index],chainId:CHAIN,wallet:WALLET,usdcContract:USDC,wethContract:WETH,snapshots,status:'verified_read_only'});
 }catch(e){reports.push({provider:PUBLIC_RPCS[index],status:'failed',reason:e.code||e.name});}finally{await p.destroy();}
}
const result={observedUtc,reports};fs.mkdirSync('evidence/balances',{recursive:true});const file='evidence/balances/'+observedUtc.replaceAll(/[:.]/g,'-')+'.json';fs.writeFileSync(file,JSON.stringify(result,null,2));console.log(JSON.stringify({file,...result}));if(reports.every(r=>r.status==='failed'))process.exitCode=1;
