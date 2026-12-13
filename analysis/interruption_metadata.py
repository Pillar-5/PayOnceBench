"""Derive operational interruption causes from retained observations, without editing raw records."""
import datetime,re
def instant(s):return datetime.datetime.fromisoformat(s.replace('Z','+00:00'))
def resolved_lower_nonce_cause(trial,decisions,fatals,rejections,resumes):
    if not trial.get('interrupted'):return None
    rows=[x for x in decisions if x['purchaseId']==trial['id']]
    if not rows:return None
    start=instant(rows[-1]['utc']);end=instant(trial['utc'])
    for fatal in fatals:
        when=instant(fatal['utc'])
        if not start<=when<=end or fatal.get('error')!='ERR_ASSERTION':continue
        if not any('at runTrial ' in line and 'run-live.mjs:50:174' in line for line in fatal.get('callSites',[])):continue
        for rejection in rejections:
            delta=(when-instant(rejection['utc'])).total_seconds()
            match=re.fullmatch(r'nonce diverged; reconcile before continuing\s+(\d+) !== (\d+)\s*',rejection.get('reason',''),re.S)
            if not 0<=delta<=120 or not match:continue
            observed,expected=map(int,match.groups())
            if expected!=observed+1:continue
            for resume in resumes:
                if when<=instant(resume['utc'])<=end and resume.get('observedGuardNonce')==observed and resume.get('expectedGuardNonce')==expected and resume.get('proofSha256'):
                    return dict(cause='resolved_lower_nonce_observation',observedNonce=observed,expectedNonce=expected,fatalUtc=fatal['utc'],resumeUtc=resume['utc'],proofFile=resume['proofFile'],proofSha256=resume['proofSha256'])
    return None
