"""Instrumented payment, service witness and controller analysis."""
import argparse, collections, csv, hashlib, importlib.util, json, math, platform, sqlite3
from evidence_oracle import check_payment
from interruption_metadata import resolved_lower_nonce_cause
from detailed_reports import generate as generate_detailed_reports
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import openpyxl

ANALYSIS_ROOT=Path(__file__).resolve().parent
HERE=ANALYSIS_ROOT.parent/'experiment'
spec=importlib.util.spec_from_file_location('independent_witness',HERE/'scripts/witness.py')
witness=importlib.util.module_from_spec(spec);spec.loader.exec_module(witness)
def readlines(p): return [json.loads(x) for x in p.read_text().splitlines() if x] if p.exists() else []
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def wilson(k,n):
    if not n:return (None,None)
    z=1.959963984540054;p=k/n;d=1+z*z/n;c=(p+z*z/(2*n))/d;h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return (0. if k==0 else max(0.,c-h)),(1. if k==n else min(1.,c+h))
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
    ap=argparse.ArgumentParser();ap.add_argument('--component',type=Path,required=True);ap.add_argument('--paid',type=Path);ap.add_argument('--out',type=Path,default=ANALYSIS_ROOT/'results');a=ap.parse_args();a.out.mkdir(parents=True,exist_ok=True)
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
    fig,ax=plt.subplots(figsize=(9,4));labels=[x['configuration']+' / '+x['phase'] for x in summary];ax.bar(range(len(summary)),[x['episodes_with_gap']/x['n'] for x in summary]);ax.set_xticks(range(len(summary)),labels,rotation=75,ha='right',fontsize=7);ax.set(ylabel='Observed journal/completion gap fraction',ylim=(0,1.05));fig.tight_layout();fig.savefig(a.out/'component_counter.pdf',metadata={'CreationDate':None,'ModDate':None});fig.savefig(a.out/'component_counter.png',dpi=180);plt.close(fig)
    paid_complete=False;paid_n=0;comparisons=[]
    if a.paid:
        p=a.paid.resolve();manifest=json.loads((p/'manifest.json').read_text());paid_complete=manifest['status']=='COLLECTION_COMPLETE_FINALIZED_ANALYSIS_PENDING'
        assert paid_complete,'Final paid analysis requires complete finalized collection'
        outcomes=json.loads((p/'final-outcomes.json').read_text());assert len(outcomes)==1008
        trials={r['id']:r for r in readlines(p/'trials.jsonl')};assert len(trials)==1008
        ev=json.loads((p/'ledger-evidence.json').read_text());assert len(ev)==len({r['hash'] for r in ev});assert all(r['receipt']['transactionHash']==r['hash'] and r['tx']['hash']==r['hash'] for r in ev)
        assert all(int(r['receipt']['status'],16) in (0,1) for r in ev)
        assert json.loads((p/'capital-reconciliation.json').read_text())['allMatched']
        expected_tasks={r['id']:r for r in json.loads((p/'approved-plan.json').read_text())['taskSpecs']}
        assert set(trials)==set(expected_tasks)=={r['id'] for r in outcomes}
        finality=json.loads((p/'finality.json').read_text());assert finality['allFinalized'] and finality['transactionCount']==len(ev)
        auth={r['authorizationKey']:r['payload'] for r in readlines(p/'authorizations.jsonl')}
        decoded=collections.defaultdict(list)
        for e in ev:
            assert int(e['receipt']['blockNumber'],16)<=int(finality['finalizedBlock']['number'],16)
            if e['kind'].startswith('payment:'):
                success=check_payment(e,auth[e['kind'][8:]],expected_tasks[e['purchase']],json.loads((p/'approved-plan.json').read_text()))
                decoded[e['purchase']].append((success,e['receipt']))
        wdb=sqlite3.connect('file:'+str(p/'witness.sqlite')+'?mode=ro',uri=True)
        durable_events=collections.defaultdict(list)
        for identity,record in wdb.execute('SELECT id,record FROM events ORDER BY seq'):durable_events[identity].append(json.loads(record))
        durable_kills={identity:phase for identity,phase in wdb.execute('SELECT id,phase FROM kills')};wdb.close()
        interruption_inputs=[readlines(p/name) for name in ['decisions.jsonl','fatal.jsonl','broker-rejections.jsonl','operational-resume-context.jsonl']]
        paid_events=[]
        for r in outcomes:
            t=trials[r['id']];ee=durable_events[r['id']]
            if t.get('witness'):assert t['witness']['events']==ee
            r['witness_snapshot_source']='embedded_and_durable_match' if t.get('witness') else 'durable_database_only'
            assert r['pendingTransactions']==0,'Final oracle retains unresolved observations; investigate before release'
            r['validationLegacy']=r.get('validation');r['validation']='retained_finalized_receipt_evidence'
            assert r['payments']==sum(x[0] for x in decoded[r['id']])
            assert r['revertedTransactions']==sum(not x[0] for x in decoded[r['id']])
            assert int(r['gasUsed'])==sum(int(x[1]['gasUsed'],16) for x in decoded[r['id']])
            assert int(r['gasCostWei'])==sum(int(x[1]['gasUsed'],16)*int(x[1]['effectiveGasPrice'],16) for x in decoded[r['id']])
            phases={'crash_completed':'completed','crash_result_stage':'result_stage','crash_journal':'journal','api_crash_after_settlement':'settlement_completed'}
            r['faultReachedLegacy']=r['faultReached']
            if r['condition'] in phases:r['faultReached']=durable_kills.get(r['id'])==phases[r['condition']]
            interruption=resolved_lower_nonce_cause(t,*interruption_inputs)
            if interruption:
                proof=p/'operational-reconciliations'/interruption['proofFile'];assert digest(proof)==interruption['proofSha256']
                recovered=json.loads(proof.read_text());assert recovered['safeToResumeSameScope'] and recovered['allKnownSignedHashesCanonicallyMined'] and recovered['expectedNextNonce']==interruption['expectedNonce']
                r['interruptionReasonLegacy']=r.get('interruptionReason');r['interruptionReason']=interruption['cause'];r['interruptionCauseDerived']=interruption['cause'];r['interruptionEvidence']=interruption
            paid_events+=ee;r['W']=sum(x['phase']=='completed' for x in ee);r['buyer_success']=r['pendingTransactions']==0 and r['payments']==1 and r['validResponses']>=1;r['witness_success']=r['buyer_success'] and r['W']==1;r['journal_success']=r['buyer_success'] and r['serviceExecutions']==1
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
                    comparisons.append(dict(cohort=cohort,stratum=stratum,endpoint=endpoint,pairs=len(paired),variant0=variants[0],variant1=variants[1],difference=float(np.mean(differences)),improved=b,worsened=d,p_exact=exact_mcnemar(b,d),block_difference_min=min(blockdiff),block_difference_max=max(blockdiff),blocks=5,diagnostic_family=cohort+':'+endpoint))
        for family in sorted({r['diagnostic_family'] for r in comparisons}):
            members=[r for r in comparisons if r['diagnostic_family']==family];holm(members)
            for r in members:r['family_tests']=len(members)
        table(a.out,'paired_contrasts',comparisons,book)
        generate_detailed_reports(a.out,p,outcomes,trials,book,table,wilson)
    book.save(a.out/'PayOnceBench_Followup_Data.xlsx')
    provenance={'component_directory':c.name,'component_episodes':len(rows),'component_input_sha256':digest(c/'episodes.jsonl'),'checks':checks,'paid_collection_complete':paid_complete,'paid_episodes':paid_n,'original_release_modified':False,'python':platform.python_version(),'numpy':np.__version__,'matplotlib':matplotlib.__version__,'openpyxl':openpyxl.__version__,'analysis_sha256':digest(Path(__file__)),'detailed_reports_sha256':digest(ANALYSIS_ROOT/'detailed_reports.py'),'interruption_metadata_sha256':digest(ANALYSIS_ROOT/'interruption_metadata.py'),'evidence_oracle_sha256':digest(ANALYSIS_ROOT/'evidence_oracle.py'),'frozen_analysis_sha256':digest(HERE/'analysis/replicate.py')}
    (a.out/'verification.json').write_text(json.dumps(provenance,indent=2));(a.out/'SHA256.json').write_text(json.dumps({x.name:digest(x) for x in sorted(a.out.iterdir()) if x.is_file() and x.name!='SHA256.json'},indent=2));print(json.dumps(provenance))
if __name__=='__main__':main()
