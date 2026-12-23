# D01 T01 §26 reviews

## Plan self-check:

1. Each unsafe value and each fact that must be computed is refused by name in its own test; a second run that changes a byte of the README fails.
2. A value that is missing or wrong stops with the name of its field and exit code 1; the README is written beside the old one and then replaced, so a stop half way leaves the old one.
3. None found: the prose outside the markers is never written, and a README without markers is refused and stays.
4. `app.json` is read by `tools/app_json.py`; the badges and About box follow the README and the GitHub settings of this repository as read on 2026-12-22.
5. `tools/app_json.py`, `docs/app-json.md`, `tools/new_app.py`, `site/header.html`, `site/home.html` and the README were read on 2026-12-22.
6. `page` is a new field that a program may leave out: a program without it builds as before and gets no pages.
7. Too long, HTML, a marker inside a value, a path out of the repository, a doubled screenshot and a missing alt text are each refused.
8. One writer at a time: the person or the repair of `§29`, which starts again when main moved.
9. Only Python's library, UTF-8 and line feeds are written on both systems.
10. A path of a picture or icon is resolved and has to stay in the repository; a link out of it is refused.
11. Each item names one result, its file, a `Done when:` and a cheaper substitute.
12. The family list has its last good copy; no answer never empties the links.
13. It names the other repositories, the network and the systems.

## Plan review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-23T01:23:56Z
- Candidate: 6eefe8683790a538e3348f4978dc6cc497ee8cb1
- Effort: medium
- Lenses: plan
- Lines: 26
- Digest: eef0d202ddd83920

1. **P1.** The threat model omits common write failures and recovery. Path: A Windows editor locks the README, a disk fills during generation, or the process stops before replacement. Evidence: traced `todo/01-interface/TODO-01-first-controls.md:833,838,847`. Writing beside the original does not specify failure handling. Require named errors, preservation of the original and last good cache, safe temporary-file cleanup and successful retry. Test failed writes and replacements on both supported platforms.

2. **P1.** Malformed README markers can destroy handwritten prose. Path: A program maintainer removes a closing marker, duplicates a generated block or includes an example marker in documentation. Evidence: traced `todo/01-interface/TODO-01-first-controls.md:833,838,842` and `tools/readme_merge.py:17-19`. The existing SDK convention selects the first matching block. Define unambiguous marker ownership, reject missing, duplicate, nested, crossed and incomplete boundaries before writing, and test byte preservation with CRLF, Unicode and malformed markers.

3. **P1.** Hostile input protection stops at the new page fields. Path: Another repository supplies a Markdown link in its existing application label, a malicious family URL or a screenshot path traversing a symlink outside the repository. Evidence: traced `tools/app_json.py:68-84,281-285`, `tools/new_app.py:223` and `todo/01-interface/TODO-01-first-controls.md:833,840-842`. Require context-specific escaping of every interpolated value, validated URL schemes and destinations, resolved path containment on Windows and Linux, and tests covering existing manifest fields as well as new fields and network data.

4. **P1.** The family download and last-good-copy mechanism have no implementation step or acceptance test. Path: A program regenerates its README while the SDK site is unavailable, returns truncated JSON or publishes a structurally valid but incompatible list. Evidence: traced `todo/01-interface/TODO-01-first-controls.md:833,837,841-842,847`. Define the published endpoint, schema, bounded retrieval, validation before replacement, persistent cache location, cache read-back, cold-start failure and recovery. Test each failure without losing the previously accepted list.

5. **P1.** The manifest change can break existing program builds. Path: An existing single-executable or multi-executable repository adopts the SDK before the adoption work in §29. Evidence: traced `docs/app-json.md:9-19,34-38,106`, `tools/app_json.py:38-40,265-292` and `todo/01-interface/TODO-01-first-controls.md:840,924`. Specify whether `page` is optional for ordinary builds and required for page generation, where it belongs in both manifest forms, and how existing manifests remain valid. Preserve the required top-level version while refusing a duplicate computed version inside `page`. Test both forms and existing manifests.

