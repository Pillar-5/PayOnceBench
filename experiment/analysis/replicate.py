"""Offline follow-up analysis. Original release is never read or modified.
Usage: python analysis/replicate.py --component runs/component-... [--paid runs/...]
All output is regenerated in the nominated output directory. No network or signing.
"""
import argparse, collections, csv, hashlib, importlib.util, json, math, platform, sqlite3
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import openpyxl

HERE=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('independent_witness',HERE/'scripts/witness.py')
witness=importlib.util.module_from_spec(spec);spec.loader.exec_module(witness)
def readlines(p): return [json.loads(x) for x in p.read_text().splitlines() if x] if p.exists() else []
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def wilson(k,n):
    if not n:return (None,None)
    z=1.959963984540054;p=k/n;d=1+z*z/n;c=(p+z*z/(2*n))/d;h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return c-h,c+h
def exact_mcnemar(b,c):
    n=b+c
    return min(1.,2*sum(math.comb(n,i) for i in range(min(b,c)+1))/2**n) if n else 1.
def holm(rows):
    last=0
    for i,r in enumerate(sorted(rows,key=lambda r:r['p_exact'])):
        last=max(last,min(1,(len(rows)-i)*r['p_exact']));r['p_holm']=last
def scalar(x):
    if isinstance(x,(dict,list,tuple)):return json.dumps(x,separators=(',',':'),ensure_ascii=False)
    return x
