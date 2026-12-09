"""Verify the recorded heartbeat assertion on both sides of PR 3299."""
import concurrent.futures as cf
import json
import hashlib
import re
from pathlib import Path
import subprocess
import sys
import time

out=Path('output');out.mkdir()
sha=subprocess.check_output(['git','rev-parse','HEAD'],cwd='source',text=True).strip()
assert sha==sys.argv[1]
unit='protocol_breadth_b10_b11';name='wave_b10_heartbeat_snapshot_fallback'
build=subprocess.run(['cargo','test','--locked','--workspace','--test',unit,'--no-run','--message-format=json'],cwd='source',capture_output=True,text=True)
(out/'build.txt').write_text(build.stderr)
build.check_returncode()
messages=[json.loads(l) for l in build.stdout.splitlines() if l.startswith('{')]
exe=next(x['executable'] for x in messages if x.get('executable') and x['target']['name']==unit and x.get('profile',{}).get('test'))
def run(i):
    group=i==0
    opts=[] if group else ['--exact',name]
    start=time.monotonic()
    try:
        p=subprocess.run([exe,*opts,'--color','never'],cwd='source',capture_output=True,text=True,timeout=100)
        code=p.returncode;log=p.stdout+'\n'+p.stderr
    except subprocess.TimeoutExpired:
        code=124;log='timeout'
    (out/f'trial-{i}.txt').write_text(log)
    verdict=re.search(r'^test '+name+r' \.\.\. (ok|FAILED)',log,re.M)
    panic=re.search(r'panicked at ([^\n]+)',log)
    return {'trial':i,'group':group,'rc':code,'seconds':round(time.monotonic()-start,2),'assertion':verdict[1] if verdict else None,'panic':panic[1] if panic else None}
a=[run(0)]
a.extend(run(i) for i in range(1,17))
with cf.ThreadPoolExecutor(max_workers=6) as ex:a.extend(ex.map(run,range(17,161)))
(out/'trials.json').write_text(json.dumps({'sha':sha,'unit':unit,'test':name,'exe_sha256':hashlib.sha256(Path(exe).read_bytes()).hexdigest(),'daemon_sha256':hashlib.sha256(Path('source/target/debug/pa-daemon').read_bytes()).hexdigest(),'trials':a},indent=2))
assert all(r['assertion'] for r in a)