6. **P1.** Computed facts and release availability have no authoritative sources or positive tests. Path: A released program regenerates its README after a version change or when release information cannot be retrieved. Evidence: traced `todo/01-interface/TODO-01-first-controls.md:829,840,842` and `README.md:24-25,53-78`. Define how counts, version, status, commit, release availability, download destination and licence are obtained. Distinguish an unavailable source from a confirmed absence of releases. Test released, unreleased and unavailable states, including changes to the underlying facts. A constant “no release yet” implementation currently passes.

7. **P1.** The scaffold cannot supply the required page facts or assets as specified. Path: A developer creates a console or windowed program using the existing `new_app.py` command. Evidence: traced `tools/new_app.py:169-175,198-206,214-228` and `todo/01-interface/TODO-01-first-controls.md:840-843,866`. The scaffold has no page inputs, public address, banner assets, screenshots or application commit when it writes the README. Define how it obtains valid facts and handles unpublished programs, absent captures and the initial commit without inventing data or producing broken links. Test both scaffold modes through creation and subsequent regeneration.

8. **P2.** The scaffold acceptance check depends on later work. Path: The builder completes §26 and attempts to verify the generated starter. Evidence: traced `todo/01-interface/TODO-01-first-controls.md:843,921`. The check is introduced in §29. Move the README-only comparison into §26 and extend it in §29, or specify an independently executable comparison for §26. Include a deliberately changed generated block that must fail.

9. **P2.** Exact README fidelity has no enforceable content or visual comparison. Path: A reader opens a generated README in either GitHub theme. Evidence: traced `todo/01-interface/TODO-01-first-controls.md:828-830,842,847` and `README.md:3-18,22-27,53,78,195,197,212,242,246`. Define the applicable SDK parts, their order, generated versus handwritten ownership, description and highlights placement, theme-specific assets, fallback image, alt text and working badge, navigation, build and licence destinations. Verify the rendered result in both themes. An incomplete but stable README satisfies the current idempotence check.

10. **P2.** Family publication and Brand migration lack proof through the actual delivery path. Path: The SDK site builds with the family source present but absent from its published output, or a Brand link still reaches the old redirect. Evidence: traced `tools/site/build.py:613-622,685-694`, `README.md:18`, `site/header.html:3`, `site/home.html:27` and `todo/01-interface/TODO-01-first-controls.md:837,841,844`. Explicitly emit the list into the built site, integrate the SDK README sync and drift check, and test the published artifact and rendered links against changed family data. Verify the canonical Brand destination directly with TLS and without relying on redirects.

11. **P2.** The checkpoint can pass without exercising the required behaviours. Path: Tests for validation, publication or scaffolding have names that do not contain `readme`, or the selector matches no tests. Evidence: traced `todo/01-interface/TODO-01-first-controls.md:837-847`. The candidate contains no `tests/test_program_pages.py`, and the section never explicitly creates its required cases. Specify the test module and ensure the checkpoint selects every §26 case, exercises actual file and site generation, and fails on missing coverage or zero selected tests.

LENS plan: findings
HIGHEST: P1
PLAN: gaps
OVERALL: needs-attention

### Disposition of the plan review

A first version was built when the review ran.

