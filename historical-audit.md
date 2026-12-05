# Prime Agent CI backtest across 139 fix PRs

This is the original audit, written before Actions was re-enabled. The [completed hosted replay](hosted/README.md) records the subsequent runs and revised findings.

The audit covers all 139 merged main-branch PRs returned by the original October 1–December 1, 2026 search for “fix” in the title. I found one three-revision example of the existing workspace compile check detecting a broken merge. The audit did not establish another case of an omitted pre-existing test catching a product regression. GitHub rejected a new Actions run on this fork with HTTP 422 and the message “Actions has been disabled for this repository.” The settings API returned `enabled: true`. The evidence below comes from upstream historical jobs and local checks. [Original cohort](https://github.com/PrimeIntellect-ai/prime-agent/pulls?q=is%3Apr+is%3Amerged+base%3Amain+merged%3A2026-10-01..2026-12-01+fix+in%3Atitle) · [139-row index](audit/index.csv) · [Counts](audit/summary.json)

## Cases with strong evidence

| Fix | Observed result | What it measures |
| --- | --- | --- |
| #4304 | The workspace all-targets check passed on the immediate parent of #4247, failed with Rust E0599 on its merged tree, and passed after #4304. The #4247 PR job passed on an older base. | Merge freshness. The same existing check detects the incompatible return type once the changes land together. [PR check](https://github.com/PrimeIntellect-ai/prime-agent/actions/runs/45997620272/job/140500961433) · [Parent](https://github.com/PrimeIntellect-ai/prime-agent/actions/runs/46042083042/job/140652172162) · [Change](https://github.com/PrimeIntellect-ai/prime-agent/actions/runs/46055754042/job/140697743229) · [Fix](https://github.com/PrimeIntellect-ai/prime-agent/actions/runs/46065009823/job/140728126982) |
| #4053 | The parent-of-introduction compile job was canceled. The merged #3871 tree failed with E0062 for a duplicate `cwd` field. The fix passed. | A known compile failure in standard CI. The precise three-way baseline is unresolved. [Parent](https://github.com/PrimeIntellect-ai/prime-agent/actions/runs/43306922175/job/131492615940) · [Change](https://github.com/PrimeIntellect-ai/prime-agent/actions/runs/43306956125/job/131492948590) · [Fix](https://github.com/PrimeIntellect-ai/prime-agent/actions/runs/43316184391/job/131524750926) |
| #4260 | The parent-of-introduction shard was canceled. The factory navigation check failed after #4179 changed the UI. Shard 1 passed after #4260 updated the fixture. | An existing UI check was sensitive to the change. The introducing PR’s CI was already red. [Parent](https://github.com/PrimeIntellect-ai/prime-agent/actions/runs/45650062851/job/139331950204) · [Change](https://github.com/PrimeIntellect-ai/prime-agent/actions/runs/45651073533/job/139335786247) · [Fix](https://github.com/PrimeIntellect-ai/prime-agent/actions/runs/45683463462/job/139449939391) |
| #3716 | On local macOS, the workflow step was absent before #3069, failed on #3069, failed immediately before #3716 and passed after #3716. Each execution had an empty Cargo registry and a synthetic workspace version bump. Both ordinary main CI runs at the repair were green. | Cold-cache release preparation. The new workflow introduced the failing command. The local run used Cargo 1.94.0. [Original release failure](https://github.com/PrimeIntellect-ai/prime-agent/actions/runs/39679473045) · [Local receipts](audit/pr/3716.json) |
| #3421 | The earlier fork replay observed an updater failure on Windows before #2622 as well as on #2622. The updater test failed immediately before #3421 and passed after it. | Useful for platform coverage. The immediate parent of the proposed introducing change already failed. [Earlier replay](https://github.com/yomogiu/prime-agent/tree/codex/backtest-2622#readme) |

The strongest existing-test omission from the broader history remains #2660, repaired by #2698. An earlier fork replay ran the exact roster assertion three times on each revision. It passed at the branch point, failed on the submitted change, and passed after repair. This pair falls outside the 139-fix cohort. [Original PR checks](https://github.com/PrimeIntellect-ai/prime-agent/pull/2660/checks) · [Submitted change](https://github.com/yomogiu/prime-agent/actions/runs/47028450367/job/143987100435) · [Repair](https://github.com/yomogiu/prime-agent/actions/runs/47027588463/job/143984214430)

## Coverage and evidence

- Each case pins the first parent of the repair and its exact merged SHA. There are 123 possible introducing commits. These come from historical investigations, explicit attributions and line history. The first commit to touch a line is only a lead. Thirteen maintenance or security-related fixes have dependency, syntax or compilation checks.
- The retrospective candidate set includes named Rust or Python tests for 124 fixes. It uses the changed files, calls to modified functions, historical case notes and nearby behavior names. Of the 139 fixes, 101 added a named candidate test. Tests added at repair time were unavailable to the original selector. This search uses hindsight and cannot measure an LLM’s blind selection accuracy.
- The audit indexed 515 distinct upstream CI runs across candidate introductions and repairs. For named Rust evidence it accepts a main push only when the shard logged checkout of the exact SHA, and a PR run only when its checked-out tree matched the integrated Git tree. Exact named candidates appeared at one or both repair boundaries for 94 fixes. For 57 fixes, the same qualified test with matching historical declaration hashes passed on both sides. That amounts to 1,761 PR/test pairs. Archive output can omit individual names, particularly on canceled jobs. The parser records only names and targets it observed.
- An independent search compared every named Rust failure in the indexed shards, including tests outside the candidate list. Six fixes had a pre-repair failure and a post-repair pass. Three had conflicting verdicts on an identical tree. For the others, the recorded failure was a port conflict, a terminal timeout, or a CLI exit-code mismatch. The evidence does not connect these three failures to the repairs. [Six cases and original failure jobs](audit/other-rust-failures.json)
- Fresh local checks covered 45 distinct fixes on macOS arm64. They included Python fixture suites, workflow and JavaScript syntax, Cargo dependency resolution, a Python lockfile check, and the cold-cache release command. Fourteen script-suite invocations returned nonzero. The same suites failed on both sides, including GNU linker-flag and socket-path assumptions. The additional selected Python runtime methods produced 583 named verdicts across 11 fixes. Local measurements are evidence only for those methods and host conditions. [Local and historical counts](audit/summary.json)

| Result of original main CI | Immediately before fix | At fix |
| --- | ---: | ---: |
| Passed | 50 | 56 |
| Failed | 15 | 13 |
| Canceled | 73 | 68 |
| No matching main push run | 1 | 2 |

## Using the files

[Case manifests](cases) list the source paths, names, Cargo targets, proposed operating system and test-declaration hashes for each fix. [Per-PR evidence](audit/pr) includes the candidate’s origin, observed tests, GitHub run IDs and local results. Named Rust observations use a zero-based index into the corresponding case manifest’s `tests` array. Each observation records the run ID, qualified Rust name and verdict. For a PR workflow, `eligible_test_logs` means the logged shard checkout has exactly the same Git tree as the relevant main commit. Empty observations mean no matching verdict was recovered.

[Selection logs](audit/selections) record the wave, crates and named targets actually printed by historical PR workflows and failed main workflows. A canceled or truncated job can list a partial selection. An absent target in a partial log is unresolved. Of 290 selection-log requests, 287 returned an archive and three returned HTTP 404 or 410. In 276 archives at least one shard explicitly listed its selected Rust targets. Python suite counts preserve the job’s reporting granularity. [Compile and shard jobs](audit/gates.json) give the job URLs and step conclusions for the three controls above.

## Hosted replay

The [workflow](.github/workflows/replay.yml) creates one job per fix. Each job checks out the historical source on Linux, Windows or macOS, runs the planned checks on both sides, and uploads command logs and results. The runner follows the candidate introduction when the same unchanged test fails before the repair and passes afterward. It also runs the introduction for six previously identified controls. Tests keep their historical source. The job records a missing test, a build error, a timeout and an assertion failure separately. Compile and fixture failures require examination of the diagnostic before attribution.

When GitHub accepts manual workflows on this fork, this command starts the replay.

```sh
gh workflow run 439135280 --repo yomogiu/prime-agent --ref codex/full-139-fix-replay
```

The 139 hosted jobs have no new results or runner-minute measurements. The per-case manifests and logs support a retrospective evidence search. A blind selector experiment requires freezing the submitted diff, the eligible test catalogue and the predictions before opening any repair or outcome data.
