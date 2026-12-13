import fs from 'node:fs';import assert from 'node:assert/strict';import {Contract,keccak256} from 'ethers';import {WALLET,USDC,WETH,MERCHANT,RPCS,provider} from './common.mjs';
export const TREASURY_ABI=['function owner() view returns(address)','function usdc() view returns(address)','function weth() view returns(address)','function sweep(address token,uint256 amount)','event StudyFundsReturned(address indexed token,address indexed owner,uint256 amount)'];
export async function verifyTreasury(plan,dir){
 const artifact=JSON.parse(fs.readFileSync('artifacts/StudyTreasury.json')),reports=[];
 for(const url of RPCS){const p=provider(url);try{
  const code=await p.getCode(MERCHANT);assert(code!=='0x','treasury is not deployed');
  const expected=Buffer.from(artifact.contract.evm.deployedBytecode.object,'hex'),actual=Buffer.from(code.slice(2),'hex');assert.equal(actual.length,expected.length);
  // Verify immutable values through public getters and all other runtime bytes against the pinned compiler output.
  for(const ranges of Object.values(artifact.contract.evm.deployedBytecode.immutableReferences))for(const {start,length} of ranges){expected.fill(0,start,start+length);actual.fill(0,start,start+length);}
  assert(expected.equals(actual),'runtime bytecode differs from compiled study contract');
  const c=new Contract(MERCHANT,TREASURY_ABI,p),owner=await c.owner(),usdc=await c.usdc(),weth=await c.weth();assert.equal(owner.toLowerCase(),WALLET.toLowerCase());assert.equal(usdc.toLowerCase(),USDC.toLowerCase());assert.equal(weth.toLowerCase(),WETH.toLowerCase());
  reports.push({provider:url,address:MERCHANT,owner,usdc,weth,code,codeHash:keccak256(code),verified:true});
 }finally{await p.destroy();}}
 fs.writeFileSync(dir+'/treasury-verification.json',JSON.stringify({observedUtc:new Date().toISOString(),reports},null,2));return reports;
}