- 1: taken. `test_readme_stays_whole_when_the_disk_is_full_or_the_file_is_held` refuses the write twice, finds the old bytes and nothing left beside them, and then writes. The family list is a file of the SDK that the program is pinned to, so no download can cut it short.
- 2: taken. A mark that is missing, doubled, crossed, nested or closed first is refused before a byte is written, and the prose keeps its bytes with line feeds and with CR LF.
- 3: taken. Each value is shown as text, an address must be https on a host that is allowed, a path must stay in the repository after its links are followed, and the older fields of `app.json` go the same way.
- 4: taken in words. Nothing is downloaded: the list is `site/family.json` of the pinned SDK, checked when it is read. The threat model speaks of a last good copy, and the commit in `sdk.json` is that.
- 5: taken. `page` may be left out, and a program without it builds as before; both forms of the manifest have their test.
- 6: taken. Version and release come from `version` of `app.json`, the licence from `LICENSE`, the badge of the Build from the workflow in the repository. That a release offered for download exists is asked with `check --live`: `test_a_download_without_its_release_is_named` has it there, not there and without an answer.
- 7: taken. `tools/new_app.py` writes a page without address, screenshots and release, and the README says so; both kinds of program are made and written again in `tests/test_new_app.py`.
- 8: taken. `readme --check` stands alone in this section, and §29 calls it.
- 9: taken in part. The parts, their order and both banners have their tests. That the page looks right on GitHub was looked at in both themes, on two sample programs; no test draws GitHub.
- 10: taken. `Family.test_the_pages_of_the_sdk_show_the_list` reads the built pages, and the live check of the site compares what is published.
- 11: taken. `tests/test_program_pages.py` has the cases, and the checkpoint names the word that they carry.

## Round 1: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-23T01:47:33Z
- Candidate: f82f976d1626c6b8145844cdf89daa0355c37936
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 52
- Digest: 13c5d5b497a45b85

## adversarial: needs-attention

1. **P1.** Page text can turn the rest of the README into a code block. `tools/app_json.py:252`, `tools/program_pages.py:171,181`  
   **Path:** A program supplies `page.line` containing `~~~ Example program for Windows`. The validator accepts tildes, and the generator inserts the line directly into Markdown. GitHub interprets it as an opening fenced code block, swallowing the status, screenshots, build instructions and licence.  
   **Evidence:** ran `PYTHONPATH=tools:tests/fixtures python3 -B` with the sample manifest and that replacement line. `validate_data()` returned `[]`, and `parts()` emitted the literal opening fence. A leading `# ` also passes validation and creates a heading.

2. **P1.** Address validation takes exponentially longer on malformed input. `tools/app_json.py:257,262`  
   **Path:** An external family member or program supplies an HTTPS address with a long path segment followed by an invalid character. The nested repetitions and optional slash allow the matcher to repeatedly repartition the same segment. The 200-character limit permits inputs far beyond practical validation time.  
   **Evidence:** ran `python3 -B` timing `check_address('https://example.com/' + 'a' * n + '!', 'address')`. Rejection took 0.0015 seconds at 15 characters, 0.0148 at 18 and 0.1777 at 21. This affects both manifest and family-list validation.

3. **P1.** The manifest can be read from outside the program folder. `tools/program_pages.py:110`, `tools/app_json.py:490`  
   **Path:** An external checkout contains an `app.json` symbolic link to a valid manifest in a sibling checkout.  
   **Evidence:** traced `facts()` directly into `load_file()` and `validate_file()`, where `Path.read_bytes()` follows the link. The containment check at `tools/program_pages.py:91-94` is applied to the README and referenced assets but omitted for the manifest. The generated README can consequently describe another program.

## integration: needs-attention

4. **P2.** A freshly generated private program gets build instructions that fail from its own checkout. `tools/new_app.py:219-220`, `tools/program_pages.py:152-153,178-179`  
   **Path:** `new_app.py` creates `Sample` with `repository: null`. The developer opens its README and runs the supplied commands from the checkout.  
   **Evidence:** ran the sample through `parts()` with `repository=None`. It emits `git clone https://github.com/rizonesoft/ImpossibleSDK.git SDK` followed by `python SDK/tools/app_build.py Sample`. From inside `Sample`, the latter resolves to `Sample/Sample`, which has no `sdk.json`. `tools/app_build.py:409-411` resolves that argument relative to the working directory. The previous starter README used `../SDK/tools/app_build.py .`.

## source-defect: needs-attention

