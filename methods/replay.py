"""Measure each frozen suite in a separate child process and preserve named failures."""
import argparse
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import time
from plan import ROOT, plans

ap=argparse.ArgumentParser()
ap.add_argument('case'); ap.add_argument('arm'); ap.add_argument('trial',type=int)
ap.add_argument('source',type=Path);ap.add_argument('out',type=Path)
args=ap.parse_args()
source=args.source.resolve()
out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
d=ROOT/'inputs'/args.case
inventory=json.loads((d/'catalog.json').read_text())
head=json.loads((d/'provenance.json').read_text())['head']
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=source,text=True).strip()==head
ids=plans(args.case)[args.arm]
env=dict(os.environ,CARGO_TERM_COLOR='never',CARGO_INCREMENTAL='0',CARGO_PROFILE_DEV_DEBUG='0',CARGO_PROFILE_TEST_DEBUG='0',
         PYTHONDONTWRITEBYTECODE='1', PYTHONPATH=os.pathsep.join(str(source/p) for p in ['prime-agent-runtime/src','scripts','scripts/release']))
record=dict(case=args.case,arm=args.arm,trial=args.trial,head=head,setup=[],runs=[])
def run(argv,name,limit):
    path=out/f'{name}.log'
    t=time.perf_counter()
    with path.open('wb') as f:
        proc=subprocess.Popen(argv,stdout=f,stderr=subprocess.STDOUT,cwd=source,env=env,start_new_session=True)
        try:
            code=proc.wait(timeout=limit)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid,signal.SIGKILL);proc.wait();code=124
    seconds=round(time.perf_counter()-t,3)
    log=path.read_text(errors='replace')
    return {'cmd':argv,'exit':code,'seconds':seconds},log
def save():
    (out/'measurement.json').write_text(json.dumps(record,indent=2)+'\n')
def prep(argv,name):
    v,log=run(argv,name,1200)
    record['setup'].append(v);save()
    print(name,v['seconds'],v['exit'],flush=True)
    if v['exit']:
        print(log[-4500:]);raise SystemExit(2)
if any(inventory[k]['argv'][0]=='cargo' for k in ids):
    prep(['rustup','toolchain','install','1.98.1','--profile','minimal'],'toolchain')
    prep(['cargo','+1.98.1','build','--locked','--workspace','--bins'],'workspace-binaries')
for i,k in enumerate(ids):
    argv=inventory[k]['argv'].copy()
    rust=argv[0]=='cargo'
    if rust:argv.insert(1,'+1.98.1')
    v,log=run(argv,f'target-{i+1}',900)
    if rust:
        rust_summary=re.findall(r'test result: (?:ok|FAILED)\. (\d+) passed; (\d+) failed;',log)
        ran=sum(int(p)+int(f) for p,f in rust_summary)
        failed=re.findall(r'^test (.+?) \.\.\. FAILED$',log,flags=re.M)
        outcome='pass' if ran and v['exit']==0 else 'test failure' if failed and ran else 'inconclusive'
    else:
        suite=re.search(r'Ran (\d+) tests? in ',log);ran=int(suite[1]) if suite else 0
        failed=re.findall(r'^(?:FAIL|ERROR): (.+)$',log,flags=re.M)
        outcome='pass' if ran and v['exit']==0 else 'test failure' if failed and ran else 'inconclusive'
    print(k,outcome,ran,v['seconds'],failed,flush=True)
    record['runs'].append(dict(target=k,executed=ran,failed=failed,outcome=outcome,**v));save()
subprocess.run(['git','diff','--exit-code','--','Cargo.lock'],cwd=source,check=True)
if any(row['outcome']=='inconclusive' for row in record['runs']):
    raise SystemExit(2)
