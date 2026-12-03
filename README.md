# Blind CI test selection on two historical PRs

The path selector and GPT-6.2-Sol both caught the known failure in #3441. Both missed the roster assertion in #2660. Adding the model's selections to the path plan found zero additional known failures. Both selected the identical three daemon targets on #2660. On #3441 the model added one installer target, which passed all 19 tests in 0.314s and 0.466s when appended to the warm path job. [Frozen protocol](PROTOCOL.md) · [Frozen rankings](https://github.com/yomogiu/prime-agent/commit/1bbcccd) · [Timings and assertion results](measurements.json)

| Submitted PR | Path choices, in order | Model choices, in order | Known assertion |
| --- | --- | --- | --- |
| #2660 | daemon library, protocol breadth, roster walk | roster walk, daemon library, protocol breadth | Neither plan ran \`thinking_level_e2e\`. A previous fork replay of the exact submitted commit demonstrated the failure three times. [Positive control](https://github.com/yomogiu/prime-agent/actions/runs/47028450367) |
| #3441 | release workflow, changelog fold, Kitty key release | release workflow, installer platform map, changelog fold | All six jobs ran the unchanged Python changelog suite. Each reported the exact old-path assertion and the new version-pinned link. [Replay](https://github.com/yomogiu/prime-agent/actions/runs/47119824726) |

**Cold GitHub job seconds.** Each observation covers one freshly provisioned Ubuntu 24.04 runner from job start to finish, including checkout, setup, compilation, tests and artifact upload. Queue wait and model inference are excluded. All suites ran even after the expected failure. The within-job command timing for the extra suite above isolates its marginal cost from independent runner variation.

| PR | Path only, two jobs | Model only, two jobs | Path plus model, two jobs |
| --- | --- | --- | --- |
| #2660 | 170s, 188s | 171s, 165s | Same plan as path |
| #3441 | 116s, 158s | 111s, 98s | 116s, 139s |

The two recorded model calls took 17.3s and 14.8s outside Actions, including CLI overhead. Both used high reasoning. With the shared inventories prepared, the path ranking alone took 0.012s and 0.024s locally (medians of seven runs). [Daemon prediction and usage](inputs/A/prediction.json) · [Release prediction and usage](inputs/B/prediction.json)

## Interpretation

This is top-three target selection at a fixed target count. The deterministic baseline is a filename and directory ranking, distinct from Prime Agent's historical checks. The historical #2660 checks omitted the daemon integration test. The #3441 Rust workflow already selected all three Rust targets that appeared in this experiment, while its Python packaging step omitted the changelog suite. The additional installer check above is incremental relative to this experiment's path baseline. [Original #2660 checks](https://github.com/PrimeIntellect-ai/prime-agent/pull/2660/checks) · [#3441 historical selection](https://github.com/yomogiu/prime-agent/blob/f453940/selections/3441.json)

Each model session saw only the anonymized submitted patch and the base-era inventory. The two choices were committed before the scoreboard ran. The daemon catalogue included the exact roster assertion name. The release catalogue listed the changelog suite but its inherited Python methods were absent from the name index. Cargo unit targets were indexed at whole-library or binary level. The experimental baseline was designed after the two known failure cases were identified. These two cases and single scored prediction per case do not estimate general recall or cost savings.

The initial model recorder rejected its startup warning before retaining any scored predictions. A synthetic probe identified the warning, then new ephemeral sessions received the same frozen inputs. No candidate rankings or CI outcomes from that attempt were reviewed. The scored event logs contain no tool actions.

The first daemon replay lacked \`uv\` and \`PI_PACKAGE_DIR\`, causing an unrelated Python kernel setup failure in the daemon library. Its four timings are excluded. Both orders were rerun twice with the historical kernel bootstrapped from the submitted source. All selected daemon tests passed in the corrected runs. Release jobs used the original, successful setup. [Initial replay](https://github.com/yomogiu/prime-agent/actions/runs/47119824726) · [Daemon replay](https://github.com/yomogiu/prime-agent/actions/runs/47120506850)