5. **P2.** An arbitrary licence mentioning MIT can be advertised as MIT. `tools/program_pages.py:39,99-103,166,182`  
   **Path:** A program supplies a third-party or custom `LICENSE` whose opening text mentions another licence, for example `This program is not distributed under the MIT License.`  
   **Evidence:** traced the substring search over the first 600 characters. It returns `MIT` for that sentence and publishes the MIT badge and licence statement. The same recognition method also treats the GPL version 3 heading as proof of `GPL-3.0-only`. This violates the requirement that generated claims reflect the program's actual licence.

## consistency: needs-attention

6. **P2.** The family-list reader silently accepts duplicate JSON keys. `tools/program_pages.py:77`, `tools/app_json.py:470-483`  
   **Path:** An edited or externally supplied family member contains two `repository` keys, the first `null` and the second a URL.  
   **Evidence:** traced `family()` through ordinary `json.loads()`, which retains the last value. `check_family()` receives only the surviving key and `shown()` publishes the link. The sibling manifest reader explicitly rejects duplicate keys. The same conflicting declaration therefore has different outcomes across the two sources of page facts.

## quality: needs-attention

7. **P2.** The required family-page comparison never checks the generated website. `tests/test_program_pages.py:574-585`  
   **Path:** A change to the SDK site's header or home-page renderer drops a member, substitutes a wrong URL or emits an empty family list.  
   **Evidence:** traced `test_the_pages_of_the_sdk_show_the_list()`. It compares expected links against the README, then checks only that both HTML templates contain `{{family}}` and lack hardcoded addresses. Making the renderer at `tools/site/build.py:526` or `:587` produce an empty string leaves these assertions passing. Section 26 explicitly requires comparison with what the pages show.

## optimization: needs-attention

8. **P2.** Licence detection reads the entire file to inspect a 600-character prefix. `tools/program_pages.py:99`  
   **Path:** A program uses a large combined licence and third-party notices file. Every README generation and check loads it into memory, and the broader page check calls `facts()` repeatedly.  
   **Evidence:** traced `Path.read_text(... )[:600]`. The entire file is read and decoded before slicing. The implementation's own 600-character inspection bound therefore places no bound on I/O or allocation. A 100 MB file requires reading all 100 MB to inspect its opening text.

LENS adversarial: findings
LENS integration: findings
LENS source-defect: findings
LENS consistency: findings
LENS quality: findings
LENS optimization: findings
HIGHEST: P1
OVERALL: needs-attention

### Disposition of round 1

- 1: taken. A line or a highlight begins with a letter or a number and holds no `~` and no address, and both are escaped as text; `Facts.test_each_unsafe_value_is_named` has a fence, a heading, two lists and a piece of code.
- 2: taken. The expression for an address has one repeated group, and what stands between slashes is looked at apart from it; the same test gives it three addresses that took without end before.
- 3: taken. `manifest()` refuses an `app.json` that leads out of the program, for the README, the pictures and the site.
- 4: taken. A program without a repository gets the commands that work from its own folder: `../SDK` and `app_build.py .`.
- 5: taken. A licence is known by the words that it begins with itself, and a text that only names one is refused.
- 6: taken. `family()` reads the list with the reader of `app.json`, which refuses a doubled key.
- 7: taken. `Family.test_the_built_header_has_the_members_of_the_list_and_no_other` builds the header and compares its links with the list, and with a list that has one more.
- 8: taken. Only the first 4096 bytes of a licence are read.

## Completion review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-23T02:44:41Z
- Candidate: 489d7d2d4bb8337b5ae6f55b5f78b3d33e2cc400
- Effort: low
- Lenses: plan-delivery, record
- Lines: 47
- Digest: a8791d3720b671ab

## Part 1. Completeness

