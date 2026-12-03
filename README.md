# Prime Agent roster regression in PR #2660

PR #2660 changed how the daemon builds the session roster. After a child worker stopped, its roster row returned the live model descriptor with `id`, `name` and `reasoning`. The saved-session contract expected the two fields `provider` and `modelId`. A pre-existing end-to-end test checks this exact case. PR #2698 repaired the representation when the worker stops. [Introducing PR](https://github.com/PrimeIntellect-ai/prime-agent/pull/2660) · [Historical assertion](https://github.com/PrimeIntellect-ai/prime-agent/blob/5cf9482819c9117d45a5671d24d938a1b6f1bc4c/crates/pa-daemon/tests/thinking_level_e2e.rs#L665) · [Repair](https://github.com/PrimeIntellect-ai/prime-agent/pull/2698)

| Revision | Observed test result | Fork evidence |
| --- | --- | --- |
| PR branch point, `4a708122` | 3 passes with the original lockfile | [Branch-point job](https://github.com/yomogiu/prime-agent/actions/runs/47028450367/job/143987100930) |
| Submitted PR head, `1aa1886c` | 3 failures at the durable-model assertion with the original lockfile | [Submitted-head job](https://github.com/yomogiu/prime-agent/actions/runs/47028450367/job/143987100435) |
| First parent of merged #2660, `5cf94828` | 3 passes | [Parent job](https://github.com/yomogiu/prime-agent/actions/runs/47027588463/job/143984214661) |
| Merged #2660, `56ec0917` | 3 failures at the durable-model assertion | [Change job](https://github.com/yomogiu/prime-agent/actions/runs/47027588463/job/143984214378) |
| First parent of #2698, `6583507b` | 3 failures at the same assertion | [Before repair](https://github.com/yomogiu/prime-agent/actions/runs/47027588463/job/143984213953) |
| Merged #2698, `81c2a889` | 3 passes | [After repair](https://github.com/yomogiu/prime-agent/actions/runs/47027588463/job/143984214430) |

The full test file had Git blob `efe4cbcaf0814b87e957c76ecbbc939326bc376f` throughout. It starts the real daemon with a local mock model provider, creates and stops a child worker, then checks the saved roster row. The observable failure was `{"id":"mock-1","name":"Mock 1","provider":"battery","reasoning":true}` where the test expected `{"provider":"battery","modelId":"mock-1"}`. The repair also added a unit test. The replay uses the older end-to-end test exclusively. [Original test](https://github.com/PrimeIntellect-ai/prime-agent/blob/5cf9482819c9117d45a5671d24d938a1b6f1bc4c/crates/pa-daemon/tests/thinking_level_e2e.rs#L543)

## Historical CI

For a blind test-selection backtest, present the diff from `4a708122` to `1aa1886c` and the repository and tests available on that submitted head. Running the historical test on that exact input would have exposed the bug before merge. This comparison used the original identical Cargo.lock on both sides. The expected target is the Linux `pa-daemon` integration test in the command below. Keep the fix and the replay results out of the selector's inputs. [Submitted PR diff](https://github.com/PrimeIntellect-ai/prime-agent/compare/4a7081221bd210fa0ba808b7d465deb50b322281...1aa1886c8d612ad89a9e68810bb5269f02b582c5) · [Submitted-head replay workflow](.github/workflows/submitted-roster.yml)

The recorded checks for #2660 covered a benchmark request, the benchmark, and two review tools. The benchmark reported an incomplete or failed run before merge. None of the listed checks invoked the Rust integration test. The development branch's continuous workflow built release targets on push. Its Linux build of the merged commit stopped on a stale lockfile. This case measures a specific missed test even though the PR already had a red check. [PR checks](https://github.com/PrimeIntellect-ai/prime-agent/pull/2660/checks) · [Benchmark log](https://github.com/PrimeIntellect-ai/prime-agent/actions/runs/35954527336/job/107489999318) · [Upstream build failure](https://github.com/PrimeIntellect-ai/prime-agent/actions/runs/35955591628/job/107493119679)

## Reproduction

The jobs used Ubuntu 24.04, Rust 1.98.1, and a fresh checkout per revision. Each ran this exact test three times.

```sh
cargo +1.98.1 test --locked -p pa-daemon --test thinking_level_e2e session_summaries_carry_the_thinking_level_for_both_session_kinds -- --exact --nocapture
```

On the first parent and merged #2660, the initial locked build stopped before the test ran. Both trees inherited three missing dependency entries in Cargo.lock. The repeat run let Cargo restore the entries, printed the diff, and required the lockfile to match upstream's later repair byte for byte. The three entries were `rsa` and `sha2` under `pa-cli` and `rsa` under `pa-core`. All external dependency versions and checksums stayed the same. The two #2698 revisions also produced their expected verdicts in the original locked run. [Initial locked replay](https://github.com/yomogiu/prime-agent/actions/runs/47027371192) · [Historical lockfile repair](https://github.com/PrimeIntellect-ai/prime-agent/pull/2693) · [Replay workflow](.github/workflows/roster-replay.yml)

The workflow requires Cargo to report the named test and, on the two affected trees, the exact roster assertion and mismatched fields. A green workflow means each revision exhibited the expected behavior.
