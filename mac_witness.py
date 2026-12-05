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
if mode == "frozen-daemon-tests":
    def git_source(revision, path):
        subprocess.run(["git", "fetch", "--no-tags", "--depth=1", "origin", revision], cwd=src, check=True)
        return subprocess.check_output(["git", "show", revision + ":" + path], cwd=src)
    frozen_base = "5d5d5f211d34af0bf1423197dd687d63cf46b116"
    tests = {
        "agents_view_roster_e2e": "roster_subscribe_snapshot_and_live_update_pushes",
        "saved_session_wake_e2e": "send_to_a_saved_session_wakes_it_and_runs_the_turn",
        "session_archive_e2e": "an_archived_session_resumes_through_the_wake",
        "thinking_level_e2e": "session_summaries_carry_the_thinking_level_for_both_session_kinds",
    }
    subprocess.run(["git", "fetch", "--no-tags", "--depth=1", "origin", frozen_base], cwd=src, check=True)
    for target in tests:
        path = "crates/pa-daemon/tests/" + target + ".rs"
        old = subprocess.check_output(["git", "show", frozen_base + ":" + path], cwd=src)
        if phase in ("parent", "submitted", "integrated"):
            assert (src / path).read_bytes() == old
        else:
            (src / path).write_bytes(old)
    record["frozen_tests_ref"] = frozen_base
    if phase == "isolated-fix":
        lease = "crates/pa-daemon/src/lease.rs"
        text = (src / lease).read_text()
        repaired = git_source("12a5081aca4248e8651f9f24ee4b01c249de6492", lease).decode()
        pattern = r"^pub fn canonical_session_path\([^}]*?\n.*?^}"
        old = re.search(pattern, text, re.M | re.S)
        new = re.search(pattern, repaired, re.M | re.S)
        assert old and new and "let mut missing" in new[0] and "let mut missing" not in old[0]
        (src / lease).write_text(text[:old.start()] + new[0] + text[old.end():])
        record["product_change"] = "Only canonical_session_path from the merged #3871 tree was transplanted into the integrated #2545 tree."
rc,log,secs=run(["cargo","build","--locked","--workspace","--bins"],"binaries",840);record["setup"].append(["binaries",rc,secs]);save()
if rc==0:
    rc,log,secs=run([env["PA_RUST_BINARY"],"--prime-agent-bootstrap"],"bootstrap",300);record["setup"].append(["bootstrap",rc,secs]);save()
    if rc==0 and (m:=re.search(r"kernel python:\s*(.+)",log)):env["PA_E2E_KERNEL_PYTHON"]=m[1].strip()
if mode == "frozen-daemon-tests":
    with tempfile.TemporaryDirectory(prefix="pa-w-", dir="/tmp") as base_dir:
        ordinary = Path(base_dir) / "real"
        ordinary.mkdir()
        symlink = Path(base_dir) / "link"
        symlink.symlink_to(ordinary, target_is_directory=True)
        for target, test in tests.items():
            test_path = src / "crates/pa-daemon/tests" / (target + ".rs")
            for name, directory in [("physical", ordinary), ("symlink", symlink)]:
                env["TMPDIR"] = str(directory)
                scenario(target + "-" + name, target, test, test_path, 3)
    sys.exit(2 if any(x.get("build_rc") or any(t["verdict"] == "no verdict" for t in x["trials"]) for x in record["scenarios"].values()) else 0)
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