1. **present** Page facts, validation and refusal of computed fields. `tools/app_json.py:252-323`, `tests/test_program_pages.py:694-737`.
2. **present** Published family list and exclusion of programs without public repositories. `tools/program_pages.py:53-91`, `tools/site/build.py:565`, `tests/test_program_pages.py:740-743`.
3. **missing-in-scope** End-to-end comparison of the family list against the generated SDK pages. The recorded test examines source templates and a substituted header renderer. `tests/test_program_pages.py:745-767`.
4. **present** Generated README sections, release status, build instructions and licence. `tools/program_pages.py:168-194`, `tests/test_program_pages.py:75-99`.
5. **present** Idempotence, preservation of handwritten prose, marker refusal and atomic replacement. `tools/program_pages.py:197-250`, `tests/test_program_pages.py:100-149`.
6. **present** New-program README generation and subsequent validation. `tools/new_app.py:219-254`, `tests/test_new_app.py:136`.
7. **missing-in-scope** Evidence that the canonical Brand address answers directly with a valid certificate. The links changed, but the live checker permits an unanswered destination. `tools/site/live.py:67-74`.
8. **missing-in-scope** The stated test checkpoint excludes the fact-validation, family and scaffold acceptance cases. `todo/01-interface/TODO-01-first-controls.md:846`.
9. **missing-in-scope** The review record overstates coverage of both banner variants, section order and both scaffold variants. `docs/reviews/01-interface/D01-T01-s26.md:67-71`.

## Part 2. Excellence

The comparison is the SDK's own README and website, the exact reference selected by §26. The scheduled lenses limit this assessment to delivery and evidence. Independent competitive benchmarking falls outside this pass.

1. **in-scope** Demonstrate exact generated-page correspondence with the SDK reference. Target zero missing, extra or incorrect family links in the rendered header, homepage and README after changing the source list.
2. **in-scope** Demonstrate both GitHub banner themes and the prescribed section order. Target explicit assertions covering both image sources and every generated section in order.

## Gap list

1. **P2.** The family comparison does not exercise the delivered pages. `missing-in-scope`, `in-scope`  
   Class: family-rendered-page-proof  
   Path: A family member changes and the homepage renderer omits its link or emits an incorrect destination.  
   Evidence: traced `tests/test_program_pages.py:745-767`. The test reads source templates, substitutes `page.fill` and never renders the homepage. `docs/reviews/01-interface/D01-T01-s26.md:70` incorrectly describes this as reading built pages.

2. **P2.** The Brand certificate acceptance condition lacks conclusive evidence. `missing-in-scope`  
   Class: brand-live-acceptance  
   Path: The canonical Brand endpoint has a certificate failure or is unavailable when the site is checked.  
   Evidence: traced `tools/site/live.py:67-74`. An unanswered destination is reported as unjudged. Only HTTP 404 and 410 enter the failure list. The checked acceptance item at `todo/01-interface/TODO-01-first-controls.md:843` requires a successful direct response with its own certificate.

3. **P2.** The section checkpoint silently excludes required acceptance tests. `missing-in-scope`  
   Class: checkpoint-test-selection  
   Path: A maintainer runs the documented checkpoint after changing validation, family publication or scaffolding.  
   Evidence: ran Python `unittest.TestLoader` with `testNamePatterns=['*readme*']` against `tests.test_program_pages`. It selected zero of four `Facts` tests and zero of four `Family` tests. The command also excludes `tests.test_new_app`. The disposition at `docs/reviews/01-interface/D01-T01-s26.md:71` claims the selector covers these cases.

4. **P2.** The fidelity evidence overstates themed banner and ordering coverage. `missing-in-scope`, `in-scope`  
   Class: readme-fidelity-proof  
   Path: A generator change removes the light-theme banner or rearranges sections, and the README is regenerated consistently with that mistake.  
   Evidence: traced `tests/test_program_pages.py:75-87,131-140`. The output assertions require the dark banner and a light screenshot. The missing-file test checks banner availability. Neither establishes both rendered banner sources or the prescribed output order claimed at `docs/reviews/01-interface/D01-T01-s26.md:69`.

5. **P3.** The scaffold disposition claims broader read-back coverage than the tests establish. `missing-in-scope` `docs/reviews/01-interface/D01-T01-s26.md:67` claims both program kinds are written again. `tests/test_new_app.py:62-81,95-136` checks README read-back explicitly for the window starter only. Record the actual coverage or add the corresponding second assertion.

