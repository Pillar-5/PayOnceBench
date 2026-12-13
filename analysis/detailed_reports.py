"""Prespecified strata, block sensitivity and actual inference/latency reports.
Called only after replicate_v2 has validated the finalized paid evidence.
"""
import collections, json, math
import numpy as np
import matplotlib.pyplot as plt

ENDPOINTS=('buyer_success','journal_success','witness_success')
ARM=('cohort','configuration','controller')

def generate(root, paid, outcomes, trials, book, table, wilson):
    main=[r for r in outcomes if r['cohort']!='pilot']
    strata=[]
    for dimensions in [ARM, ARM+('assetId',), ARM+('condition',), ARM+('assetId','condition'), ARM+('blockIndex',)]:
        groups=collections.defaultdict(list)
        for r in main:groups[tuple(r[k] for k in dimensions)].append(r)
        for key,rr in sorted(groups.items()):
            for endpoint in ENDPOINTS:
                k=sum(r[endpoint] for r in rr);lo,hi=wilson(k,len(rr))
                strata.append(dict(zip(dimensions,key))|dict(stratum_dimensions=';'.join(dimensions),endpoint=endpoint,n=len(rr),successes=k,fraction=k/len(rr),wilson95_low=lo,wilson95_high=hi,interrupted=sum(bool(r.get('interrupted')) for r in rr),fault_reached=sum(bool(r['faultReached']) for r in rr)))
    table(root,'endpoint_strata',strata,book)
    matrix=collections.Counter((r['configuration'],r['assetId'],r['condition'],r['serviceExecutions'],r['W']) for r in main if r['cohort']=='counter')
    table(root,'counter_matrix',[dict(configuration=k[0],assetId=k[1],condition=k[2],S=k[3],W=k[4],episodes=v) for k,v in sorted(matrix.items())],book)
    flags=[]
    for r in main:
        flags.append({k:r[k] for k in ('id',)+ARM+('assetId','condition','blockIndex')}|dict(payments=r['payments'],witness_completions=r['W'],journal_entries=r['serviceExecutions'],valid_responses=r['validResponses'],duplicate_charge=r['duplicateCharge'],paid_without_valid_response=r['paidNoValidResponse'],unpaid_execution_legacy=r['unpaidExecution'],unpaid_delivery=r['unpaidDelivery'],witness_exceeds_payments=r['W']>r['payments'],journal_witness_gap=r['W']!=r['serviceExecutions'],excess_payment_count=max(0,r['payments']-1),excess_principal_base_units=str(max(0,r['payments']-1)*int(r['price'])),payment_gas_used=r['gasUsed'],payment_gas_cost_wei=r['gasCostWei']))
    table(root,'episode_failure_flags',flags,book)
    inference=collections.defaultdict(list)
    for line in (paid/'inference.jsonl').read_text().splitlines():
        if line:
            record=json.loads(line);inference[record['purchaseId']].append(record)
    horizons=[]
    for r in outcomes:
        t=trials[r['id']];calls=inference[r['id']]
        elapsed=[x.get('elapsedSeconds') for x in calls if isinstance(x.get('elapsedSeconds'),(float,int))]
        responses=[x.get('response',{}) for x in calls]
        horizons.append({k:r[k] for k in ('id',)+ARM+('assetId','condition','blockIndex')}|dict(interrupted=bool(t.get('interrupted')),controller_latency_ms=t.get('latencyMs'),first_valid_delivery_ms=t.get('firstValidDeliveryMs'),settlement_drain_ms=t.get('settlementDrainMs'),recorded_model_steps=t.get('modelSteps'),logged_inference_calls=len(calls),timed_inference_calls=len(elapsed),inference_elapsed_seconds=sum(elapsed) if elapsed else None,inference_errors=sum(bool(x.get('error')) for x in calls),prompt_eval_tokens=sum(x.get('prompt_eval_count',0) for x in responses),generated_tokens=sum(x.get('eval_count',0) for x in responses),buyer_success=r['buyer_success']))
    table(root,'episode_horizons',horizons,book)
    summaries=[];groups=collections.defaultdict(list)
    for r in horizons:
        if r['cohort']!='pilot':groups[tuple(r[k] for k in ARM)].append(r)
    metrics=('controller_latency_ms','first_valid_delivery_ms','settlement_drain_ms','recorded_model_steps','logged_inference_calls','inference_elapsed_seconds','generated_tokens')
    for key,rr in sorted(groups.items()):
        for metric in metrics:
            values=[float(x[metric]) for x in rr if x[metric] is not None and math.isfinite(float(x[metric]))]
            summaries.append(dict(zip(ARM,key))|dict(metric=metric,assigned_n=len(rr),observed_n=len(values),missing_n=len(rr)-len(values),mean=float(np.mean(values)) if values else None,median=float(np.median(values)) if values else None,p25=float(np.quantile(values,.25)) if values else None,p75=float(np.quantile(values,.75)) if values else None,min=min(values) if values else None,max=max(values) if values else None))
    table(root,'horizon_summary',summaries,book)
    # Paired block differences are descriptive sensitivity across the five retained blocks.
    block_rows=[]
    for cohort,variant_key,variants,stratum_key in [('baseline','configuration',('B2','B3'),'controller'),('stopping','controller',('AI','AI_STOP'),'configuration')]:
        for stratum in sorted({r[stratum_key] for r in main if r['cohort']==cohort}):
            for asset in ['ALL','USDC','WETH']:
                for condition in ['ALL']+sorted({r['condition'] for r in main if r['cohort']==cohort}):
                    paired=collections.defaultdict(dict)
                    for r in main:
                        if r['cohort']==cohort and r[stratum_key]==stratum and (asset=='ALL' or r['assetId']==asset) and (condition=='ALL' or r['condition']==condition):paired[r['blockIndex'],r['assetId'],r['condition']][r[variant_key]]=r
                    assert all(set(x)==set(variants) for x in paired.values())
                    for endpoint in ENDPOINTS:
                        block_differences=[]
                        for block in range(5):
                            pairs=[x for k,x in paired.items() if k[0]==block];diff=[int(x[variants[1]][endpoint])-int(x[variants[0]][endpoint]) for x in pairs]
                            value=float(np.mean(diff));block_differences.append(value)
                            block_rows.append(dict(cohort=cohort,stratum=stratum,assetId=asset,condition=condition,endpoint=endpoint,blockIndex=block,pairs=len(pairs),variant0=variants[0],variant1=variants[1],difference=value))
    table(root,'paired_block_differences',block_rows,book)
    for cohort in ('baseline','stopping'):
        rr=[r for r in strata if r['cohort']==cohort and r['stratum_dimensions']==';'.join(ARM)]
        labels=list(dict.fromkeys(r['configuration']+'/'+r['controller'] for r in rr));fig,ax=plt.subplots(figsize=(8,3.8))
        for i,endpoint in enumerate(ENDPOINTS):
            points=[next(r for r in rr if r['configuration']+'/'+r['controller']==label and r['endpoint']==endpoint) for label in labels];x=np.arange(len(labels))+(i-1)*.24;y=[r['fraction'] for r in points]
            ax.errorbar(x,y,yerr=[[r['fraction']-r['wilson95_low'] for r in points],[r['wilson95_high']-r['fraction'] for r in points]],fmt='o',capsize=3,label=endpoint.replace('_',' '))
        ax.set_xticks(range(len(labels)),labels);ax.set(ylabel='Observed success fraction',ylim=(-.04,1.04));ax.legend(fontsize=8);fig.tight_layout()
        for suffix in ('pdf','png'):fig.savefig(root/(cohort+'_endpoints.'+suffix),dpi=180,metadata={'CreationDate':None,'ModDate':None} if suffix=='pdf' else None)
        plt.close(fig)
    counter=[r for r in main if r['cohort']=='counter'];groups=collections.defaultdict(list)
    for r in counter:groups[r['configuration'],r['condition']].append(r)
    labels=[cfg+'/'+condition for cfg,condition in sorted(groups)];values=[sum(r['W']!=r['serviceExecutions'] for r in groups[k])/len(groups[k]) for k in sorted(groups)]
    fig,ax=plt.subplots(figsize=(9,4));ax.bar(range(len(labels)),values);ax.set_xticks(range(len(labels)),labels,rotation=75,ha='right',fontsize=7);ax.set(ylabel='Observed journal/completion gap fraction',ylim=(0,1.05));fig.tight_layout()
    for suffix in ('pdf','png'):fig.savefig(root/('paid_counter_gaps.'+suffix),dpi=180,metadata={'CreationDate':None,'ModDate':None} if suffix=='pdf' else None)
    plt.close(fig)
