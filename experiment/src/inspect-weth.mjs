import fs from 'node:fs';import {Contract,keccak256,formatEther} from 'ethers';import {PERMIT2_ADDRESS,x402ExactPermit2ProxyAddress,x402ExactPermit2ProxyABI} from '@x402/evm';import {CHAIN,WALLET,WETH,WETH_ABI,MERCHANT,RPCS,PUBLIC_RPCS,provider} from './common.mjs';
const reports=[];
for(const [i,rpc] of RPCS.entries()){const p=provider(rpc);try{
 if(BigInt(await p.send('eth_chainId',[]))!==BigInt(CHAIN))throw Error('chain mismatch');
 const block=await p.send('eth_getBlockByNumber',['finalized',false]),tag=block.number,token=new Contract(WETH,WETH_ABI,p);
 const code={};for(const [name,address] of Object.entries({WETH,Permit2:PERMIT2_ADDRESS,x402ExactPermit2Proxy:x402ExactPermit2ProxyAddress,merchant:MERCHANT})){const bytes=await p.send('eth_getCode',[address,tag]);code[name]={address,deployed:bytes!=='0x',keccak256:keccak256(bytes)};}
 const [eth,balance,allowance,symbol,decimals]=await Promise.all([p.send('eth_getBalance',[WALLET,tag]),token.balanceOf(WALLET,{blockTag:tag}),token.allowance(WALLET,PERMIT2_ADDRESS,{blockTag:tag}),token.symbol({blockTag:tag}),token.decimals({blockTag:tag})]);
 let proxyPermit2;if(code.x402ExactPermit2Proxy.deployed)proxyPermit2=await new Contract(x402ExactPermit2ProxyAddress,x402ExactPermit2ProxyABI,p).PERMIT2({blockTag:tag});
 reports.push({upstream:PUBLIC_RPCS[i],chainId:CHAIN,blockNumber:parseInt(tag,16),blockHash:block.hash,wallet:WALLET,ethWei:BigInt(eth).toString(),eth:formatEther(BigInt(eth)),wethWei:balance.toString(),permit2AllowanceWei:allowance.toString(),symbol,decimals:Number(decimals),contracts:code,proxyPermit2,compatible:code.WETH.deployed&&code.Permit2.deployed&&code.x402ExactPermit2Proxy.deployed&&proxyPermit2?.toLowerCase()===PERMIT2_ADDRESS.toLowerCase()});
 }catch(e){reports.push({upstream:PUBLIC_RPCS[i],error:e.shortMessage||e.code||e.name});}finally{await p.destroy();}console.log(JSON.stringify(reports.at(-1)));
}fs.writeFileSync('evidence/weth-inspection.json',JSON.stringify({observedUtc:new Date().toISOString(),reports},null,2));
