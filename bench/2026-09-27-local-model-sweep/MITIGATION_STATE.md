# gemma4 deep-context crash — mitigation state (2026-09-27)

## Root cause (measured, not inferred)

`amdgpu.lockup_timeout` defaults to **2000 ms**. Any single compute dispatch longer
than that has its queue killed:

    ring comp_1.1.1 timeout, signaled seq=5129218, emitted seq=5129221
    Starting comp_1.1.1 ring reset -> reset compute queue (1:1:1)
    ... 3rd reset failed -> GPU reset begin! -> MODE2 reset -> GPU reset(63) succeeded

Not memory. Not a bad shader. Not density. README:275's "dense models past ~53k"
framing is **wrong**.

## Evidence table — what actually survives

| Config | Density | ubatch | Deepest result | Ring timeouts |
|---|---|---|---|---|
| gemma4-moe Q4 | sparse | 2048 | CRASH | 63 + 2 MODE2 GPU resets |
| gemma4-moe Q4 | sparse | **512** | **166,660 OK** | **0** |
| gemma4-moe-q8 | sparse | 2048 | CRASH | 1 |
| gemma4-moe-q8 | sparse | **512** | **166,660 OK** | **0** |
| gemma4-dense Q4 | dense | 512 | client timeout @94,208 (52.6 tok/s) | 0 |
| gemma4-dense-q5 | dense | 512 | **DEVICE LOST @ ~92,160** | 1 |
| qwen3.8 / muse-glimmer | dense | 512 | OK | 0 |
| tiel-coder / qwen3.6 | sparse | 2048 | OK | 0 |

**ubatch 512 fixes sparse gemma4 (2 for 2). It is NOT sufficient for dense gemma4.**
That is why the kernel change is the primary fix, not the backup.

## Status of each mitigation

| # | Mitigation | State | Needs reboot |
|---|---|---|---|
| 1 | `amdgpu.lockup_timeout=2000,20000,2000,2000` | **STAGED, NOT APPLIED** | YES |
| 2 | ubatch 512 on gemma4 MoE sections | **ALREADY LIVE** (applied by phase3 as a measurement) | no |
| 2b | ubatch 512 on gemma4 dense sections | **ALREADY LIVE** (set before phase 2) | no |
| 2c | ubatch 512 on laguna / gpt-oss / mistral | **ALREADY LIVE** (shipped that way) | no |
| 3 | cap `ctx-size` for gemma4 dense (~49,152) | **NOT APPLIED — awaiting user's call** | no |
| 4 | gemma4 ignores `--thinking` (reasoning=auto) | **DIAGNOSED, NOT FIXED** | no |

## What `phase6-mitigations.sh` does (still unrun)

1. `cp -a /etc/default/limine` to a timestamped backup
2. insert `KERNEL_CMDLINE[default]+=" amdgpu.lockup_timeout=2000,20000,2000,2000"`
   directly after the existing `ttm.pages_limit` line
3. `sudo limine-update`, then **verify** the parameter reached /boot — aborts loudly
   with the rollback command if not
4. back up models.ini, pin every `gemma4*` section to ubatch 512 (mostly already true)
5. print rollback instructions. **Does NOT reboot.**

Rollback: `sudo cp -a /etc/default/limine.bak-<TS> /etc/default/limine && sudo limine-update`

Graphics ring stays at the 2000 ms default so the desktop still recovers fast; only
the compute ring gets 20 s.

## Constraints

- Run only after the benchmarks finish; leave the reboot to the operator.

So: run phase6 AFTER phase 7 completes, then hand over for the reboot.

## Post-reboot verification (not yet done, needs the reboot)

1. `cat /sys/class/drm/card1/device/mem_info_gtt_total` still ~105 GiB (sanity)
2. `cat /sys/module/amdgpu/parameters/lockup_timeout` should read `2000,20000,2000,2000`
3. Re-run the row that still fails: `gemma4-dense-q5` at target 120000. If the watchdog
   was the whole story it should now complete instead of losing the device.
4. If it STILL fails, the remaining lever is capping ctx-size (mitigation 3).

## Unproven / open

- 20 s is a guess. We know 2 s is too short; we have NOT measured the longest dispatch.
  If gemma4-dense-q5 still dies after the reboot, raise it further before concluding.
- gemma4 dense's prefill collapse (52.6 tok/s at 94k, >55 min projected for 167k) is a
  SEPARATE problem from the crash. The watchdog fix will not make it fast.
