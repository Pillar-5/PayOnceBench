"""Download exact publisher GGUF revision; verify LFS size and SHA256. No model code executed."""
import pathlib,json,urllib.request,hashlib,datetime,time
root=pathlib.Path(__file__).resolve().parents[1];meta=json.loads((root/'evidence/model-source.json').read_text(encoding='utf-8-sig'));f=meta['files'][0]
assert meta['repository']=='Qwen/Qwen3-4B-GGUF' and f['rfilename']=='Qwen3-4B-Q4_K_M.gguf'
dest=root.parent.parent/'work/payoncebench-v2/models'/f['rfilename'];dest.parent.mkdir(parents=True,exist_ok=True)
url=f"https://huggingface.co/{meta['repository']}/resolve/{meta['revision']}/{f['rfilename']}?download=true"
offset=dest.stat().st_size if dest.exists() else 0
attempts=0;resume_events=[]
while offset<f['size']:
    try:
        req=urllib.request.Request(url+'&offset='+str(offset),headers={'User-Agent':'PayOnceBench-research/2.0','Accept-Encoding':'identity',**({'Range':f'bytes={offset}-'} if offset else {})})
        with urllib.request.urlopen(req,timeout=45) as response:
            if offset and response.status==206:assert response.headers.get('Content-Range','').startswith(f'bytes {offset}-'),'Wrong resumed range'
            elif offset:offset=0
            with dest.open('ab' if offset else 'wb') as out:
                done=offset;previous=done//(64*1024*1024)
                while chunk:=response.read(4*1024*1024):
                    out.write(chunk);done+=len(chunk)
                    if done//(64*1024*1024)>previous:previous=done//(64*1024*1024);print(f'Downloaded {done}/{f["size"]} bytes',flush=True)
        offset=dest.stat().st_size
    except (TimeoutError,OSError) as e:
        offset=dest.stat().st_size;attempts+=1;resume_events.append({'offset':offset,'error':type(e).__name__});print(f'Resuming after {type(e).__name__} at {offset} bytes',flush=True)
        if attempts>=20:raise
        time.sleep(2)
size=dest.stat().st_size
with dest.open('rb') as stream:sha=hashlib.file_digest(stream,'sha256').hexdigest()
assert size==f['size'] and sha==f['lfs']['sha256'],'Model integrity mismatch'
report={'repository':meta['repository'],'revision':meta['revision'],'filename':f['rfilename'],'bytes':size,'sha256':sha,'verified':True,'verifiedUtc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'localPath':str(dest.resolve()),'sourceUrl':url,'resumeEvents':resume_events}
(root/'evidence/model-integrity.json').write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True)
