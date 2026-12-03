"""Call the classifier once in a new, tool-free session for each precommitted input."""
import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('packets',type=Path)
parser.add_argument('--cli',default='codex')
args = parser.parse_args()
cli = args.cli
packets = args.packets.resolve()

def predict(case):
    frozen = ROOT/'inputs'/case
    output = frozen/'prediction.json'
    if output.exists():
        raise RuntimeError(f'Prediction already exists for {case}')
    packet = (packets/f'{case}.txt').read_bytes()
    digest = hashlib.sha256(packet).hexdigest()
    assert digest == json.loads((frozen/'provenance.json').read_text())['packet_sha256']
    cmd = [cli, 'exec', '--ephemeral', '--skip-git-repo-check','--ignore-user-config',
           '-s','read-only','-m','gpt-6.2-sol','-c','model_reasoning_effort="high"',
           '-c','project_doc_max_bytes=0','-c','web_search="disabled"',
           '--disable','shell_tool','--disable','unified_exec','--disable','apps',
           '--disable','plugins','--disable','multi_agent','--disable','memories',
           '--enable','skip_host_skill_discovery','--json','--output-schema',str(ROOT/'methods/schema.json'),'-']
    with tempfile.TemporaryDirectory(prefix='selection-') as empty:
        t = time.monotonic()
        response = subprocess.run(cmd,input=packet,cwd=empty,capture_output=True,timeout=600)
        elapsed = round(time.monotonic()-t,3)
    (packets/f'{case}.jsonl').write_bytes(response.stdout)
    if response.returncode:
        (packets/f'{case}.err').write_bytes(response.stderr)
        raise RuntimeError(f'Model transport failed on {case}, status {response.returncode}')
    events = [json.loads(line) for line in response.stdout.splitlines() if line.strip()]
    items = [e['item'] for e in events if 'item' in e]
    startup = [e['item'] for e in events[:next(i for i,e in enumerate(events) if e['type']=='turn.started')] if 'item' in e]
    ignored = [i for i in startup if i['type']=='error' and i.get('message','').startswith('Under-development features enabled: skip_host_skill_discovery.')]
    invalid = set(i['type'] for i in items if i not in ignored) - {'agent_message','reasoning'}
    completed=[e for e in events if e['type']=='turn.completed']
    messages=[e['item']['text'] for e in events if e['type']=='item.completed' and e['item']['type']=='agent_message']
    assert not invalid and len(completed)==1 and len(messages)==1
    choices=json.loads(messages[0])['choices']
    ids=[c['id'] for c in choices]
    assert len(ids)==len(set(ids))==3 and set(ids)<=set(json.loads((frozen/'catalog.json').read_text()))
    record=dict(model='gpt-6.2-sol',reasoning='high',cli_version=subprocess.check_output([cli,'--version'],text=True).strip(),
                input_sha256=digest,wall_seconds=elapsed,usage=completed[0]['usage'],
                event_types=[e['type'] for e in events],item_types=[i['type'] for i in items],
                choices=choices)
    output.write_text(json.dumps(record,indent=2)+'\n')
    print(case, elapsed, 'seconds', flush=True)

with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
    list(executor.map(predict, ['A','B']))
