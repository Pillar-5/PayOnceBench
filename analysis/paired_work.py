"""Observed paired controller-work/horizon changes, with explicit missingness."""
from pathlib import Path
import collections,csv,json,statistics,os
RESULTS=Path(os.environ.get('PAYONCE_RESULTS_ROOT',Path(__file__).resolve().parent.parent/'results'));BASE=RESULTS/'inventory';BASE.mkdir(parents=True,exist_ok=True)
rows=list(csv.DictReader((RESULTS/'instrumented/episode_horizons.csv').open()))
results=[]
for cohort,variant_key,variants,stratum_key in [('baseline','configuration',('B2','B3'),'controller'),('stopping','controller',('AI','AI_STOP'),'configuration')]:
    for stratum in sorted({r[stratum_key] for r in rows if r['cohort']==cohort}):
        rr=[r for r in rows if r['cohort']==cohort and r[stratum_key]==stratum]
        for asset in ['ALL','USDC','WETH']:
            for condition in ['ALL']+sorted({r['condition'] for r in rr}):
                paired=collections.defaultdict(dict)
                for r in rr:
                    if (asset=='ALL' or r['assetId']==asset) and (condition=='ALL' or r['condition']==condition):paired[r['blockIndex'],r['assetId'],r['condition']][r[variant_key]]=r
                assert all(set(p)==set(variants) for p in paired.values())
                for metric in ['logged_inference_calls','inference_elapsed_seconds','controller_latency_ms','first_valid_delivery_ms','settlement_drain_ms']:
                    observed=[];blockdiff=collections.defaultdict(list)
                    for key,p in paired.items():
                        a,b=p[variants[0]][metric],p[variants[1]][metric]
                        if a!='' and b!='':
                            delta=float(b)-float(a);observed.append(delta);blockdiff[key[0]].append(delta)
                    means=[statistics.mean(x) for x in blockdiff.values()]
                    results.append(dict(cohort=cohort,stratum=stratum,asset=asset,condition=condition,metric=metric,variant0=variants[0],variant1=variants[1],assigned_pairs=len(paired),observed_pairs=len(observed),missing_pairs=len(paired)-len(observed),mean_paired_difference=statistics.mean(observed) if observed else None,median_paired_difference=statistics.median(observed) if observed else None,block_mean_difference_min=min(means) if means else None,block_mean_difference_max=max(means) if means else None))
with (BASE/'paired_work_and_horizons.csv').open('w',newline='',encoding='utf-8') as f:
    w=csv.DictWriter(f,fieldnames=list(results[0]));w.writeheader();w.writerows(results)
(BASE/'paired-work-verification.json').write_text(json.dumps({'status':'PASS','paired_summaries':len(results),'comparison':'variant1 minus variant0; observed complete pairs only; missing pairs retained','inferential_pvalues_added':False},indent=2))
print(json.dumps({'status':'PASS','paired_summaries':len(results)}))
