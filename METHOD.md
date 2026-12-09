# Reproducing the package-selection backtest

The cohort starts with the first main-branch version of the package selector at `776c911ec` (#3187) and ends at `821925f705ce9f20ac8a9d5a0ff1ec834d89d01c`. It includes every first-parent revision in that range, including commits without a PR number. The PR number is taken from the merge subject. Each diff uses its first parent and integrated tree. The evidence index joins that exact tree to GitHub's upstream `ci.yml` pushes to main. The API returned no merge-group runs. [Upstream workflow](https://github.com/PrimeIntellect-ai/prime-agent/blob/821925f705ce9f20ac8a9d5a0ff1ec834d89d01c/.github/workflows/ci.yml) · [Census and source run IDs](evidence/history.json)

I also fetched the final changed filenames from GitHub for all 651 linked PRs, including the old names on renames. Seven PRs had different path sets at integration. Using their submitted file lists did not produce an additional case where the policies selected different packages. All eight timing cases had the same path set on the PR and at integration. [PR file-list check](evidence/pr-file-check.json)

## Selection

The baseline is the package decision the upstream selector at each revision would have made on its integrated diff. The unchanged push jobs continue to run the full workspace. The policy checks both filenames of a rename. Infrastructure changes, unknown packages and uncertain inputs retain the upstream selection. Production paths keep the full set of reverse dependencies.

For a Cargo integration target directly under `crates/P/tests/*.rs`, the proposed rule selects its owning package plus any other workspace package whose tracked files mention the basename. Additions use the new tree, deletions the parent, and modifications check both. The same rule applies to the two explicitly reviewed shared inputs, the daemon socket helper and the MCP catalog fixture. Other nested test files take the existing selection. A diff with several files uses the union of their decisions. This is a conservative implementation of the proposal. Source searches can over-select on common basenames, and a consumer that constructs a path dynamically can escape a literal search. The historical result applies to this version of the rule.

As a sensitivity check, the census reapplies the present-day treatment of documentation and changelog metadata while keeping the packages and dependency graph that existed at each revision. This isolates historic changes in how metadata is handled. [Frozen rule](rule.py) · [Cases that changed selection](cases.json)

## Historical evidence

The archive has one row per executed Rust test target, including its package, exit code, reported failing test names, and timed Cargo command. For a run to count as complete, all shard indices must be present, every manifest must report full scope and completion, and the observed target IDs must equal the entire recorded workspace inventory without duplicates. For repeated jobs the audit uses the latest available attempt of each shard. The run-specific GitHub artifact listing supplies provenance for the earlier manifest format. Later manifests also include the head SHA and run ID. Canceled runs with a missing or partial manifest are kept separate. A full test selection with an unsuccessful target build is recorded as a failed target. That target's assertions may never have executed. [Per-run results](evidence/history.json) · [Historical red targets](evidence/historical-red-units.json) · [Interrupted affected runs](evidence/canceled-log-coverage.json)

Historical time saved is the sum of the Cargo command durations of the newly omitted targets, including any compilation charged to those commands. No shared job setup or queue time is added. This estimate is counterfactual because test ordering and cache state can affect later commands.

## Fork timing

Both arms used separate fresh Ubuntu 24.04 runners for each of the eight historical shards. They used the same historical toolchain, shard assignment, binary build, bootstrap, lifecycle gates and Cargo commands. The sole test-selection difference was the package list. Both arms omitted the shared Rust cache action to keep one arm from warming the other's cache. A legacy workflow's TypeScript release asset was downloaded from its original upstream repository. All other CI gates were outside the paired measurement. Package choices were frozen before the measurements. [Generated workflow](.github/workflows/replay.yml) · [Workflow generator](generate_workflow.py) · [Paired fork run](https://github.com/yomogiu/prime-agent/actions/runs/48216151855)

Summed shard-job time is the sum of the eight durations reported by GitHub for each arm. The longest shard is a proxy for elapsed time with eight runners simultaneously available. Both exclude queueing. Parallel compilation, runner load and variable integration-test timings can change these numbers. Each arm was run once per revision. The full PR can be limited by another required job. The checkout SHA was verified separately in each job's own checkout log because GitHub populates the fork manifest's `GITHUB_SHA` with the experiment commit. [Per-job and per-test receipts](evidence/paired-runs.json)

The independent timing of the selector starts after revision, graph and file-list discovery. Git objects are already available locally. A fresh production checkout that must download a parent may incur an additional cost. To repeat the census using Python 3.11 or later, run these commands from the experiment branch.

```sh
git clone --bare --single-branch --branch main https://github.com/PrimeIntellect-ai/prime-agent.git history.git
python3 verify.py history.git --output selector-profile.json
```

The frozen two-arm matrix can be dispatched using the fork's registered workflow.

```sh
gh workflow run 439135280 --repo yomogiu/prime-agent --ref codex/package-selection-backtest
```