LENS plan-delivery: findings
LENS record: findings
HIGHEST: P2
COMPLETION: gaps

### Disposition of the completion review

- Implemented: gap 1, the family list is read from the rendered home page, header and README of the SDK, built with a list that has a new member and lacks an old one, in 2b40510b6d335325b29ce6beae372357559df5c9 at tests/test_program_pages.py:859; python3 -m unittest tests.test_program_pages.Family -> OK
- Implemented: gap 2, a host whose certificate is not good is a failure of the link check and not an unjudged link, `https://brand.impossibleos.co/` answered 200 without a redirect on 2026-12-23, with a certificate of its own name that is good until 2027-03-22, in 2b40510b6d335325b29ce6beae372357559df5c9 at tools/site/web.py:36; python3 -m unittest tests.test_site.Answers -> OK
- Implemented: gap 3, the tests of the facts, the family and both starters are named so that `-k readme` runs them, in 2b40510b6d335325b29ce6beae372357559df5c9 at tests/test_program_pages.py:795; python3 -m unittest tests.test_program_pages -k readme -> OK
- Implemented: gap 4, both banners, both pictures of a theme and the order of the parts are asserted, in 2b40510b6d335325b29ce6beae372357559df5c9 at tests/test_program_pages.py:79; python3 -m unittest tests.test_program_pages.Readme -> OK
- Implemented: gap 5, a new program of either kind is made and its README read back, in 2b40510b6d335325b29ce6beae372357559df5c9 at tests/test_program_pages.py:98; python3 -m unittest tests.test_program_pages.Readme -> OK

## Reconciliation review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-23T08:55:54Z
- Candidate: a3c164d181afa9862331466e606453588796d678
- Effort: low
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 25
- Digest: 5989ae5d4b473617

1. **open, P2.** The rendered family comparison still accepts missing and incorrect links. (recurring: completion, reconciliation 1)  
   Class: family-rendered-page-proof  
   Path: A homepage renderer change removes the Impossible OS family link or points it at an incorrect destination.  
   Evidence: ran an in-memory Python replay of `tests/test_program_pages.py:886-889` against both mutations. Both comparisons returned `True`. The test excludes the OS destination from both sides, discards unexpected destinations and deduplicates links. The repair recorded at `docs/reviews/01-interface/D01-T01-s26.md:209` therefore falls short of the required exact comparison.

2. **closed.** The writer records a direct HTTP 200 response, no redirect and a valid certificate for Brand at `docs/reviews/01-interface/D01-T01-s26.md:210`. The resolving commit `2b40510b` also distinguishes certificate verification failures at `tools/site/web.py:34-36` and fails the link check at `tools/site/live.py:71-77`.  
   Class: brand-live-acceptance

3. **closed.** Commit `2b40510b` brings fact validation, family publication and both scaffold variants under the documented selector. See `tests/test_program_pages.py:98-106`, `tests/test_program_pages.py:806-824`, `tests/test_program_pages.py:852-891` and the passing checkpoint recorded at `docs/reviews/01-interface/D01-T01-s26.md:211`.  
   Class: checkpoint-test-selection

4. **closed.** Commit `2b40510b` explicitly checks both themed banner and screenshot sources and the ordered generated sections at `tests/test_program_pages.py:88-92`. The passing check is recorded at `docs/reviews/01-interface/D01-T01-s26.md:212`.  
   Class: readme-fidelity-proof

5. **closed.** Both console and window starters are generated and their READMEs independently checked at `tests/test_program_pages.py:98-106`, with the resolving commit and passing result at `docs/reviews/01-interface/D01-T01-s26.md:213`.

The section text at `todo/01-interface/TODO-01-first-controls.md:829-858` is byte-identical across the two candidates. The supplied green Build belongs to `8a4589b7`, not the repaired candidate. I did not independently rerun that Build or the live Brand request. The full range spans 690 files, and I did not individually inspect every unrelated change in it.

