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
