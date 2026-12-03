from pathlib import Path
import json, os, subprocess, sys
root=Path(__file__).resolve().parent
cases=json.loads((root/'cases.json').read_text())
case=next(c for c in cases if str(c['pr'])==sys.argv[1])
source=root/'source'
def git(*args):return subprocess.check_output(['git',*args],cwd=source,text=True).strip()
def note(s):
    print(s,flush=True)
    with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f: print(s,file=f)
def run(revision):
    sha=case[revision]
    subprocess.run(['git','checkout','--quiet','--detach',sha],cwd=source,check=True)
    assert git('rev-parse','HEAD')==sha
    tmp=Path(os.environ['RUNNER_TEMP']);env={**os.environ,'CARGO_TARGET_DIR':str(tmp/'target')}
    note(f'### {revision} at `{sha}`\n')
    outcomes=[]
    for unit in case['units']:
        scope=['-p','pa-perf']
        if unit.startswith('test:') and case[revision+'_workspace_integration']:
            scope=['--workspace']
        if ':' in unit: kind,name=unit.split(':',1); target=['--'+kind,name]
        else: target=['--'+unit]
        cmd=['cargo','+1.98.1','test','--locked',*scope,*target]
        log=tmp/(revision+'-'+unit.replace(':','_')+'.log')
        print(' '.join(cmd),flush=True)
        with log.open('w') as out:
            completed=subprocess.run(cmd,cwd=source,env=env,stdout=out,stderr=subprocess.STDOUT)
        lines=log.read_text(errors='replace').splitlines()
        counts=[s for s in lines if s.startswith('test result:')]
        tests=[s for s in lines if s.startswith('test ') and (s.endswith(' ... ok') or s.endswith(' ... FAILED'))]
        for line in (lines if completed.returncode else tests+counts): print(line,flush=True)
        if not counts: print('\n'.join(lines[-30:]),flush=True)
        status=('pass' if completed.returncode==0 and counts else 'fail' if any('FAILED' in s for s in tests) else 'error')
        if status=='pass' and (unit=='lib' or unit.startswith('test:')) and not tests:
            status='error'
        outcomes.append({'unit':unit,'status':status,'tests':tests,'counts':counts})
        note(f"- `{unit}` — {status}. {' '.join(counts)}")
    return outcomes
results={k:run(k) for k in ['parent','change']}
path=Path(os.environ['RUNNER_TEMP'])/'replay.json'
path.write_text(json.dumps(results,indent=2))
if any(u['status']!='pass' for rv in results.values() for u in rv):
    raise SystemExit(1)
