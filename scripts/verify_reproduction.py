"""Compare all reference CSV tables and derived Excel cells with a repeated run."""
from pathlib import Path
import argparse,json,openpyxl

ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--output',type=Path,default=ROOT/'reproduced')
a=p.parse_args();reference=ROOT/'results';tables=[];workbooks=[];cells=0
for expected in sorted(reference.rglob('*.csv')):
    relative=expected.relative_to(reference);actual=a.output/relative
    assert expected.read_bytes()==actual.read_bytes(),str(relative)
    tables.append(relative.as_posix())
for expected in sorted(reference.rglob('*.xlsx')):
    relative=expected.relative_to(reference);actual=a.output/relative
    x=openpyxl.load_workbook(expected,read_only=True)
    y=openpyxl.load_workbook(actual,read_only=True)
    assert x.sheetnames==y.sheetnames,str(relative)
    for name in x.sheetnames:
        u,v=x[name],y[name]
        assert u.max_row==v.max_row and u.max_column==v.max_column,(str(relative),name)
        for first,second in zip(u.iter_rows(values_only=True),v.iter_rows(values_only=True)):
            assert first==second,(str(relative),name)
            cells+=len(first)
    x.close();y.close();workbooks.append(relative.as_posix())
report={'status':'PASS','identical_csv_tables':len(tables),'identical_derived_excel_workbooks':len(workbooks),'identical_excel_cells':cells,'tables':tables,'workbooks':workbooks}
(a.output/'all-table-verification.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k not in ['tables','workbooks']}))
