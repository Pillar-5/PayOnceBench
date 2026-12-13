import {ASSETS} from './common.mjs';
export const CONDITIONS=['normal','receipt_transport_loss','settlement_response_loss','api_crash_after_settlement','delivery_response_loss','facilitator_restart','concurrent_same','concurrent_distinct'];
export function schedule(cohort,blockIndex=0){
 const tasks=[];
 for(const asset of Object.values(ASSETS))for(const configuration of ['B0','B1','B2'])for(const controller of ['AI','deterministic']){
  if(cohort==='stress'){
   for(const concurrency of [8,16,32])tasks.push({id:`live_stress_${blockIndex}_${asset.id}_${configuration}_${controller}_${concurrency}`,cohort,blockIndex,assetId:asset.id,configuration,controller,condition:'concurrent_distinct',price:asset.prices[0],rep:blockIndex,concurrency,maxAuthorizations:concurrency+1,maxBroadcasts:concurrency+4});
  }else for(const condition of CONDITIONS)for(const price of cohort==='pilot'?[asset.defaultPrice]:asset.prices)for(let rep=0;rep<(cohort==='pilot'?1:2);rep++)tasks.push({id:`live_${cohort}_${blockIndex}_${asset.id}_${configuration}_${controller}_${condition}_${price}_${rep}`,cohort,blockIndex,assetId:asset.id,configuration,controller,condition,price,rep,concurrency:condition.startsWith('concurrent_')?4:1,maxAuthorizations:5,maxBroadcasts:8});
 }
 let seed=20261129+blockIndex+(cohort==='pilot'?100:cohort==='stress'?200:0);const initialSeed=seed;
 for(let i=tasks.length-1;i>0;i--){seed=(Math.imul(seed,1664525)+1013904223)>>>0;const j=Math.floor(seed/4294967296*(i+1));[tasks[i],tasks[j]]=[tasks[j],tasks[i]];}
 return {seed:initialSeed,tasks};
}
export function allTasks(){return [...schedule('pilot').tasks,...Array.from({length:5},(_,i)=>schedule('main',i).tasks).flat(),...Array.from({length:5},(_,i)=>schedule('stress',i).tasks).flat()];}
