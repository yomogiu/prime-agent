# Cross-crate test selection across 304 canceled runs

We traced 304 canceled upstream `main` CI runs to 304 merged PRs in the crate-map era. For 18 production changes, a PR had omitted a Rust crate that declared a dependency, directly or transitively, on a crate the merge changed. All 18 omitted `pa-perf`. Replaying its five historical test targets on the first parent and the merged commit produced 90 passing targets on each side. This includes 761 named test-case executions on each side. No change produced a failure to trace to a subsequent fix. [Fork replay](https://github.com/yomogiu/prime-agent/actions/runs/47031297836) · [Per-PR results and job links](results.json)

## What the original PR workflows selected

| Evidence before merge | PRs |
| --- | ---: |
| All Rust targets selected | 179 |
| A subset selected | 118 |
| Selection unresolved on the final PR head | 7 |
| **Total** | **304** |

GitHub retained a pre-merge shard manifest for 289 final PR heads. In eight more cases the selection job recorded its decision before merge. The seven unresolved cases are listed individually in the index. A canceled push to `main` and the original PR selection are separate events. [Cohort and upstream evidence IDs](cohort.json)

For each confirmed subset, we compared the merged diff against the historical Cargo manifests, including build, dev, and target-specific dependencies. Of the 118, 97 had no dependency from an omitted crate to a crate the merge changed. Three changed tests in a dependency. The other 18 went to the fork. We also screened the omitted crates' Rust source for explicit cross-crate file references. This screening does not exhaust dynamic file access, subprocesses, platform differences, or tests outside the Rust shard manifests.

## Replay and line coverage

Each Ubuntu job pinned the upstream revision, installed Rust 1.98.1, used its original `Cargo.lock`, and ran the library, binary, both integration targets, and doctests. Integration commands used the package or workspace scope from that revision's sharder. Both sides of each pair ran the same named tests. [Pinned cases](cases.json) · [Replay workflow](.github/workflows/replay.yml)

A second run instrumented the library, binary and integration test executables with LLVM. It compared removed Rust lines with coverage on the parent and added Rust lines with coverage after merge. Each measurement checked for execution inside both the corpus generator and the daemon ledger reader. LLVM line coverage measures executable lines. Type declarations and compile-time changes may affect a build without producing a line count. [Coverage workflow and job logs](https://github.com/yomogiu/prime-agent/actions/runs/47031499101) · [Coverage code](coverage.py)

Across all 18 pairs, the instrumented tests recorded zero hits on a removed or added Rust line. For example, #3685 changed compaction and branch-summary prompt templates. The omitted tests ran the corpus generator and the daemon ledger reader on both revisions. They recorded no executed line in either changed prompt source file. [Original PR](https://github.com/PrimeIntellect-ai/prime-agent/pull/3685/files) · [Fork trace for #3685](https://github.com/yomogiu/prime-agent/actions/runs/47031499101/job/143997184604)
