# Prime Agent #3674 and the omitted pa-perf suite

The CI run for #3674 selected 223 of 228 Rust targets. All five omitted targets belonged to `pa-perf`. The PR changed the daemon session store. One omitted integration test, `sessions_load_through_the_product_store`, opens generated sessions with the daemon's own `SessionFile::open` and checks their IDs and entries. [PR selection summary](https://github.com/PrimeIntellect-ai/prime-agent/actions/runs/39246644050/job/118049060059) · [Shard manifest](https://github.com/PrimeIntellect-ai/prime-agent/actions/runs/39246644050/artifacts/12184254145) · [Test source](https://github.com/PrimeIntellect-ai/prime-agent/blob/e061c7ad99550d54942c4276fb3352602970c21c/crates/pa-perf/tests/corpus_verification.rs#L21-L39)

| Historical revision | Corpus verification suite | Fork job |
| --- | --- | --- |
| Parent of #3674, `ba119a481` | 10 passed | [Parent](https://github.com/yomogiu/prime-agent/actions/runs/47030121738/job/143992627678) |
| Merged #3674, `e061c7ad9` | 10 passed | [Change](https://github.com/yomogiu/prime-agent/actions/runs/47030121738/job/143992627480) |
| Merged #4046, `c755b3c63` | 9 passed | [Map repair](https://github.com/yomogiu/prime-agent/actions/runs/47030121738/job/143992627125) |

The session-store test body was byte-identical and passed on all three revisions. The entire integration test file was identical on the parent and change. An intervening PR removed the archive-policy test along with the archive feature. #4046 added the missing dependency entry to the CI selector. [Archive removal](https://github.com/PrimeIntellect-ai/prime-agent/pull/3657) · [Map repair](https://github.com/PrimeIntellect-ai/prime-agent/pull/4046)

This case measures whether a selector finds an omitted, relevant test. The replay provides no evidence of a regression in #3674. Each job ran the historical target on Ubuntu 24.04 with Rust 1.98.1 and the checked-out revision's lockfile. [Replay workflow](.github/workflows/omitted-corpus.yml)

```sh
cargo +1.98.1 test --locked -p pa-perf --test corpus_verification -- --nocapture
```
