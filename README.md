# Prime Agent #3171 and the child-settlement test

The eight upstream PR test shards passed on an earlier base. PR #3206 then added a unit test to main. Nine seconds later #3171 merged, changing the state flag that the test's fixture needed to set. The first CI run on the merged tree executed the test and caught the failure in shard 3. This case measures testing the final merge candidate. [Green PR run](https://github.com/PrimeIntellect-ai/prime-agent/actions/runs/36681245062) · [Post-merge failure](https://github.com/PrimeIntellect-ai/prime-agent/actions/runs/36752445216/job/110014782400) · [Upstream repair](https://github.com/PrimeIntellect-ai/prime-agent/pull/3214)

| Revision | Test outcome in three runs | Fork evidence |
| --- | --- | --- |
| Parent of #3171, `1ff9d86e` | 3 passes | [Parent job](https://github.com/yomogiu/prime-agent/actions/runs/47027956257/job/143985473927) |
| Merged #3171, `45e8f497` | 3 failures at the same assertion | [Change job](https://github.com/yomogiu/prime-agent/actions/runs/47027956257/job/143985473794) |
| Parent of #3214, `12ca07e3` | 3 failures at the same assertion | [Before repair](https://github.com/yomogiu/prime-agent/actions/runs/47027956257/job/143985473821) |
| Merged #3214, `9c922d3c` | 3 passes | [After repair](https://github.com/yomogiu/prime-agent/actions/runs/47027956257/job/143985473489) |

The fork ran the unchanged `pa-daemon` library test on Ubuntu 24.04 with Rust 1.98.1 and each revision's checked-in Cargo.lock. The file containing the assertion had Git blob `30a2a8aabc526a75348e19ba46463707b8f02a2e` on all four revisions. Each failure was at line 403. Once the child had settled, the test expected the kernel-release probe to have fired once and observed zero calls. #3214 updated the test fixture to set the settled flag. This replay establishes a fixture incompatibility on merge. [Assertion in the parent](https://github.com/PrimeIntellect-ai/prime-agent/blob/1ff9d86e14b50b6fa50da02eae93053a642fca92/crates/pa-daemon/src/agent_engine/tests/rlm_children.rs#L403)

The PR job checked out `a74b6fb1`, a synthetic merge onto base `e75f59ef`. The test was absent from that tree. PR CI finished at 07:09:33 UTC on September 30, 2026. #3206 merged at 17:35:00 UTC, and #3171 at 17:35:09 UTC. A selector scoring the original PR head would be using future information if it named this test. The test was available for a selector scoring the final merge candidate. [Checkout log](https://github.com/PrimeIntellect-ai/prime-agent/actions/runs/36681245062/job/109776953106) · [Test file in the checked tree](https://github.com/PrimeIntellect-ai/prime-agent/blob/a74b6fb1cec1dde3e9a2fc9241cbeaae221e1764/crates/pa-daemon/src/agent_engine/tests/rlm_children.rs) · [PR that introduced the test](https://github.com/PrimeIntellect-ai/prime-agent/pull/3206) · [Introducing merge](https://github.com/PrimeIntellect-ai/prime-agent/pull/3171)

```sh
cargo +1.98.1 test --locked -p pa-daemon --lib agent_engine::tests::rlm_children::can_passivate_worker_mirrors_the_release_gates_and_adds_the_registry_rule -- --exact --nocapture
```

The workflow checks for the named test and the exact failure signature on the two affected trees. A green workflow means that each predicted outcome was reproduced. [Replay workflow](.github/workflows/settle-replay.yml)
