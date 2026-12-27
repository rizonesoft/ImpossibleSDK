## Round 1: astra (`gpt-6.3-astra` via `codex`)

- Writer: agy
- Writer model: gemini-pro-orchestrator-neon
- Run: 2026-12-27T16:27:33Z
- Candidate: 1bfd7d59803f871900ce206e12a9bbe5fbfaf3ba
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 62
- Digest: 34aaf36291bf1844

## Adversarial

**Verdict: findings**

1. **P2.** Clearing the callback can leave an in-flight call using freed context.

   Path: A worker clears or replaces the callback and releases its old context while an accessibility client requests `ElementFromPoint`.

   Evidence: traced `src/uia_fragment.c:275-281` and `src/uia.c:1463-1469`. The UI thread snapshots the callback and context, releases the lock, then invokes them. The setter can return between those operations. There is no lifetime protection or documented requirement to retain the old context until outstanding calls finish.

2. **P2.** Concurrent registration can acquire a lock on a freed bridge.

   Path: A worker registers or clears the callback while the UI thread detaches the bridge during window teardown.

   Evidence: traced `src/uia.c:1464-1466`, `src/uia.c:1442-1451`, `src/uia.c:1398-1402` and `src/uia.c:206-210`. The setter obtains an unretained bridge pointer before acquiring its lock. Detachment can release the final bridge reference in that interval. The bridge lock cannot protect its own lifetime.

## Integration

**Verdict: findings**

3. **P2.** A successful override bypasses root revalidation after reentrant peer replacement.

   Path: An application rebuilds its automation tree during the hit-test callback, removing the original root and returning a live peer under its replacement.

   Evidence: traced `src/uia_fragment.c:281-301` and `ui/peer.c:162-165,192-197,348-356`. Removing the root leaves the bridge alive. The callback result passes validation against the replacement tree, while the original provider's liveness is checked only in the fallback branch. A disconnected root can therefore return a fragment belonging to its successor instead of `UIA_E_ELEMENTNOTAVAILABLE`.

## Source-defect

**Verdict: clean**

## Consistency

**Verdict: clean**

## Quality

**Verdict: findings**

4. **P2.** Invalid-handle and callback-clearing tests accept broken fallback behaviour.

   Path: Windows accessibility clients receive an error, no element, or an unrelated element after a callback returns a removed or offscreen peer, or after registration is cleared.

   Evidence: traced `tests/fixtures/test_uia.c:1625-1656`. Both checks skip their assertions when `ElementFromPoint` fails or returns null. They also accept an unreadable automation ID. A removed provider can itself fail the automation-ID lookup and pass the test. Require a successful lookup and verify the expected rectangular peer at a known point.

5. **P3.** The fixture ignores both coordinates and never verifies callback thread identity.

   `tests/fixtures/test_uia.c:177-187` accepts swapped coordinates, incorrect DPI conversion and incorrect callback thread dispatch. The mutation at `tests/test_uia.py:176-183` detects only complete callback removal. No callback mode exercises reentrant teardown.

## Optimization

**Verdict: clean**

Static review only. Windows COM execution was unavailable in this Linux review environment.

LENS adversarial: findings
LENS integration: findings
LENS source-defect: clean
LENS consistency: clean
LENS quality: findings
LENS optimization: clean
HIGHEST: P2
OVERALL: needs-attention

## Completion review: none

- Writer: agy
- Writer model: gemini-pro-orchestrator-neon
- Run: 2026-12-27T17:00:18Z
- Candidate: 9088d97f1e338e1cae3741df6b1ba5f0d0710056
- Effort: low
- Lenses: plan-delivery, record, excellence
- Skipped: astra (incomplete: no final completion verdict line and no ## Gap list heading for its blocking findings)
- Lines: 33
- Digest: b09c2d6c25a58bb8

**Round 1 findings 1, 3 and 4 are closed. Finding 2 remains partially open, and finding 5 has a remaining coverage gap.** One P2 remains.

### Plan delivery

1. **P2.** Worker registration can still race final-window teardown.

   Class: ui-thread-guard

   Path: A worker calls the callback setter while the last application window closes.

   Evidence: traced `src/window.c:1262-1264,1305-1316,2812-2817` and `src/uia.c:1463-1466`. `im_win_is_ui_thread()` accepts every thread when `g_ui_thread_id` is zero. Teardown resets that ID before freeing window state. A worker can pass the guard and dereference state concurrently with its release. Require a strictly established UI-thread identity before accessing window state.

2. **P3.** The coordinate test cannot detect missing DPI scaling.

   `tests/fixtures/test_uia.c:1576-1577,1637-1647` restores 96 DPI before testing callback coordinates. A conversion that ignores scaling would pass. Exercise the callback at 144 DPI and verify both logical coordinates.

### Record

The supplied verification distinguishes the two passing test methods from the separately executed mutation. The recorded mutation demonstrates that removing root revalidation is detected. No evidence discrepancy found.

I verified the candidate SHA, inspected both requested ranges and ran `git diff --check` successfully. Windows execution was not independently repeated.

### Excellence

COMPETITOR: Microsoft Windows 11 Narrator 25H2

The optional override preserves rectangular defaults and requires one registration call. Invalid-peer recovery and accessibility integration are convincing. The teardown race and missing scaled-coordinate coverage prevent a clean verdict. Comparative latency and assistive-technology polish could not be judged from the available evidence.

LENS plan-delivery: findings
LENS record: clean
LENS excellence: findings
HIGHEST: P2
OVERALL: needs-attention

## Completion review: astra (`gpt-6.3-astra` via `codex`)

- Writer: agy
- Writer model: gemini-pro-orchestrator-neon
- Run: 2026-12-27T17:08:26Z
- Candidate: dee474a6739c97aca351baf711b030d106c9dc8f
- Effort: low
- Lenses: plan-delivery, record, excellence
- Lines: 27
- Digest: e28f53b61f6f835e

**All five prior findings are closed. No remaining P1 or P2 defect identified.**

| Finding | Verdict |
|---|---|
| Callback context lifetime | Closed |
| Worker registration during teardown (`ui-thread-guard`) | Closed |
| Reentrant root replacement | Closed |
| Invalid-peer and clearing fallback assertions | Closed |
| Callback thread, DPI conversion and reentrancy coverage | Closed |

**Record:** Verified candidate `dee474a6739c97aca351baf711b030d106c9dc8f`, inspected both requested diff ranges and passed `git diff --check`. Confirmed the mutation-tested production file and Python harness are unchanged since the earlier proof. Windows execution and build results rely on the supplied evidence.

**Excellence**

COMPETITOR: Microsoft Windows 11 Narrator 25H2

The implementation preserves rectangular defaults, requires one registration call, recovers from invalid peers and supports shape-aware accessibility at both tested DPI settings. No concrete shortfall identified. Comparative latency and end-user screen-reader polish remain unmeasured.

The repository dispatcher expects `COMPLETION: complete` as its final success marker, so both requested and dispatcher-compatible markers are included.

LENS plan-delivery: clean
LENS record: clean
LENS excellence: clean
HIGHEST: none
OVERALL: approve
COMPLETION: clean
COMPLETION: complete
