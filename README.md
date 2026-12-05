# Prime Agent hosted replay

GitHub Actions ran the 139-fix replay after the fork owner re-enabled workflows. The study tests whether history supplies a defensible example where a different CI selection could have caught a regression. Each case pins the repair and its first parent. A candidate introduction also requires a working parent, an observing test, and evidence of what the original PR actually selected. [Hosted results](hosted/README.md) · [Per-PR index](hosted/index.csv) · [Original 139-PR historical audit](historical-audit.md) · [Main replay](https://github.com/yomogiu/prime-agent/actions/runs/47465874227)

Two file-descriptor tests that already existed on #2545’s parent reproduced a missed daemon regression. Using a symlinked temporary directory, the same test executable passed against the parent, failed against the submitted and integrated change, then passed against the merged #3871 repair. The original submitted-head checks omitted those tests. [Five-revision replay](https://github.com/yomogiu/prime-agent/actions/runs/47475841443) · [Historical checks](https://github.com/PrimeIntellect-ai/prime-agent/pull/2545/checks)

The earlier blind comparison on #2660 and #3441 is a separate experiment. The 139 historical cases were selected with access to repair diffs. They can establish ground truth for a future blind test. [Earlier blind experiment](https://github.com/yomogiu/prime-agent/actions/runs/47119824726)

To rerun the cohort on the fork, use the registered workflow on the experiment branch. Supply `-f prs=4304` to run one case or a comma-separated list to run several.

```sh
gh workflow run 439135280 --repo yomogiu/prime-agent --ref codex/full-139-fix-replay
```

The optional `repeat=true` input runs the timing-sensitive #4074 and #4231 panels. Source worktrees are isolated by revision. [Workflow](.github/workflows/replay.yml) · [Case manifests](cases) · [Introducing-commit hypotheses](followup.json)
