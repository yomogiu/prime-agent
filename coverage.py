"""Compare added and removed Rust source lines with observed omitted-suite coverage."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "source"
TEMP = Path(os.environ["RUNNER_TEMP"])
ENV = {**os.environ, "CARGO_TARGET_DIR": str(TEMP / "coverage-build")}
PROBES = ["crates/pa-perf/src/corpus/mod.rs", "crates/pa-daemon/src/rlm_ledger.rs"]


def output(cmd):
    return subprocess.check_output(cmd, cwd=SOURCE, text=True)


def changed_lines(case, revision):
    diff = output(["git", "diff", "--no-renames", "--unified=0", case["parent"], case["change"], "--", "crates"])
    files = {}
    path = None
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            path = line.split(" b/", 1)[-1]
        elif line.startswith("@@ ") and path and path.endswith(".rs"):
            hunk = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
            old, old_size, new, new_size = hunk.groups()
            start, size = (old, old_size) if revision == "parent" else (new, new_size)
            files.setdefault(path, set()).update(range(int(start), int(start) + int(size or "1")))
    return {p:lines for p,lines in files.items() if lines and (SOURCE / p).is_file()}


def build_targets(case, revision):
    scopes = [["-p", "pa-perf", "--lib", "--bin", "pa-perf"]]
    scope = ["--workspace"] if case[revision + "_workspace_integration"] else ["-p", "pa-perf"]
    scopes.append([*scope, "--test", "corpus_verification", "--test", "report_regression"])
    binaries = {}
    for args in scopes:
        cmd = ["cargo", "+1.98.1", "test", "--locked", "--no-run", "--message-format=json", *args]
        proc = subprocess.run(cmd, cwd=SOURCE, env=ENV, stdout=subprocess.PIPE, text=True, check=True)
        for line in proc.stdout.splitlines():
            msg = json.loads(line)
            if msg.get("executable") and msg.get("profile", {}).get("test"):
                binaries[msg["target"]["name"]] = msg["executable"]
    assert {"pa_perf", "pa-perf", "corpus_verification", "report_regression"} == binaries.keys(), binaries
    return binaries


def coverage(case, revision, llvm):
    sha = case[revision]
    subprocess.run(["git", "checkout", "--quiet", "--detach", sha], cwd=SOURCE, check=True)
    assert output(["git", "rev-parse", "HEAD"]).strip() == sha
    changes = changed_lines(case, revision)
    binaries = build_targets(case, revision)
    raw = TEMP / f"profile-{case['pr']}-{revision}"
    raw.mkdir()
    env = {**ENV, "LLVM_PROFILE_FILE": str(raw / "%m-%p.profraw")}
    for exe in binaries.values():
        subprocess.run([exe], cwd=SOURCE / "crates/pa-perf", env=env, check=True)
    profile = raw / "counts.profdata"
    subprocess.run([llvm / "llvm-profdata", "merge", "-sparse", *raw.glob("*.profraw"), "-o", profile], check=True)
    first, *others = binaries.values()
    objects = ["-object=" + exe for exe in others]
    sources = [str(SOURCE / f) for f in sorted(set(changes) | set(PROBES))]
    cmd = [llvm / "llvm-cov", "export", first, *objects, "-format=lcov",
           "-instr-profile=" + str(profile), "--sources", *sources]
    report = output(cmd)
    executed = {}
    path = None
    for line in report.splitlines():
        if line.startswith("SF:"):
            filename = Path(line[3:])
            path = str(filename.relative_to(SOURCE)) if filename.is_relative_to(SOURCE) else None
            if path is not None:
                executed.setdefault(path, set())
        elif path and line.startswith("DA:"):
            n, count, *_ = line[3:].split(",")
            if int(count) > 0:
                executed[path].add(int(n))
    for probe in PROBES:
        assert executed.get(probe), f"Missing coverage probe {probe}. Export starts with {report[:500]}"
    hits = {p:sorted(changes[p] & executed.get(p,set())) for p in changes}
    return {"sha": sha, "changed_lines_hit": {p:v for p,v in hits.items() if v},
            "changed_files_executed": {p:len(executed[p]) for p in changes if executed.get(p)},
            "probe_lines": {p:len(executed[p]) for p in PROBES}}


def main():
    rustc = ["rustc", "+1.98.1"]
    sysroot = Path(output([*rustc, "--print", "sysroot"]).strip())
    host = re.search(r"^host: (\S+)", output([*rustc, "-vV"]), re.M).group(1)
    llvm = sysroot / "lib/rustlib" / host / "bin"
    cases = {c["pr"]:c for c in json.loads((ROOT / "cases.json").read_text())}
    for n in map(int, sys.argv[1:]):
        case = cases[n]
        result = {rv:coverage(case, rv, llvm) for rv in ("parent","change")}
        (TEMP / f"coverage-{n}.json").write_text(json.dumps(result, indent=2))
        for rv, v in result.items():
            counts = {p:len(lines) for p,lines in v["changed_lines_hit"].items()}
            print(f"PR {n} {rv} executed changed lines: {counts}; probes {v['probe_lines']}", flush=True)


if __name__ == "__main__":
    main()
