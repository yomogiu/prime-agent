"""Generate both replay arms from each revision's actual shard workflow."""
from pathlib import Path
import json,re,sys,subprocess
HERE=Path(__file__).resolve().parent
R=Path(sys.argv[1]).resolve()
def git(*args):return subprocess.check_output(['git','--git-dir',str(R),*args],text=True)
rows=json.loads((HERE/'cases.json').read_text())
wf=['name: Package selection backtest','on:','  workflow_dispatch:','permissions:','  contents: read','jobs:']
for index,r in enumerate(rows):
    num=r['pr'];sha=r['sha'];policy=r['historical']
    upstream=git('show',sha+':.github/workflows/ci.yml')
    job=upstream.split('\n  test-shard:\n',1)[1]
    job=re.split(r'\n  [a-zA-Z][\w-]+:\s*\n',job,1)[0]
    job=job.split('    steps:\n',1)[1]
    job=re.sub(r'^      - uses: Swatinem/rust-cache@.*?(?=^      - )','',job,flags=re.M|re.S)
    job=re.sub(r'(?m)^(      - uses: actions/checkout@[^\n]+\n        with:\n)',r'\1          repository: PrimeIntellect-ai/prime-agent\n          ref: '+sha+'\n',job)
    assert '          ref: '+sha in job
    job=job.replace('needs.changes.outputs.crates','matrix.packages').replace('${GITHUB_REPOSITORY}','PrimeIntellect-ai/prime-agent')
    job=job.replace('          name: ','          name: pr'+str(num)+'-${{ matrix.arm }}-')
    job='\n'.join(l for l in job.splitlines() if not l.lstrip().startswith('#'))
    globals=re.search('^env:\n(.*?)^jobs:',upstream,re.M|re.S)[1]
    envs=re.findall(r'^  ([A-Z][A-Z0-9_]+): (.+)$',globals,re.M)
    count=int(dict(envs)['SHARD_COUNT'].strip('"'))
    wf.extend([f'  pr{num}:','    name: PR '+str(num)+' ${{ matrix.arm }} ${{ matrix.shard }}/'+str(count),'    runs-on: ubuntu-24.04','    timeout-minutes: 55','    env:'])
    wf += ['      '+k+': '+v for k,v in envs]
    wf+=['    strategy:','      fail-fast: false','      matrix:','        include:']
    for shard in range(1,count+1):
        arms=['baseline','proposed']
        if (shard+index)%2:arms.reverse()
        for arm in arms:
            wf.extend(['          - arm: '+arm,'            shard: '+str(shard),"            packages: '"+','.join(policy[arm])+"'"])
    wf+=['    steps:',job]
dest=HERE/'.github/workflows/replay.yml';dest.parent.mkdir(parents=True,exist_ok=True)
dest.write_text('\n'.join(wf).rstrip()+'\n')

