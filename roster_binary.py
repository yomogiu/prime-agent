"""Replay an unchanged daemon integration-test executable against each historical daemon."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

root = Path.cwd()
src = root / "source"
frozen = root / "frozen"
evidence = root / "evidence"
evidence.mkdir(exist_ok=True)
targets = {
    "agents_view_roster_e2e": ["roster_subscribe_snapshot_and_live_update_pushes"],
    "fd_lifecycle_e2e": ["worker_fd_table_stable_across_client_connection_churn", "supervisor_fd_count_stable_across_session_cycles"],
}
target = os.environ.get("REPLAY_TARGET", "agents_view_roster_e2e")
tests = targets[target]
source_file = src / "crates/pa-daemon/tests" / (target + ".rs")
product = src / "target/debug/pa-daemon"
env = dict(os.environ, CARGO_TERM_COLOR="never", CARGO_INCREMENTAL="0",
           CARGO_PROFILE_DEV_DEBUG="0", CARGO_PROFILE_TEST_DEBUG="0",
           PI_PACKAGE_DIR=str(src), PA_RUST_BINARY=str(src / "target/debug/prime-agent"))

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def run(args, label, timeout):
    start = time.monotonic()
    try:
        result = subprocess.run(args, cwd=src, env=env, capture_output=True, stderr=None,
                                timeout=timeout)
        code, raw = result.returncode, result.stdout + result.stderr
    except subprocess.TimeoutExpired as error:
        code, raw = 124, (error.stdout or b"") + (error.stderr or b"")
    (evidence / (label + ".txt")).write_bytes(raw)
    return code, raw.decode(errors="replace"), round(time.monotonic() - start, 3)

def compile_test(label):
    code, output, seconds = run(["cargo", "test", "--locked", "-p", "pa-daemon", "--test", target,
                                 "--no-run", "--message-format=json"], label, 900)
    if code:
        raise RuntimeError("Failed to compile " + label)
    messages = (json.loads(l) for l in output.splitlines() if l.startswith("{"))
    binary = next(Path(x["executable"]) for x in messages
                  if x.get("executable") and x["target"]["name"] == target and x["profile"]["test"])
    return binary, seconds

if sys.argv[1] == "freeze":
    frozen.mkdir()
    assert subprocess.check_output(["git","rev-parse","HEAD"],cwd=src,text=True).strip() == "5d5d5f211d34af0bf1423197dd687d63cf46b116"
    binary, _ = compile_test("freeze-test")
    shutil.copyfile(binary, frozen / "test-binary")
    meta = dict(tests=tests, target=target, test_sha256=digest(binary),
                test_file_sha256=digest(source_file), daemon_path=str(product))
    (frozen / "manifest.json").write_text(json.dumps(meta))
    sys.exit(0)

phase, sha = sys.argv[1:]
assert subprocess.check_output(["git","rev-parse","HEAD"],cwd=src,text=True).strip() == sha
meta = json.loads((frozen / "manifest.json").read_text())
binary = frozen / "test-binary"
binary.chmod(0o755)
assert digest(binary) == meta["test_sha256"] and str(product) == meta["daemon_path"]
record = {"phase":phase, "sha":sha, "mode":os.environ.get("REPLAY_MODE", "frozen-roster-binary"), "setup":[],
          "scenarios":{}, "parent_test_executable_sha256":meta["test_sha256"]}

def save():
    (evidence / "mac-witness.json").write_text(json.dumps(record, indent=2))

code, _, seconds = run(["cargo","build","--locked","--workspace","--bins"], "product", 900)
record["setup"].append(["binaries",code,seconds]); save()
if code:
    sys.exit(2)
record["daemon_sha256"] = digest(product)
code, log, seconds = run([env["PA_RUST_BINARY"],"--prime-agent-bootstrap"],"bootstrap",300)
record["setup"].append(["bootstrap",code,seconds]);save()
if code:
    sys.exit(2)
match=re.search(r"kernel python:\s*(.+)",log)
if match:
    env["PA_E2E_KERNEL_PYTHON"]=match[1].strip()

with tempfile.TemporaryDirectory(prefix="pa-w-", dir="/tmp") as base:
    physical = Path(base) / "real"
    physical.mkdir()
    link = Path(base) / "link"
    link.symlink_to(physical, target_is_directory=True)
    executables = [("parent-binary",binary,meta["test_file_sha256"],0)]
    if phase in ("repair-parent","fix"):
        native, seconds = compile_test("native-test")
        executables.append(("native-binary",native,digest(source_file),seconds))
    record["daemon_sha256"] = digest(product)
    for variant, exe, file_hash, build_seconds in executables:
        available = subprocess.check_output([exe, "--list", "--format", "terse"], cwd=src, text=True)
        names = [line.removesuffix(": test") for line in available.splitlines() if line.endswith(": test")]
        for old_name in tests:
            matches = [n for n in names if n.rsplit("::", 1)[-1] == old_name]
            assert len(matches) == 1, (old_name, matches)
            test = matches[0]
            for path_kind,directory in [("physical",physical),("symlink",link)]:
                env["TMPDIR"] = str(directory)
                label=variant+"-"+path_kind+"-"+test
                sc={"target":target,"test":test,"source_sha256":file_hash,"build_rc":0,"build_seconds":build_seconds,
                    "test_executable_sha256":digest(exe),"trials":[]}
                record["scenarios"][label]=sc; save()
                for trial in range(3):
                    code, output, seconds = run([exe,"--exact",test,"--color","never","--test-threads=1"],
                                                label+"-"+str(trial),120)
                    verdict=re.search(r"^test "+re.escape(test)+r" \.\.\. (ok|FAILED)",output,re.M)
                    panic=re.search(r"panicked at ([^\n]+)\n([^\n]+)",output)
                    sc["trials"].append(dict(rc=code,seconds=seconds,verdict=verdict[1] if verdict else "no verdict",
                                             reason=panic[0] if panic else ""))
                    save()
assert digest(product) == record["daemon_sha256"]
if any(t["verdict"]=="no verdict" for s in record["scenarios"].values() for t in s["trials"]):
    sys.exit(2)