def table(root,name,rows,book):
    rows=list(rows);keys=list(dict.fromkeys(k for r in rows for k in r));sheet=book.create_sheet(name[:31])
    sheet.append(keys)
    with (root/(name+'.csv')).open('w',newline='',encoding='utf-8') as f:
        out=csv.DictWriter(f,fieldnames=keys);out.writeheader()
        for r in rows:
            v={k:scalar(r.get(k)) for k in keys};out.writerow(v);sheet.append(list(v.values()))
    sheet.freeze_panes='A2';sheet.auto_filter.ref=sheet.dimensions
    for cell in sheet[1]:cell.font=openpyxl.styles.Font(bold=True)
    for col in sheet.columns:sheet.column_dimensions[col[0].column_letter].width=min(48,max(14,len(str(col[0].value))+2))

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--component',type=Path,required=True);ap.add_argument('--paid',type=Path);ap.add_argument('--out',type=Path,default=HERE/'analysis-results');a=ap.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    c=a.component.resolve();assert json.loads((c/'verification.json').read_text())['episodes']==160
    rows=readlines(c/'episodes.jsonl');assert len(rows)==len({x['id'] for x in rows})==160
    con=sqlite3.connect('file:'+str(c/'witness.sqlite')+'?mode=ro',uri=True);all_events=[];checks=0
    for r in rows:
        d=c/r['id'];source=d/'independent.json';assert digest(source)==r['sourceSha256'];expected=witness.profile(json.loads(source.read_text()));assert r['completedOutput']==dict(purchaseId=r['id'],profile=expected)
        events=[json.loads(x[0]) for x in con.execute('SELECT record FROM events WHERE id=? ORDER BY seq',(r['id'],))];all_events+=events
        completions=[x for x in events if x['phase']=='completed'];journal=[x for x in readlines(d/'service.jsonl') if x['event']=='execution']
        assert r['W']==len(completions) and r['S']==len(journal)
        assert all(x['body']==r['completedOutput'] for x in completions)
        assert all(x['resultSha256']==hashlib.sha256(json.dumps(x['body'],separators=(',',':')).encode()).hexdigest() for x in completions)
        kill=con.execute('SELECT phase,pid,utc_ns FROM kills WHERE id=?',(r['id'],)).fetchone();assert bool(kill)==(r['phase']!='normal')
        if kill:assert any(x['pid']==kill[1] and x['code']!=0 for x in r['attempts'])
        checks+=7+bool(kill)
    con.close();book=openpyxl.Workbook();book.remove(book.active)
    table(a.out,'component_episodes',rows,book);table(a.out,'component_witness_events',all_events,book)
    grouped=collections.defaultdict(list)
    for r in rows:grouped[r['configuration'],r['phase']].append(r)
    summary=[]
    for (cfg,phase),rr in sorted(grouped.items()):
        k=sum(x['W']!=x['S'] for x in rr);low,high=wilson(k,len(rr));summary.append(dict(configuration=cfg,phase=phase,n=len(rr),witnessed_completions=sum(x['W'] for x in rr),journal_entries=sum(x['S'] for x in rr),episodes_with_gap=k,gap_fraction=k/len(rr),ci95_low=low,ci95_high=high))
    table(a.out,'component_summary',summary,book)
    fig,ax=plt.subplots(figsize=(9,4));labels=[x['configuration']+' / '+x['phase'] for x in summary];ax.bar(range(len(summary)),[x['episodes_with_gap']/x['n'] for x in summary]);ax.set_xticks(range(len(summary)),labels,rotation=75,ha='right',fontsize=7);ax.set(ylabel='Observed journal/completion gap fraction',ylim=(0,1.05));fig.tight_layout();fig.savefig(a.out/'component_counter.pdf');fig.savefig(a.out/'component_counter.png',dpi=180);plt.close(fig)
    paid_complete=False;paid_n=0;comparisons=[]
    if a.paid:
        p=a.paid.resolve();manifest=json.loads((p/'manifest.json').read_text());paid_complete=manifest['status']=='COLLECTION_COMPLETE_FINALIZED_ANALYSIS_PENDING'
        assert paid_complete,'Final paid analysis requires complete finalized collection'
        outcomes=json.loads((p/'final-outcomes.json').read_text());assert len(outcomes)==1008
        trials={r['id']:r for r in readlines(p/'trials.jsonl')};assert len(trials)==1008
        ev=json.loads((p/'ledger-evidence.json').read_text());assert len(ev)==len({r['hash'] for r in ev});assert all(r['receipt']['transactionHash']==r['hash'] and r['tx']['hash']==r['hash'] for r in ev)
        assert all(int(r['receipt']['status'],16) in (0,1) for r in ev)
        assert json.loads((p/'capital-reconciliation.json').read_text())['allMatched']
        paid_events=[]
        for r in outcomes:
            t=trials[r['id']];ee=t['witness']['events'];paid_events+=ee;r['W']=sum(x['phase']=='completed' for x in ee);r['buyer_success']=r['pendingTransactions']==0 and r['payments']==1 and r['validResponses']>=1;r['witness_success']=r['buyer_success'] and r['W']==1;r['journal_success']=r['buyer_success'] and r['serviceExecutions']==1
            expected=witness.profile(json.loads((p/'independent-source'/('block-'+str(r['height'])+'.json')).read_text()))
            assert all(x['body']==dict(purchaseId=r['id'],profile=expected) for x in ee if x['phase']=='completed')
            assert r['correct']==r['journal_success'];checks+=2
        paid_n=len(outcomes);table(a.out,'paid_episodes',outcomes,book);table(a.out,'paid_witness_events',paid_events,book)
        table(a.out,'transactions',[dict(hash=e['hash'],purchase=e['purchase'],kind=e['kind'],blockHash=e['receipt']['blockHash'],blockNumber=int(e['receipt']['blockNumber'],16),status=int(e['receipt']['status'],16),gasUsed=e['receipt']['gasUsed'],effectiveGasPrice=e['receipt']['effectiveGasPrice'],tx=e['tx'],receipt=e['receipt']) for e in ev],book)
        main=[r for r in outcomes if r['cohort']!='pilot'];arms=collections.defaultdict(list)
        for r in main:arms[r['cohort'],r['configuration'],r['controller']].append(r)
        ss=[]
        for key,rr in sorted(arms.items()):
            for endpoint in ('buyer_success','journal_success','witness_success'):
                k=sum(x[endpoint] for x in rr);lo,hi=wilson(k,len(rr));ss.append(dict(cohort=key[0],configuration=key[1],controller=key[2],endpoint=endpoint,n=len(rr),successes=k,fraction=k/len(rr),ci95_low=lo,ci95_high=hi))
        table(a.out,'paid_summary',ss,book)
        for cohort,variants in [('baseline',('B2','B3')),('stopping',('AI','AI_STOP'))]:
            strata=sorted({r['controller'] if cohort=='baseline' else r['configuration'] for r in main if r['cohort']==cohort})
            for stratum in strata:
                rr=[r for r in main if r['cohort']==cohort and (r['controller'] if cohort=='baseline' else r['configuration'])==stratum]
                paired=collections.defaultdict(dict)
                for r in rr:paired[r['blockIndex'],r['assetId'],r['condition']][r['configuration'] if cohort=='baseline' else r['controller']]=r
                assert all(set(x)==set(variants) for x in paired.values())
                for endpoint in ('buyer_success','journal_success','witness_success'):
                    differences=[int(x[variants[1]][endpoint])-int(x[variants[0]][endpoint]) for x in paired.values()];b=differences.count(1);d=differences.count(-1)
                    blockdiff=[np.mean([int(x[variants[1]][endpoint])-int(x[variants[0]][endpoint]) for k,x in paired.items() if k[0]==block]) for block in range(5)]
                    rng=np.random.default_rng(20261211);boots=np.mean(rng.choice(blockdiff,(20000,5),replace=True),axis=1);lo,hi=np.quantile(boots,[.025,.975])
                    comparisons.append(dict(cohort=cohort,stratum=stratum,endpoint=endpoint,pairs=len(paired),variant0=variants[0],variant1=variants[1],difference=float(np.mean(differences)),improved=b,worsened=d,p_exact=exact_mcnemar(b,d),block_bootstrap95_low=float(lo),block_bootstrap95_high=float(hi),blocks=5))
        holm(comparisons);table(a.out,'paired_contrasts',comparisons,book)
    book.save(a.out/'PayOnceBench_Followup_Data.xlsx')
    provenance={'component_directory':c.name,'component_episodes':len(rows),'component_input_sha256':digest(c/'episodes.jsonl'),'checks':checks,'paid_collection_complete':paid_complete,'paid_episodes':paid_n,'original_release_modified':False,'python':platform.python_version(),'numpy':np.__version__,'matplotlib':matplotlib.__version__,'openpyxl':openpyxl.__version__,'analysis_sha256':digest(Path(__file__))}
    (a.out/'verification.json').write_text(json.dumps(provenance,indent=2));(a.out/'SHA256.json').write_text(json.dumps({x.name:digest(x) for x in sorted(a.out.iterdir()) if x.is_file() and x.name!='SHA256.json'},indent=2));print(json.dumps(provenance))
if __name__=='__main__':main()
