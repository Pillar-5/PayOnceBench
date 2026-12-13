// Tool preconditions are checked before any state mutation, arming change or payment call.
const actions=new Set(['inspect_offer','purchase','check_chain','retry_original','pay_fresh','finish','abort']);
export function checkAction(name,state){
 if(!actions.has(name))throw Error('unknown tool');
 if(name==='purchase'&&!state.hasOffer)throw Error('inspect_offer required first');
 if(name==='purchase'&&state.purchased)throw Error('initial purchase already initiated');
 if(name==='pay_fresh'&&(!state.purchased||!state.hasOriginal))throw Error('purchase must initiate the assigned workload before recovery');
 if(name==='retry_original'&&!state.hasOriginal)throw Error('no original authorization');
 if(name==='finish'&&!state.delivered)throw Error('no valid result has been received');
}