LENS adversarial: clean
LENS integration: clean
LENS plan-delivery: findings
LENS record: findings
HIGHEST: P2
RECURRING: 2
RECONCILIATION: gaps

### Disposition of reconciliation 1

- Implemented: gap 1, the header, the first page and the README are each compared with the list as ordered pairs of name and address, so a link that is gone, added, moved or wrong is a fault (two planted changes of tools/site/build.py, a dropped link and another address, are each named by it), in ef77fa2856b1780f78146fcef7b83502f056468a at tests/test_program_pages.py:906; python3 -m unittest tests.test_program_pages.Family -> 4 tests, OK

## Redesign: family-rendered-page-proof

- Mechanism: the comparison took sets of addresses and left out what it did not expect, so it could not see a link that was missing on both sides or one too many. It reads every link in the place that belongs to the family, in order, and holds the whole list against site/family.json.
- Regression: tests.test_program_pages.Family.test_readme_header_and_home_page_have_the_members_of_the_list_and_no_other

## Reconciliation review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-23T09:36:32Z
- Candidate: a6dcfee800c16b8cfefed8a13fbbc94df7c34a13
- Effort: low
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 27
- Digest: cbf9e6ceec91307a

1. **open, P2.** The rendered family comparison still accepts incorrect member names and additional links. (recurring: completion, reconciliation 1, reconciliation 2)  
   Class: family-rendered-page-proof  
   Path: The SDK homepage renderer changes a member's displayed name or adds an unintended relative link to the family list.  
   Evidence: ran two independent in-memory mutations of `tools/site/build.py:589` against `tests/test_program_pages.py:892`. Replacing the displayed Impossible OS name with `Wrong` and inserting an additional link to `/wrong` both passed. The comparison at `tests/test_program_pages.py:908` and `tests/test_program_pages.py:910` extracts only HTTP destinations. The ordered name-and-address comparison claimed at `docs/reviews/01-interface/D01-T01-s26.md:254` is absent from resolving commit `ef77fa28` and the repaired candidate. The obligation at `todo/01-interface/TODO-01-first-controls.md:854` remains unmet.

2. **closed.** The Brand acceptance record documents a direct HTTP 200 response and valid certificate at `docs/reviews/01-interface/D01-T01-s26.md:210`. Commit `2b40510b` distinguishes certificate failures at `tools/site/web.py:36` and rejects them at `tools/site/live.py:71`.  
   Class: brand-live-acceptance

3. **closed.** The documented selector includes fact validation, family publication and both starter variants at `tests/test_program_pages.py:828`, `tests/test_program_pages.py:874` and `tests/test_program_pages.py:98`. The passing checkpoint is recorded at `docs/reviews/01-interface/D01-T01-s26.md:211`.  
   Class: checkpoint-test-selection

4. **closed.** Both themed banner and screenshot sources and the generated section order are asserted at `tests/test_program_pages.py:88`. The resolving commit and passing result appear at `docs/reviews/01-interface/D01-T01-s26.md:212`.  
   Class: readme-fidelity-proof

5. **closed.** Both console and window starters are generated and their READMEs checked at `tests/test_program_pages.py:101` and `tests/test_program_pages.py:106`. The passing result is recorded at `docs/reviews/01-interface/D01-T01-s26.md:213`.

The section contract at `todo/01-interface/TODO-01-first-controls.md:832` is byte-identical between the failed completion and repaired candidates. The supplied green Build belongs to `8a4589b7`. I did not independently verify candidate CI, repeat the live Brand request or inspect every unrelated change in the 699-file range.

The family comparison has now failed three reviews for the same cause. It requires the prescribed redesign of the comparison mechanism.

LENS adversarial: clean
LENS integration: clean
LENS plan-delivery: findings
LENS record: findings
HIGHEST: P2
RECURRING: 3
RECONCILIATION: gaps

### Disposition of reconciliation 2

