import http from 'node:http';import {DatabaseSync} from 'node:sqlite';import {Contract,Interface,verifyTypedData} from 'ethers';import {ExactEvmScheme} from '@x402/evm/exact/facilitator';import {NETWORK,WALLET,provider,log} from './common.mjs';
async function read(req){let text='';for await(const b of req){text+=b;if(text.length>131072)throw Error('request too large');}return JSON.parse(text||'{}');}
function respond(res,code,value){res.writeHead(code,{'content-type':'application/json'});res.end(JSON.stringify(value));}
process.once('message',async c=>{
 const p=provider(c.rpc);let active={id:null,fault:'normal'},triggered=false,dropReceipt=false,db,store;
 if(c.configuration!=='B0'){db=new DatabaseSync(c.dir+'/'+(c.assetId||'WETH')+'-'+c.configuration+'-pending.sqlite');db.exec('PRAGMA journal_mode=WAL; CREATE TABLE IF NOT EXISTS pending(k TEXT PRIMARY KEY,tx TEXT NOT NULL)');store={get:async k=>db.prepare('SELECT tx FROM pending WHERE k=?').get(k)?.tx,set:async(k,tx)=>{db.prepare('INSERT INTO pending VALUES(?,?) ON CONFLICT(k) DO UPDATE SET tx=excluded.tx').run(k,tx);},delete:async k=>{db.prepare('DELETE FROM pending WHERE k=?').run(k);}};}
 const receiptProxy=http.createServer(async(req,res)=>{try{const b=await read(req);if(dropReceipt&&b.method==='eth_getTransactionReceipt'){dropReceipt=false;log(c.dir+'/faults.jsonl',{event:'receipt_rpc_socket_destroyed',purchaseId:active.id,hash:b.params[0],pid:process.pid});req.socket.destroy();return;}const result=await p.send(b.method,b.params);respond(res,200,{jsonrpc:'2.0',id:b.id,result});}catch{respond(res,502,{transportError:true});}});await new Promise(r=>receiptProxy.listen(0,'127.0.0.1',r));
 const adapter={
  getAddresses:()=>[WALLET],getCode:async a=>p.getCode(typeof a==='string'?a:a.address),
  readContract:async a=>{const fn=new Interface(a.abi).getFunction(a.functionName,a.args||[]);return new Contract(a.address,a.abi,p).getFunction(fn.format('sighash')).staticCall(...(a.args||[]),{from:WALLET});},
  verifyTypedData:async a=>verifyTypedData(a.domain,a.types,a.message,a.signature).toLowerCase()===a.address.toLowerCase(),
  writeContract:async a=>{if(!c.broadcastUrl)throw Error('PAYMENTS_NOT_AUTHORIZED');const abi=new Interface(a.abi),fn=abi.getFunction(a.functionName,a.args||[]),data=abi.encodeFunctionData(fn,a.args||[]);const r=await fetch(c.broadcastUrl+'/broadcast',{method:'POST',headers:{'content-type':'application/json',authorization:'Bearer '+c.capability},body:JSON.stringify({purchaseId:active.id,configuration:c.configuration,to:a.address,data})});const result=await r.json();if(!r.ok)throw Error(result.reason||'broadcast rejected');log(c.dir+'/facilitator.jsonl',{event:'broadcast',purchaseId:active.id,configuration:c.configuration,hash:result.hash});return result.hash;},
  sendTransaction:async()=>{throw Error('unsupported transaction');},
  waitForTransactionReceipt:async a=>{
   if(!triggered&&['receipt_transport_loss','facilitator_restart'].includes(active.fault)){triggered=true;dropReceipt=true;}
   const deadline=Date.now()+90000;
   while(Date.now()<deadline){const response=await fetch('http://127.0.0.1:'+receiptProxy.address().port,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({jsonrpc:'2.0',id:1,method:'eth_getTransactionReceipt',params:[a.hash]})});if(!response.ok)throw Error('receipt transport failure');const result=(await response.json()).result;if(result){log(c.dir+'/facilitator.jsonl',{event:'receipt_observed',hash:a.hash,status:result.status,purchaseId:active.id});return {status:BigInt(result.status)===1n?'success':'reverted',logs:result.logs};}await new Promise(r=>setTimeout(r,1500));}
   throw Error('receipt confirmation timeout');
  }
 };
 const sdk=new ExactEvmScheme(adapter,store?{pendingSettlementStore:store}:undefined);
 process.on('message',m=>{if(m.action==='arm'){active=m;triggered=false;process.send({armed:true,purchaseId:m.id});}});
 const server=http.createServer(async(req,res)=>{try{
  if(req.url==='/supported')return respond(res,200,{kinds:[{x402Version:2,scheme:'exact',network:NETWORK}],extensions:[],signers:{[NETWORK]:[WALLET]}});
  const b=await read(req);if(req.url==='/verify'){const result=await sdk.verify(b.paymentPayload,b.paymentRequirements);log(c.dir+'/sdk.jsonl',{event:'verify',purchaseId:active.id,configuration:c.configuration,result});return respond(res,200,result);}
  if(req.url!=='/settle')return respond(res,404,{error:'unknown route'});
  if(!c.broadcastUrl)return respond(res,403,{error:'study_transactions_not_authorized'});
  const result=await sdk.settle(b.paymentPayload,b.paymentRequirements);log(c.dir+'/sdk.jsonl',{event:'settle',purchaseId:active.id,configuration:c.configuration,result});
  if(!triggered&&active.fault==='settlement_response_loss'&&result.success){triggered=true;log(c.dir+'/faults.jsonl',{event:'settlement_response_socket_destroyed',purchaseId:active.id,hash:result.transaction});req.socket.destroy();return;}
  if(active.fault==='facilitator_restart'&&result.errorReason==='settlement_pending'){log(c.dir+'/faults.jsonl',{event:'facilitator_exit_after_pending',purchaseId:active.id,hash:result.transaction,pid:process.pid});res.writeHead(200,{'content-type':'application/json'});return res.end(JSON.stringify(result),()=>process.kill(process.pid,'SIGKILL'));}
  respond(res,200,result);
 }catch(e){respond(res,500,{error:e.code||e.name});}});
 server.listen(c.port||0,'127.0.0.1',()=>process.send({port:server.address().port,receiptPort:receiptProxy.address().port,pid:process.pid}));
});
