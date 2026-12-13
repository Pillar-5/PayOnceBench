import fs from 'node:fs';import {createHash} from 'node:crypto';
import {JsonRpcProvider,FetchRequest} from 'ethers';
export const CHAIN=11155111,NETWORK='eip155:11155111';
export const WALLET='0x67a402B8E29b9778992C92fdbacc176DF529899C';
export const USDC='0x1c7D4B196Cb0C7B01d743Fbc6116a902379C7238';
export const WETH='0xfFf9976782d46CC05630D1f6eBAb18b2324d6B14';
export const WETH_ABI=['function name() view returns(string)','function symbol() view returns(string)','function decimals() view returns(uint8)','function balanceOf(address) view returns(uint256)','function allowance(address,address) view returns(uint256)','function approve(address,uint256) returns(bool)','function deposit() payable','function withdraw(uint256)','event Transfer(address indexed src,address indexed dst,uint256 wad)','event Deposit(address indexed dst,uint256 wad)'];
export const ASSETS={USDC:{id:'USDC',address:USDC,method:'eip3009',decimals:6,prices:['100','1000000','20000000'],defaultPrice:'1000000',extra:{assetTransferMethod:'eip3009',name:'USDC',version:'2'}},WETH:{id:'WETH',address:WETH,method:'permit2',decimals:18,prices:['1000000000','100000000000000','100000000000000000'],defaultPrice:'100000000000000',extra:{assetTransferMethod:'permit2'}}};
export function authorization(payload){const permit=payload.payload.permit2Authorization;if(permit)return {key:WETH.toLowerCase()+':'+permit.nonce,method:'permit2',asset:WETH,nonce:permit.nonce,from:permit.from,to:permit.witness.to,amount:permit.permitted.amount,deadline:permit.deadline,data:permit,signature:payload.payload.signature};const a=payload.payload.authorization;return {key:USDC.toLowerCase()+':'+a.nonce,method:'eip3009',asset:USDC,nonce:a.nonce,from:a.from,to:a.to,amount:a.value,deadline:a.validBefore,data:a,signature:payload.payload.signature};}
export const MERCHANT=fs.existsSync('network-config.json')?JSON.parse(fs.readFileSync('network-config.json')).merchant:'0x0000000000000000000000000000000000000000';
export const PUBLIC_RPCS=['https://ethereum-sepolia-rpc.publicnode.com','https://sepolia.gateway.tenderly.co'];
export const RPCS=PUBLIC_RPCS;
export function provider(url){const req=new FetchRequest(url);req.timeout=30000;return new JsonRpcProvider(req,CHAIN,{staticNetwork:true,batchMaxCount:1,cacheTimeout:-1,pollingInterval:1500});}
export const ABI=['function name() view returns(string)','function version() view returns(string)','function decimals() view returns(uint8)','function balanceOf(address) view returns(uint256)','function authorizationState(address,bytes32) view returns(bool)','function DOMAIN_SEPARATOR() view returns(bytes32)','function transferWithAuthorization(address,address,uint256,uint256,uint256,bytes32,uint8,bytes32,bytes32)','event Transfer(address indexed from,address indexed to,uint256 value)','event AuthorizationUsed(address indexed authorizer,bytes32 indexed nonce)'];
export const types={TransferWithAuthorization:[{name:'from',type:'address'},{name:'to',type:'address'},{name:'value',type:'uint256'},{name:'validAfter',type:'uint256'},{name:'validBefore',type:'uint256'},{name:'nonce',type:'bytes32'}]};
export const sha=b=>createHash('sha256').update(b).digest('hex');
export const protectText=text=>text.replace(/https?:\/\/[^\s"'<>]*alchemy\.com\/v2\/[A-Za-z0-9_-]+/g,'[protected RPC URL]');
export function log(file,entry){fs.mkdirSync(file.slice(0,file.lastIndexOf('/')),{recursive:true});fs.appendFileSync(file,JSON.stringify({utc:new Date().toISOString(),...entry},(key,value)=>typeof value==='string'?protectText(value):value)+'\n');}
export const encode=v=>Buffer.from(JSON.stringify(v)).toString('base64');
export const decode=v=>JSON.parse(Buffer.from(v,'base64').toString());