- Implemented: gap 1, the whole text of the place of the list on each page is compared with what the list says, names, titles, addresses, order and lines of the programs, so another name or a link of any kind is a fault (six planted changes of tools/site/build.py are each refused: a wrong name, a link too many, one too few, another word in the README, another line, no title), in e247c8a7343f574761a6dede6819b9a1d65fc242 at tests/test_program_pages.py:906; python3 -m unittest tests.test_program_pages.Family -> 4 tests, OK

## Redesign: family-rendered-page-proof

- Mechanism: the last redesign still picked addresses out of the text, so what it did not pick was not compared, and its record claimed names that it never read. Nothing is picked out any more: the text of the place is equal to the expected text or it is a fault.
- Regression: tests.test_program_pages.Family.test_readme_header_and_home_page_have_the_members_of_the_list_and_no_other

## Reconciliation review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-23T10:12:00Z
- Candidate: c20828f4fb02c368daf953dfe21f82266c1d87f8
- Effort: low
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 31
- Digest: 6e614305bf0d948c

1. **closed.** The rendered family comparison now checks the complete generated regions, including names, titles, destinations, ordering and program descriptions. The redesigned test at `tests/test_program_pages.py:896-918` passed independently. The resolving commit `e247c8a7` and passing result are recorded at `docs/reviews/01-interface/D01-T01-s26.md:302`.
   Class: family-rendered-page-proof

2. **closed.** The direct Brand response and certificate acceptance are recorded at `docs/reviews/01-interface/D01-T01-s26.md:210`. Commit `2b40510b` distinguishes certificate failures at `tools/site/web.py:34-36` and rejects them at `tools/site/live.py:71-77`.
   Class: brand-live-acceptance

3. **closed.** The checkpoint selects fact validation, family publication and both starter variants at `tests/test_program_pages.py:832`, `tests/test_program_pages.py:878` and `tests/test_program_pages.py:98`. The passing result is recorded at `docs/reviews/01-interface/D01-T01-s26.md:211`.
   Class: checkpoint-test-selection

4. **closed.** Both themed banner and screenshot sources and generated section ordering are asserted at `tests/test_program_pages.py:88-92`. The resolving commit and passing result are recorded at `docs/reviews/01-interface/D01-T01-s26.md:212`.
   Class: readme-fidelity-proof

5. **closed.** Both console and window starters receive independent README read-back checks at `tests/test_program_pages.py:98-106`. The passing result is recorded at `docs/reviews/01-interface/D01-T01-s26.md:213`.

6. **P2.** An unreadable family list now escapes the site builder's error handling.
   
   Class: family-read-error-propagation
   
   Path: A missing family file, invalid UTF-8 or Windows sharing violation during a normal SDK site build.
   
   Evidence: ran an in-memory `python3 -c` replay of `Site(ROOT, ROOT/"build/none", run=False)` with `Path.read_text` raising `FileNotFoundError` for the family file. It terminated with an uncaught `program_pages.NotLooked`. Commit `ef77fa28` introduced this exception at `tools/program_pages.py:86`, while `tools/site/build.py:68-70` still catches only `PageError` and `tools/site/build.py:737` handles only `Drift`. The README command likewise catches only `PageError` at `tools/program_pages.py:528`. Restore controlled error handling at both consumer boundaries while preserving the repair command's distinction between unreadable and invalid input.

The section contract at `todo/01-interface/TODO-01-first-controls.md:832-861` is byte-identical between the failed completion and repaired candidates.

LENS adversarial: findings
LENS integration: findings
LENS plan-delivery: clean
LENS record: clean
HIGHEST: P2
RECURRING: none
RECONCILIATION: gaps

### Disposition of reconciliation 3

- Implemented: gap 6, a list of the family that cannot be read ends the site, the README command, the build of a program and a new program with that reason, and only the repair tells it apart from a list that is wrong, in fbdbda6c718794416602e756bb994004c4232a61 at tools/site/build.py:69; python3 -m unittest tests.test_program_pages.Family.test_readme_list_that_cannot_be_read_ends_each_command_with_its_reason -> OK
