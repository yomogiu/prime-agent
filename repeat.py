"""Measure two documented timing failures on the fix and its first parent."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT.parent/"source"
OUT=ROOT.parent/"evidence"
OUT.mkdir(exist_ok=True)
CASES={
    4074: ("rlm_spawn_replacement_e2e","concurrent_spawns_prompt_exactly_once_across_a_worker_replacement",240,6),
    4231: ("lib","aborted_mid_run_records_the_cancelled_outcome",80,8),
}
number=int(sys.argv[1])
target,pattern,iterations,workers=CASES[number]
case=json.load((ROOT/f"cases/{number}.json").open())
result={"pr":number,"iterations":iterations,"workers":workers,"filter":pattern,"phases":{}}

def setup(src,cmd,env,label):
    value=subprocess.run(cmd,cwd=src,env=env,capture_output=True,text=True,timeout=900)
    (OUT/(label+".txt")).write_text(value.stdout+"\n"+value.stderr)
    value.check_returncode()
    return value.stdout+"\n"+value.stderr

def one(index,src,exe,env,phase):
    with tempfile.TemporaryDirectory() as td:
        start=time.monotonic()
        p=subprocess.Popen([str(exe),pattern,"--test-threads=1","--color","never"],cwd=src,env=dict(env,TMPDIR=td),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,start_new_session=True)
        try:
            output=p.communicate(timeout=480 if number==4074 else 120)[0];rc=p.returncode
        except subprocess.TimeoutExpired:
            os.killpg(p.pid,signal.SIGKILL)
            output=p.communicate()[0];rc=124
    text=output.decode(errors="replace")
    named=dict(re.findall(r"^test ([\w:]+) \.\.\. (ok|FAILED|ignored)",text,re.M))
    (OUT/f"{phase}-{index:03d}.txt").write_text(text)
    summary=re.search(r"test result: (?:ok|FAILED)\. (\d+) passed; (\d+) failed;",text)
    return {"passed":int(summary[1]) if summary else None,"failed":int(summary[2]) if summary else None,"trial":index,"seconds":round(time.monotonic()-start,3),"rc":rc,"verdicts":named}

for side in ("parent","fix"):
    sha=case[side]
    src=ROOT.parent/("source-"+side)
    subprocess.run(["git","-C",str(SOURCE),"worktree","add","--detach",str(src),sha],check=True)
    assert subprocess.check_output(["git","-C",str(src),"rev-parse","HEAD"],text=True).strip()==sha
    cli=src/"target/debug/prime-agent"
    env=dict(os.environ,CARGO_TERM_COLOR="never",CARGO_INCREMENTAL="0",CARGO_PROFILE_DEV_DEBUG="0",CARGO_PROFILE_TEST_DEBUG="0",PA_RUST_BINARY=str(cli),PI_PACKAGE_DIR=str(src),PYTHONDONTWRITEBYTECODE="1")
    if number==4074:
        setup(src,["cargo","build","--locked","--workspace","--bins"],env,side+"-binaries")
        boot=setup(src,[str(cli),"--prime-agent-bootstrap"],env,side+"-bootstrap")
        match=re.search(r"kernel python:\s*(.+)",boot)
        if match:env["PA_E2E_KERNEL_PYTHON"]=match[1].strip()
    selector=["--lib"] if target=="lib" else ["--test",target]
    messages=setup(src,["cargo","test","--locked","-p","pa-daemon",*selector,"--no-run","--message-format=json"],env,side+"-compile")
    compiled=[json.loads(l) for l in messages.splitlines() if l.startswith("{")]
    files={r["executable"] for r in compiled if r.get("executable") and r.get("profile",{}).get("test") and r["target"]["name"] in (target,"pa_daemon")}
    assert len(files)==1,files
    exe=Path(files.pop())
    with ThreadPoolExecutor(max_workers=workers) as pool:
        trials=list(pool.map(lambda i:one(i,src,exe,env,side),range(iterations)))
    result["phases"][side]={"sha":sha,"trials":trials}
    (OUT/"repeat-results.json").write_text(json.dumps(result,indent=1))
    print(side,Counter((q,v) for t in trials for q,v in t["verdicts"].items()),flush=True)
    shutil.rmtree(src/"target")

