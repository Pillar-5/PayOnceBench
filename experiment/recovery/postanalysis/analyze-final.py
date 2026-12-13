"""Reproduce final analysis using actual later receipts, preserving original provisional observations."""
import pathlib,argparse,json,hashlib,shutil,subprocess,sys,tempfile
p=argparse.ArgumentParser();p.add_argument('run');a=p.parse_args();run=pathlib.Path(a.run).resolve();project=pathlib.Path(__file__).resolve().parents[1];work=project.parent.parent/'work/payoncebench-live';work.mkdir(parents=True,exist_ok=True)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
mapping=[]
with tempfile.TemporaryDirectory(prefix='final-analysis-view-',dir=work) as temp:
    view=pathlib.Path(temp)
    for name in ['trials.jsonl','client.jsonl','service.jsonl','decisions.jsonl','faults.jsonl','inference.jsonl','finality.json','approved-plan.json']:
        source=run/name
        if source.exists():shutil.copy2(source,view/name);mapping.append({'analysisInput':name,'retainedSource':name,'sha256':sha(source)})
    for name in ['public-source','independent-source']:
        (view/name).mkdir()
        for source in (run/name).glob('*.json'):shutil.copy2(source,view/name/source.name);mapping.append({'analysisInput':name+'/'+source.name,'retainedSource':name+'/'+source.name,'sha256':sha(source)})
    (view/'chain-observations').mkdir()
    for source in (run/'chain-final-observations').glob('*.json'):shutil.copy2(source,view/'chain-observations'/source.name);mapping.append({'analysisInput':'chain-observations/'+source.name,'retainedSource':'chain-final-observations/'+source.name,'sha256':sha(source)})
    subprocess.run([sys.executable,str(project/'analysis/analyze.py'),str(view)],check=True)
    target=run/'final-analysis';target.mkdir(exist_ok=True)
    for source in (view/'analysis').glob('*'):shutil.copy2(source,target/source.name)
    (target/'input-provenance.json').write_text(json.dumps({'description':'Final analysis selects separately captured finalized follow-up observations; original provisional files remain unchanged.','mapping':mapping,'analysisProgramSha256':sha(project/'analysis/analyze.py'),'wrapperSha256':sha(pathlib.Path(__file__))},indent=2))
print('Final follow-up analysis reproduced from retained sources; check validation.json before any final-release claim.')
