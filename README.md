# Prime Agent Windows updater backtest

The existing staging test reached the regular-file flush introduced by PR #2622 when run on Windows in isolation. Its parent already failed in a different operation. The unmodified workspace first produced a comparable pair at the repair boundary we tested, where the test failed immediately before #3421 and passed on the merged fix. [Introducing PR](https://github.com/PrimeIntellect-ai/prime-agent/pull/2622) · [Repair PR](https://github.com/PrimeIntellect-ai/prime-agent/pull/3421)

| Historical revision | Original pa-core test target | Isolated updater test |
| --- | --- | --- |
| Parent of #2622, `3f0ec332` | [Compile error in pa-types](https://github.com/yomogiu/prime-agent/actions/runs/47026229300/job/143979703946) | [Failed opening the release directory, download.rs line 161](https://github.com/yomogiu/prime-agent/actions/runs/47026550325/job/143980770351) |
| Merged #2622, `7497e417` | [Same compile error](https://github.com/yomogiu/prime-agent/actions/runs/47026229300/job/143979703122) | [Failed flushing a regular file, download.rs line 399](https://github.com/yomogiu/prime-agent/actions/runs/47026550325/job/143980770645) |
| Parent of #3421, `6c695aab` | [Failed flushing a regular file, download.rs line 388](https://github.com/yomogiu/prime-agent/actions/runs/47026229300/job/143979703591) | Full test target ran |
| Merged #3421, `a942de95` | [Passed, one test executed](https://github.com/yomogiu/prime-agent/actions/runs/47026229300/job/143979703644) | Full test target ran |

The test name at all four revisions was `update::download::tests::stages_and_revalidates_a_release`. Each run used the source and assertions available at that revision. #2622 extended the test and #3421 added assertions about the install source. Every observed test failure occurred in the first staging call, which was already present in the parent of #2622. Both isolated failures reported Windows error 5. The backtraces identify different calls. [Parent test and directory open](https://github.com/PrimeIntellect-ai/prime-agent/blob/3f0ec332f33ffda317e069ef220e348d1ffe9adc/crates/pa-core/src/update/download.rs#L161) · [New file flush](https://github.com/PrimeIntellect-ai/prime-agent/blob/7497e417bf084dd3df62f930a26ef06292a844f1/crates/pa-core/src/update/download.rs#L399) · [Windows repair](https://github.com/PrimeIntellect-ai/prime-agent/blob/a942de95d4edd536dda4d5d4c23ed293df63e5dd/crates/pa-core/src/platform/fs.rs#L8)

For CI test-selection scoring, exclude #2622 from the count of previously passing tests that would have blocked a new regression. It can measure whether a selector identifies Windows staging as relevant and whether an analysis can distinguish two failures with the same OS error. #3421 provides a verified repair pair.

## Reproduce

Both Actions workflows use GitHub-hosted Windows Server 2025 x64 and Rust 1.98.1 MSVC. The repository replay checks out each exact upstream commit, verifies HEAD and runs the following command. It checks the named test result so a compile failure or zero matching tests yields a separate verdict. [Full replay workflow](.github/workflows/backtest-2622.yml)

```text
cargo +1.98.1 test --locked -p pa-core --lib update::download::tests::stages_and_revalidates_a_release -- --exact --nocapture
```

The two early builds stopped at the Unix-only `AsRawFd` import and `libc::tcflag_t` type in `pa-types/src/platform/terminal.rs`. The supplemental workflow copies the four original updater modules byte for byte into a small crate, including their unit tests. It checks the resolved external package versions and checksums against the historical Cargo.lock. Both workflows leave historical failures visible as failed jobs. [Isolated workflow](.github/workflows/isolated-updater.yml) · [Diagnostic harness](diagnostic/replay.py)

To repeat the recorded runs with the same workflow definitions, run these commands from an account with Actions access to the fork.

```sh
gh run rerun 47026229300 --repo yomogiu/prime-agent
gh run rerun 47026550325 --repo yomogiu/prime-agent
```
