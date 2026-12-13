"""Reproduce observed-data tables, figures and Excel from public inputs."""
from pathlib import Path
import csv,json,os,subprocess,sys
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'reproduced'
OUT.mkdir(exist_ok=True)
os.environ.setdefault('MPLCONFIGDIR',str(OUT/'.mplconfig'))
def run(*args):subprocess.run([sys.executable,*map(str,args)],cwd=ROOT,check=True)
run(ROOT/'analysis/recovery.py','--output',OUT/'recovery')
run(ROOT/'analysis/instrumented.py','--component',ROOT/'data/component','--paid',ROOT/'data/instrumented','--out',OUT/'instrumented')
run(ROOT/'analysis/verify_capital.py',ROOT/'data/instrumented',OUT/'capital-verification.json')
run(ROOT/'analysis/verify_deliveries.py')
os.environ['PAYONCE_RESULTS_ROOT']=str(OUT)
run(ROOT/'analysis/paired_work.py')
run(ROOT/'analysis/inventory.py')
comparisons=[]
for section,subdir in [('recovery','tables'),('instrumented',''),('inventory','')]:
    expected=ROOT/'results'/section/subdir;actual=OUT/section/subdir
    for p in sorted(expected.glob('*.csv')):
        assert p.read_bytes()==(actual/p.name).read_bytes(),p.name
        comparisons.append(str(p.relative_to(ROOT)))
import openpyxl
name='PayOnceBench_Followup_Data.xlsx'
a=openpyxl.load_workbook(ROOT/'results/instrumented'/name,read_only=True)
b=openpyxl.load_workbook(OUT/'instrumented'/name,read_only=True)
assert a.sheetnames==b.sheetnames
cells=0
for sheet in a.sheetnames:
    assert a[sheet].max_row==b[sheet].max_row and a[sheet].max_column==b[sheet].max_column
    for x,y in zip(a[sheet].iter_rows(values_only=True),b[sheet].iter_rows(values_only=True)):
        assert x==y,sheet;cells+=len(x)
a.close();b.close()
report={'status':'PASS','identical_principal_csv_tables':len(comparisons),'identical_excel_cells':cells,'tables':comparisons}
(OUT/'reproduction-verification.json').write_text(json.dumps(report,indent=2))
print(json.dumps({k:v for k,v in report.items() if k!='tables'}))

run(ROOT/'analysis/submission_checks.py','--out',OUT/'submission_checks')
run(ROOT/'scripts/verify_reproduction.py','--output',OUT)
