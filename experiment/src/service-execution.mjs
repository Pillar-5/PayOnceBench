// Shared real business computation; the old result -> persistence -> journal order is retained.
import {randomUUID} from 'node:crypto';import {loadPublicProfile} from './profile.mjs';import {log,sha} from './common.mjs';
export async function stage(c,id,phase,extra={}){
 if(!c.witnessUrl)return;
 const response=await fetch(c.witnessUrl+'/event',{method:'POST',headers:{'content-type':'application/json',authorization:'Bearer '+c.witnessToken},body:JSON.stringify({id,pid:process.pid,phase,configuration:c.configuration,...extra})});
 if(!response.ok)throw Error('WITNESS_INTEGRITY_STOP');await response.json();
}
export async function executeProfile(c,id,height,db,p){
 let result=db?.prepare('SELECT result FROM intents WHERE id=?').get(id)?.result;
 if(result)return {result,cached:true};
 const executionId=randomUUID(),start=performance.now();await stage(c,id,'start',{executionId});
 const data=await loadPublicProfile(p,height,c.dir+'/public-source'),body={purchaseId:id,profile:data.profile};result=JSON.stringify(body);
 await stage(c,id,'completed',{executionId,body,resultSha256:sha(result)});
 if(db)db.prepare('UPDATE intents SET result=? WHERE id=?').run(result,id);
 await stage(c,id,'result_stage',{executionId,persistent:!!db,resultSha256:sha(result)});
 log(c.dir+'/service.jsonl',{event:'execution',purchaseId:id,executionId,pid:process.pid,configuration:c.configuration,asset:c.assetId,price:c.priceWei,profileBlockHash:data.profile.blockHash,sourceSha256:data.sourceSha256,sourceMode:data.sourceMode,resultSha256:sha(result),body,computeMs:performance.now()-start});
 await stage(c,id,'journal',{executionId,resultSha256:sha(result)});
 return {result,cached:false};
}
