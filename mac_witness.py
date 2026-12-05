"""Verify the historical lease regression and the native macOS daemon test."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

ROOT=Path.cwd()
src=ROOT/"source"
out=ROOT/"evidence";out.mkdir()
phase=sys.argv[1]
sha=sys.argv[2]
mode=sys.argv[3] if len(sys.argv)>3 else "native"
assert subprocess.check_output(["git","-C",str(src),"rev-parse","HEAD"],text=True).strip()==sha
env=dict(os.environ,CARGO_TERM_COLOR="never",CARGO_INCREMENTAL="0",CARGO_PROFILE_DEV_DEBUG="0",CARGO_PROFILE_TEST_DEBUG="0",PI_PACKAGE_DIR=str(src),PA_RUST_BINARY=str(src/"target/debug/prime-agent"))
record={"phase":phase,"mode":mode,"sha":sha,"setup":[],"scenarios":{}}
def save():
    (out/"mac-witness.json").write_text(json.dumps(record,indent=2)+"\n")
def run(argv,tag,limit):
    start=time.monotonic()
    try:
        p=subprocess.run(argv,cwd=src,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=limit)
        rc=p.returncode;raw=p.stdout
    except subprocess.TimeoutExpired as ex:
        rc=124;raw=ex.stdout or b""
    (out/(tag+".txt")).write_bytes(raw)
    return rc,raw.decode(errors="replace"),round(time.monotonic()-start,2)
def scenario(label,target,test,path,attempts):
    print("Checking",label,flush=True)
    rec={"target":target,"test":test,"source_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"trials":[]};record["scenarios"][label]=rec;save()
    rc,txt,secs=run(["cargo","test","--locked","-p","pa-daemon","--test",target,"--no-run","--message-format=json"],label+"-build",840)
    rec["build_rc"]=rc;rec["build_seconds"]=secs;save()
    if rc:return
    objs=[json.loads(l) for l in txt.splitlines() if l.startswith("{")]
    exe=next(Path(x["executable"]) for x in objs if x.get("executable") and x["target"]["name"]==target and x.get("profile",{}).get("test"))
    for trial in range(attempts):
        rc,txt,secs=run([exe,"--exact",test,"--color","never","--test-threads=1"],label+"-"+str(trial),120)
        m=re.search(r"^test "+re.escape(test)+r" \.\.\. (ok|FAILED)",txt,re.M)
        reason=""
        if rc:
            lines=txt.splitlines()
            ix=next((i for i,l in enumerate(lines) if "panicked at" in l),None)
            if ix is not None:reason=" ".join(lines[ix:ix+3])[:750]
        rec["trials"].append({"rc":rc,"seconds":secs,"verdict":m[1] if m else "no verdict","reason":reason})
        save()
if mode=="mac-compile-control":
    terminal=src/"crates/pa-types/src/platform/terminal.rs"
    old="attrs.c_oflag &= !(libc::OCRNL | libc::OLCUC | libc::OFILL);"
    new="attrs.c_oflag &= !(libc::OCRNL | libc::OFILL);"
    assert sys.platform=="darwin" and terminal.read_text().count(old)==1
    terminal.write_text(terminal.read_text().replace(old,new))
    record["compile_adapter"]={"file":"crates/pa-types/src/platform/terminal.rs","original":old,"compiled":new,"historical_basis":"#2616 uses a zero OLCUC mask on macOS"}
rc,log,secs=run(["cargo","build","--locked","--workspace","--bins"],"binaries",840);record["setup"].append(["binaries",rc,secs]);save()
if rc==0:
    rc,log,secs=run([env["PA_RUST_BINARY"],"--prime-agent-bootstrap"],"bootstrap",300);record["setup"].append(["bootstrap",rc,secs]);save()
    if rc==0 and (m:=re.search(r"kernel python:\s*(.+)",log)):env["PA_E2E_KERNEL_PYTHON"]=m[1].strip()
lease_path=src/"crates/pa-daemon/tests/session_rebind_e2e.rs"
scenario("lease-native","session_rebind_e2e","stale_active_id_rebinds_after_worker_replacement",lease_path,3)
if mode=="linux-path-control":
    with tempfile.TemporaryDirectory(prefix="pa-w-",dir="/tmp") as base:
        real=Path(base)/"real";real.mkdir()
        alias=Path(base)/"link";alias.symlink_to(real,target_is_directory=True)
        previous=env.get("TMPDIR")
        env["TMPDIR"]=str(real)
        scenario("lease-physical-path","session_rebind_e2e","stale_active_id_rebinds_after_worker_replacement",lease_path,3)
        env["TMPDIR"]=str(alias)
        scenario("lease-symlink-path","session_rebind_e2e","stale_active_id_rebinds_after_worker_replacement",lease_path,3)
        if phase=="fix":
            original=lease_path.read_bytes()
            for name in ("frozen-introduction","frozen-repair-parent"):
                fixture=ROOT/"experiment/lease-fixtures"/(name+".rs")
                lease_path.write_bytes(fixture.read_bytes())
                scenario("lease-symlink-"+name,"session_rebind_e2e","stale_active_id_rebinds_after_worker_replacement",lease_path,3)
            lease_path.write_bytes(original)
        if previous is None:env.pop("TMPDIR",None)
        else:env["TMPDIR"]=previous
if mode=="native" and phase in ("port","repair-parent","fix"):
    scenario("revival-native","supervisor_restart_e2e","revival::plain_boot_still_revives_fresh_busy_evidence",src/"crates/pa-daemon/tests/supervisor_restart_e2e/revival.rs",4)
if mode=="native" and phase=="fix":
    old=lease_path.read_bytes()
    for name,blob in [("frozen-introduction","a9db90d903b054d20a2bd084e81167381355138f"),("frozen-repair-parent",None)]:
        fixture=ROOT/"experiment/lease-fixtures"/(name+".rs")
        if blob:
            assert subprocess.check_output(["git","hash-object",str(fixture)],text=True).strip()==blob
        lease_path.write_bytes(fixture.read_bytes())
        scenario("lease-"+name,"session_rebind_e2e","stale_active_id_rebinds_after_worker_replacement",lease_path,3)
    lease_path.write_bytes(old)
if any(x.get("build_rc") or any(t["verdict"]=="no verdict" for t in x["trials"]) for x in record["scenarios"].values()):sys.exit(2)

