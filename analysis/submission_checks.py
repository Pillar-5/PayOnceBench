"""Condition-level purchase outcomes and a paired signature-error sensitivity."""
from pathlib import Path
import argparse,collections,csv,hashlib,json
import openpyxl

ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--out',type=Path,default=ROOT/'results/submission_checks')
a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
manifest={x['path']:x['sha256'] for x in json.loads((ROOT/'FILE-MANIFEST.json').read_text(encoding='utf-8'))}
inputs={}
def load(name):
    b=(ROOT/name).read_bytes();h=hashlib.sha256(b).hexdigest();assert h==manifest[name],name
    inputs[name]=h;return list(csv.DictReader(b.decode('utf-8').splitlines()))
conditions=load('results/recovery/tables/main_conditions.csv')
paid=load('results/instrumented/paid_episodes.csv')
order=[('normal','Normal'),('receipt_transport_loss','Receipt connection lost'),('settlement_response_loss','Settlement reply lost'),('api_crash_after_settlement','Service exits after payment'),('delivery_response_loss','Buyer reply lost'),('facilitator_restart','Payment server restarts'),('concurrent_same','Concurrent, same authorization'),('concurrent_distinct','Concurrent, distinct authorizations')]
condition_rows=[]
for condition,label in order:
    row={'condition':condition,'description':label,'assigned_per_cell':60}
    for controller,suffix in [('deterministic','Fixed'),('AI','AI')]:
        for cfg in ['B0','B1','B2']:
            r=next(x for x in conditions if (x['condition'],x['configuration'],x['controller'])==(condition,cfg,controller))
            assert int(r['n'])==60;row[cfg+'_'+suffix]=int(r['buyerSuccess_n'])
    condition_rows.append(row)
assert sum(x['B0_Fixed'] for x in condition_rows)==177
assert sum(x['B1_Fixed'] for x in condition_rows)==234
assert sum(x['B2_Fixed'] for x in condition_rows)==480
assert sum(x['B2_AI'] for x in condition_rows)==456

# The exclusion is determined by retained response bytes, not an imputed cause.
client_name='data/instrumented/client.jsonl';b=(ROOT/client_name).read_bytes();h=hashlib.sha256(b).hexdigest();assert h==manifest[client_name];inputs[client_name]=h
baseline=[r for r in paid if r['cohort']=='baseline' and r['controller']=='deterministic']
by_id={r['id']:r for r in baseline};error_records=collections.defaultdict(list)
for line in b.decode('utf-8').splitlines():
    x=json.loads(line)
    if x.get('purchaseId') not in by_id or x.get('event')!='response' or x.get('httpStatus')!=402:continue
    try:body=json.loads(x['body'])
    except (ValueError,KeyError,TypeError):continue
    if body.get('error')=='invalid_exact_evm_failed_to_verify_signature':error_records[x['purchaseId']].append(hashlib.sha256(x['body'].encode()).hexdigest())
assert len(error_records)==1
error_id=next(iter(error_records));failed=by_id[error_id]
assert failed['configuration']=='B3' and failed['buyer_success']=='False' and failed['payments']=='0' and failed['validResponses']=='0'
pair_fields=('assetId','condition','blockIndex')
key=lambda r:tuple(r[k] for k in pair_fields)
excluded_key=key(failed);pairs=collections.defaultdict(dict)
for r in baseline:pairs[key(r)][r['configuration']]=r
assert len(pairs)==80 and all(set(r)=={'B2','B3'} for r in pairs.values())
assert all(x['B2']['pairSeedKey']==x['B3']['pairSeedKey'] for x in pairs.values())
sensitivity=[]
for scenario,selected in [('all_assigned',list(pairs.values())),('paired_signature_error_exclusion',[v for k,v in pairs.items() if k!=excluded_key])]:
    ok=lambda r:r['buyer_success']=='True'
    sensitivity.append(dict(scenario=scenario,controller='deterministic',pairs=len(selected),B2_successes=sum(ok(x['B2']) for x in selected),B3_successes=sum(ok(x['B3']) for x in selected),B2_only_successes=sum(ok(x['B2']) and not ok(x['B3']) for x in selected),B3_only_successes=sum(ok(x['B3']) and not ok(x['B2']) for x in selected)))
assert [(r['pairs'],r['B2_successes'],r['B3_successes']) for r in sensitivity]==[(80,80,79),(79,79,79)]

book=openpyxl.Workbook();book.remove(book.active)
def save(name,rows):
    keys=list(rows[0]);sheet=book.create_sheet(name[:31]);sheet.append(keys)
    with (a.out/(name+'.csv')).open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)
    for r in rows:sheet.append([r[k] for k in keys])
    sheet.freeze_panes='A2';sheet.auto_filter.ref=sheet.dimensions
save('buyer_conditions',condition_rows);save('baseline_signature_sensitivity',sensitivity)
book.save(a.out/'PayOnceBench_Condition_Checks.xlsx')
lines=[r'\begin{table*}[t]\centering\small',r'\caption{One-payment valid-delivery successes by assigned condition in the recovery matrix. Each cell contains 60 assigned purchases across both assets and all three amounts. Fixed follows scripted retry rules; AI uses the local language model. Interrupted and unreached-fault cases remain in their assigned cells.}\label{tab:conditions}',r'\begin{tabular}{lrrrrrr}\toprule',r'&\multicolumn{3}{c}{Fixed}&\multicolumn{3}{c}{AI}\\',r'Condition & B0 & B1 & B2 & B0 & B1 & B2\\\midrule']
for r in condition_rows:lines.append(r['description']+' & '+' & '.join(str(r[c+'_'+k]) for k in ['Fixed','AI'] for c in ['B0','B1','B2'])+r'\\')
lines += [r'\bottomrule\end{tabular}\end{table*}']
(a.out/'buyer_conditions.tex').write_text('\n'.join(lines)+'\n',encoding='utf-8')
report={'status':'PASS','condition_cells':48,'condition_rows':8,'signature_error_case':error_id,'signature_error_response_count':len(error_records[error_id]),'retained_response_body_sha256':sorted(set(error_records[error_id])),'exclusion_pair_fields':dict(zip(pair_fields,excluded_key)),'main_results_unchanged':True,'analysis_role':'Exploratory sensitivity to one retained signature-verification-error pair; full assigned comparison remains primary.','inputs':inputs}
(a.out/'verification.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:report[k] for k in ['status','condition_cells','condition_rows','signature_error_response_count','main_results_unchanged']}))
