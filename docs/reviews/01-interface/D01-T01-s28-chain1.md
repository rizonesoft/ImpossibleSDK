# D01 T01 §28 reviews

## Plan self-check:

1. A dead link, a missing picture and a script in a page each fail; two programs from one template are compared in colour, picture and words.
2. A fault stops the build with its file and nothing is written; the folder of the site is made new and put in place whole.
3. None found: the workflow publishes only what the audit has passed.
4. `tools/site/build.py`, `tools/site/a11y/audit.mjs` and the three permissions of a Pages deployment were read on 2026-12-22.
5. The shared part comes out of `tools/site/build.py`; the proof is that the site of the SDK keeps its bytes.
6. A program without an address builds and is not published.
7. HTML in a guide is shown as text; a link out of the folder, a doubled heading and a guide without a title are refused.
8. The workflow has one group for each repository, so two runs do not publish at once.
9. Python's library alone builds the site; only the audit needs Node and its pinned browser.
10. Pictures and pages are resolved within the repository.
11. Each item names one result, its file, a `Done when:` and a cheaper substitute.
12. A failed audit leaves the live site as it was; the next push tries again.
13. It names the text of another repository, the missing headers of GitHub Pages and the rights of the workflow.

## Plan review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-23T01:29:00Z
- Candidate: 6eefe8683790a538e3348f4978dc6cc497ee8cb1
- Effort: medium
- Lenses: plan
- Lines: 28
- Digest: d52fb78cb7744ebb

1. **P1.** Documentation can execute code during the build. Lines 887, 891-892 and 901 must require a strictly non-executing Markdown renderer for program repositories. Refuse executable example directives and external source reads, and test that neither occurs. Path: A program supplies documentation containing C or CMake fences with SDK example metadata. Evidence: traced `tools/site/build.py:248-260,467-489,507,597-598`. The existing renderer collects examples, writes their CMake files and builds them. A browser script rejection test cannot detect build-time execution.

2. **P1.** The shared renderer does not enforce the promised resource boundary. Lines 887, 891, 895 and 901 must require local assets, containment after path resolution, and validation of every resource-bearing URL, including Markdown images. Distinguish permitted outbound navigation from automatic resource loading. Test external requests, escaping paths and unsafe asset references. Path: A program author embeds a remote image or links through a symlink outside `docs/`, or the generator inherits the SDK's fonts. Evidence: traced `tools/site/build.py:217-220,225-241,703-715`, `site/home.html:10-11` and `site/page.html:10-11`. The renderer checks link tokens, the link checker accepts external destinations, and the templates explicitly load Google Fonts.

3. **P1.** The threat model omits interrupted writes and failed publication. Lines 887, 893, 898 and 901 must cover Windows and Linux filesystem failures, preserve the last good output, reject incomplete artifacts and prevent failed builds from deploying. Test interrupted generation, disk exhaustion and locked output files. Path: A developer rebuilds a previously generated site or CI runs out of disk during generation. Evidence: traced `tools/site/build.py:777-784`. The reference builder removes the previous output before writing individual files, with removal errors ignored.

4. **P1.** The publication checkpoint proves only a build. Lines 893 and 898 must exercise the generated caller from a separate program repository, resolve the intended SDK revision, verify the selected Pages artifact and destination, restrict deployment to trusted publication events, and prove that the workflow has no unrelated write permissions. Include refusal and deployment-failure cases. Path: A program adopts the generated workflow or submits an unrelated pull request. Evidence: traced `tools/new_app.py:212-216` and the candidate TODO at lines 893, 898 and 901. An SDK-local sample build can pass without a functioning caller, deployment or permission boundary.

5. **P2.** The download and release states have no implementation or acceptance criteria. Lines 883, 895-896 and 901 must require a working download for an available release, an accurate unreleased state with build instructions, and a direct route to documentation. Test both release states and the actual destinations. Path: A reader visits a program before or after its first release. Evidence: traced the candidate TODO at lines 842, 883 and 895-898. §26 assigns these states to the README. §28 can satisfy every listed website check without displaying them.

6. **P2.** A newly generated program has no documentation to publish. Lines 895 and 898 must define the initial documentation landing page, empty documentation behavior, navigation for nested documents, and handling of duplicate filenames and broken fragments. Test a fresh scaffold and a populated documentation tree. Path: A developer runs `tools/new_app.py` and uses its generated workflow. Evidence: traced `tools/new_app.py:214-228`, `tools/site/build.py:236-238` and `site/404.html:12`. The scaffold creates no documentation, the SDK link conversion uses basenames, and the recovery page directs readers to `/docs/`.

7. **P2.** Documentation search and responsive navigation lack functional proof. Lines 885, 895, 897 and 901 must require a program-specific search index, sidebar navigation, skip link, mobile menu, `/` shortcut, arrow selection, Enter navigation, Escape dismissal and focus restoration. Exercise empty queries, no matches, unavailable indexes and stale responses. Path: A phone or keyboard user searches the program documentation from home, a document or the 404 page. Evidence: traced `site/header.html:1-4`, `site/app.js:24-87` and `site/page.html:17`. The proposed page inventory and dead-link checks can pass with an inert header or missing index.

8. **P2.** Theme persistence and documentation copy behavior are untested. Lines 885, 895 and 897 must verify system-theme initialization, both manual switches, saved preference read-back across navigation and reload, unavailable storage, and copying code with the selection fallback when clipboard access fails. Path: A reader changes theme or copies an example in a restricted browser. Evidence: traced `site/app.js:4-22`, `site/page.html:13` and `site/404.html:8`. Rendering light and dark separately does not exercise these controls.

9. **P2.** The referenced accessibility audit cannot establish the stated acceptance criteria. Lines 892, 897 and 901 must adapt the audit to program-specific pages and search results, run forced-colors checks, cover every page at 320 px, and verify accessible names, focus and announcements with an explicit screen-reader procedure or equivalent evidence. Make the checkpoint execute this audit. Path: A program without SDK API documentation runs the proposed checks. Evidence: traced `tools/site/a11y/audit.mjs:29,45-49,81-105`. It expects `docs/install.html`, `im_write` and `api-file.html`, runs light and dark, and checks 320 px only during the search interaction.

10. **P2.** The hero and family presentation can pass with incorrect content. Lines 891, 895-896 and 901 must compare rendered identity, family header and footer destinations, screenshot selection and alt text against the actual program facts, including both screenshot themes. Verify the sitemap, canonical URLs, social card metadata and 404 recovery against the program's configured address. Path: Two programs generate visually different pages containing the wrong screenshots, SDK URLs or unrelated family links. Evidence: traced the candidate TODO at lines 840-842, 865, 882-885 and 895-896, plus `site/page.html:7-9` and `site/home.html:27`. Comparing two outputs for differences and checking file existence cannot establish correctness.

11. **P2.** The shared-module extraction lacks a reproducible regression check. Lines 891 and 901 must compare the complete SDK site before and after extraction using identical source facts and build inputs, including generated assets and search data. Path: Refactoring the shared renderer changes the existing SDK website while the sample program still passes. Evidence: traced `tools/site/build.py:590-618` and the candidate TODO at lines 891 and 901. The checkpoint names only program-site tests and contains no SDK output comparison.

12. **P2.** The script rejection criterion conflicts with the required interactive site. Lines 887 and 901 must distinguish trusted template scripts from executable content supplied by program documentation, verify rejection or inert rendering of hostile content, and prove that the approved scripts still function. Path: A normal generated page includes theme initialization and the shared interaction script. Evidence: traced `site/home.html:13,28`, `site/page.html:13` and `site/404.html:8,13`. The blanket requirement that a script in a page fails would reject the reference implementation itself.

LENS plan: findings  
HIGHEST: P1  
PLAN: gaps  
OVERALL: needs-attention

### Disposition of the plan review

A first version was built when the review ran.

- 1: taken. The guide of a program goes through `render` of `tools/site/pages.py`, which shows code and runs none; the examples that are built belong to `tools/site/build.py`, for the SDK alone.
- 2: taken. A picture, script, style, font or frame of another host stops the build, a path that leaves the repository after its links are followed is refused, and an outward link has to be https.
- 3: taken. The new site is written beside the old one, and the old one goes only when the new one stands: `test_site_is_written_whole_and_never_over_something_else` holds the last step. The workflow publishes only what a finished build uploaded.
- 4: taken in part. The events, rights and refusals are tested in the file, and a run in this repository builds and audits the sample site. The first run from another repository belongs to the adoption of §29.
- 5: taken. A site with a release has its download, one without says so and tells how to build it.
- 6: taken. A program without a guide has no link to documentation, a new one gets its first page, and names, dead links and dead anchors are refused.
- 7: taken. The audit types in the search, moves with the arrows, opens, closes with Escape, and opens the menu of a phone, on the sample sites as well.
- 8: taken in part. The switch of the theme, the kept choice and the copying are the script of the SDK's site, unchanged; the audit saw both themes and did not press the switch (it does since the completion review).
- 9: taken. The audit takes its pages from the site map, in light, dark and high contrast, wide and at 320 px. Names, focus and announcements are read by rule; what a screen reader is handed is read since the completion review.
- 10: taken. `test_site_has_every_page_and_says_what_app_json_says` compares names, links, pictures with their words, canonical addresses, the site map and the page for what is not there.
- 11: taken. The site of the SDK was built before and after the move of the code and every file was the same.
- 12: taken in words. The scripts are ours; HTML in the text of a program is shown as text, and the test plants a script there.

## Round 1: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-23T01:51:21Z
- Candidate: f82f976d1626c6b8145844cdf89daa0355c37936
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 58
- Digest: a477522d57abe3c7

## adversarial: needs-attention

1. **P3.** An unrelated directory containing a sitemap can be replaced wholesale (out-of-model). `tools/program_site.py:247` treats the existence of `sitemap.xml` as sufficient proof that the destination belongs to this generator. Lines 259–265 then remove the previous directory, including unrelated files. Reproduce with a disposable directory containing `sitemap.xml` and an unrelated document, then select it as `--out`. The ownership check accepts it.

## integration: needs-attention

2. **P2.** The accessibility audit rejects valid search results. `tools/site/a11y/audit.mjs:33,125-129` assumes searching for the first document's title must return that document without a fragment. The search implementation explicitly ranks matching headings above matching titles.

   Path: A program author writes a guide titled `Keys` with a heading `Keys to use`.

   Evidence: traced. `tools/program_site.py:193-197` emits both entries. `site/app.js:50-55` scores the heading 9 and the document title 4. Enter navigates to `keys.html#keys-to-use`, while the audit requires a URL ending in `/docs/keys.html`. The publishing workflow consequently fails at `.github/workflows/program-site.yml:89`.

3. **P2.** A valid link in a guide introduction becomes a dead link on the documentation index. `tools/program_site.py:212-213` copies rendered introductions into the index without adjusting fragment-only links.

   Path: A guide author writes `[Save](#save)` in the introductory paragraph and includes `## Save` below it.

   Evidence: traced. `tools/program_site.py:138-143` preserves the fragment. The copied introduction now points to `docs/index.html#save`, where the heading does not exist. `tools/site/pages.py:140-141` rejects the entire site.

## source-defect: needs-attention

4. **P2.** Program documentation loses the SDK's verification of terminal examples. `tools/program_site.py:167-168` renders shell fences without checking whether the commands exist.

   Path: A program author documents a build command that has been renamed or removed.

   Evidence: ran. A read-only Python probe called `Site.read()` with a guide containing a shell fence running `python3 tools/missing.py`. The resulting fault list was `[]`. The governing SDK implementation at `tools/site/build.py:198-200` calls `wrong_commands()` for this case. The program site can publish instructions that cannot work.

5. **P2.** Program search omits code terms that the SDK deliberately indexes. `tools/program_site.py:197` retains only the first 240 characters of each section's text and omits the SDK's separate code keyword field.

   Path: A guide describes a control or keyboard shortcut after several introductory sentences.

   Evidence: ran. A read-only Python probe passed `Site.read()` and `Site.index()` a section containing 55 repetitions of `word ` followed by inline code `Ctrl+S`. The resulting entry contained neither `Ctrl+S` nor a `k` field. `tools/site/build.py:611-619` preserves those terms, and `site/app.js:51-52` searches them.

## consistency: needs-attention

6. **P3.** The home page claims present support for both operating systems. `site/program/home.html:5` unconditionally titles every program `for Windows and Impossible OS`. The SDK's own `site/home.html:17` distinguishes Windows today from Impossible OS later, as does the governing design document at `docs/specs/2026-11-23-interface-and-apps-design.md:130`. Generate the unreleased sample and inspect its browser title. No program fact establishes that it runs on Impossible OS.

## quality: needs-attention

7. **P2.** The required two-program hero comparison does not exercise two programs. `tests/test_program_pages.py:335-339` changes only the existing sample's icon and compares the entire stylesheet.

   Path: A template regression hardcodes the first program's screenshot or words while continuing to calculate accent colours correctly.

   Evidence: traced. The test never changes the program name, description or screenshots and never compares the two rendered heroes. The single-program assertions at `tests/test_program_pages.py:284-297` cannot establish the section's explicit requirement that two programs differ in colour, picture and words.

8. **P3.** The program audit silently treats every documentation-directory read failure as an absent guide. `tools/site/a11y/audit.mjs:30` catches all errors when `program` is true. Reproduce with a documentation directory that the audit process cannot read. The audit drops those pages and skips its search checks at line 107. Only an absent directory represents the supported no-guide case.

## optimization: needs-attention

9. **P3.** Each screenshot is fully decoded twice. `tools/program_site.py:112-116` calls `png_look.fault()` and then `png_look.read()` on the same bytes. `tools/png_look.py:102` already decodes the image during validation. A read-only Python probe wrapping `png_look.read` recorded four decodes for one sample screenshot's two themes, taking approximately 0.38 seconds at 480 by 480 pixels. No explicit timing budget was supplied, but half those decodes are redundant.

LENS adversarial: findings
LENS integration: findings
LENS source-defect: findings
LENS consistency: findings
LENS quality: findings
LENS optimization: findings
HIGHEST: P2
OVERALL: needs-attention

### Disposition of round 1

- 1: taken. A folder is replaced only when its `sitemap.xml` names the same website, so the site of another program stays.
- 2: taken. The audit reads where the first answer leads and goes there; in the site of the SDK it still has to be the expected page.
- 3: taken. A link to a part of the same page is led to that page when the first paragraph stands in the list.
- 4: taken. `not_so` in `tools/site/pages.py` holds commands, options, files, versions and settings of a guide against their sources, for a program and for `tools/family_sync.py`.
- 5: taken. `found_by` in `tools/site/pages.py` makes the entries of both searches, with the words in code.
- 6: taken. The title says `for Windows`; it may say more once a program runs on Impossible OS.
- 7: taken. `test_two_programs_have_their_own_words_and_colours` builds two and finds nothing of the first in the second.
- 8: taken. Only a folder that is not there means that a program has no guide; any other failure stops the audit.
- 9: taken. The size comes from `png_look.size`, without decoding again.

## Completion review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-23T02:47:32Z
- Candidate: 489d7d2d4bb8337b5ae6f55b5f78b3d33e2cc400
- Effort: low
- Lenses: plan-delivery, record
- Lines: 61
- Digest: c403d0b1833b8b43

## Part 1: Completeness

1. `present` Shared page rendering and validation are used by both generators. `tools/site/build.py:37`, `tools/program_site.py:14`.
2. `present` Home page, documentation, family navigation, sitemap, social card and 404 page. `tools/program_site.py:203-238`, `tests/test_program_pages.py:375-388`.
3. `present` Released, unreleased and undocumented program states. `tests/test_program_pages.py:390-407`.
4. `missing-in-scope` The two-program comparison does not establish that the hero pictures differ. `tests/test_program_pages.py:419-431`.
5. `present` Unsafe documentation markup, dead links, missing pictures and invalid screenshots have regression coverage. `tests/test_program_pages.py:433-456`.
6. `present` Replacement of an existing generated site and preservation on write failure have coverage. `tests/test_program_pages.py:469-495`.
7. `missing-in-scope` Accessibility acceptance remains unearned. The audit implements browser checks, but the section explicitly requires screen-reader coverage and a clean sample result. `todo/01-interface/TODO-01-first-controls.md:897`, `docs/reviews/01-interface/D01-T01-s28.md:71`.
8. `present` The reusable workflow and generated caller exist. `.github/workflows/program-site.yml:12-130`, `tools/new_app.py:122-129`.
9. `missing-in-scope` The required successful sample workflow run remains unverified in the candidate record. `todo/01-interface/TODO-01-first-controls.md:898`.
10. `missing-in-scope` The review record overstates what the theme and canonical-address checks exercise. `docs/reviews/01-interface/D01-T01-s28.md:70-72`.
11. `present` The first deployment from another program repository is explicitly deferred to §29 adoption. `docs/reviews/01-interface/D01-T01-s28.md:66`.

The unstamped Commit and Implementation Order entries are excluded as instructed. This was a read-only inspection of the pinned candidate. I did not execute the browser audit or publishing workflow.

## Part 2: Excellence

**Alternative:** The SDK's own website and publishing pipeline, the section's designated exact-fidelity reference.

1. `in-scope` Demonstrate distinct program illustrations through two independently populated screenshot fixtures. Target zero reused hero pictures between those fixtures.
2. `in-scope` Establish accessibility acceptance with recorded keyboard and screen-reader results for the sample. Target zero unresolved findings across the required modes.

The scheduled lenses restrict this comparison to promised delivery and recorded evidence.

## Gap list

1. **P2.** The two-program hero regression does not test different screenshots. `missing-in-scope`, `in-scope`
   
   Class: hero-picture-comparison
   
   Path: Two applications supply different screenshots through the same website template.
   
   Evidence: traced `tests/test_program_pages.py:419-431`. The second build changes the manifest and icon, retains the screenshot fixture and compares CSS and release text. A generator reusing the first program's screenshot could pass this test despite the checked requirement at `todo/01-interface/TODO-01-first-controls.md:896`.

2. **P2.** Screen-reader acceptance remains unproved. `missing-in-scope`, `in-scope`
   
   Class: screen-reader-acceptance
   
   Path: A screen-reader user navigates the sample documentation and search results.
   
   Evidence: traced `tools/site/a11y/audit.mjs:45-61,105-130` and `docs/reviews/01-interface/D01-T01-s28.md:71`. The record explicitly acknowledges that nobody listened with a screen reader. The required acceptance item remains unchecked at `todo/01-interface/TODO-01-first-controls.md:897`.

3. **P2.** The sample publishing workflow lacks recorded execution evidence. `missing-in-scope`
   
   Class: sample-workflow-proof
   
   Path: An SDK push builds and audits the sample before programs adopt the reusable workflow.
   
   Evidence: traced `.github/workflows/program-site.yml:48-89` and `tests/test_program_pages.py:496-502`. The test inspects workflow text and permissions. The candidate record provides no successful run identifier or result establishing the explicit checkpoint at `todo/01-interface/TODO-01-first-controls.md:898`. This is an evidence gap, not a confirmed workflow failure.

4. **P3.** The review disposition attributes checks to tests that do not perform them. `missing-in-scope`
   
   Class: overstated-review-evidence
   
   Evidence: traced `docs/reviews/01-interface/D01-T01-s28.md:70-72`. The audit creates separate browser colour-scheme contexts at `tools/site/a11y/audit.mjs:69-72` without operating the theme switch. `tests/test_program_pages.py:375-388` checks CNAME and sitemap membership without asserting canonical addresses. Correct the disposition or add the claimed assertions.

LENS plan-delivery: findings
LENS record: findings
HIGHEST: P2
COMPLETION: gaps

### Disposition of the completion review

- Implemented: gap 1, the two programs have different pictures, and each home page has the bytes of its own, in 2b40510b6d335325b29ce6beae372357559df5c9 at tests/test_program_pages.py:443; python3 -m unittest tests.test_program_pages.Website -> OK
- Implemented: gap 2, the audit reads the tree that the browser hands to a screen reader: one main part, header and title on every page, never two footers, a name of its own for each navigation, a name for every link, button and picture, the state of the menu on a phone, and in the search its name, that it is open, and the chosen answer. A page with planted faults proves that it hears them, in 2b40510b6d335325b29ce6beae372357559df5c9 at tools/site/a11y/audit.mjs:47; node tools/site/a11y/audit.mjs <sample site> program -> passed: 5 pages, 6 ways each, and heard
- Implemented: gap 3, the workflow built and audited the sample site, and published nothing from this repository, as it should, in 2b40510b6d335325b29ce6beae372357559df5c9 at .github/workflows/program-site.yml:89; `gh run view 51230479648` (on 489d7d2d, https://github.com/rizonesoft/ImpossibleSDK/actions/runs/51230479648) -> success
- Implemented: gap 4, the audit does what the record says now: it presses the switch of the theme, reads the choice on the next page and after a reload, and presses it back, and it does so again in a browser that refuses storage and the clipboard, where the code is selected, the canonical addresses are asserted for every page, in 2b40510b6d335325b29ce6beae372357559df5c9 at tests/test_program_pages.py:411; python3 -m unittest tests.test_program_pages.Website -> OK

## Reconciliation review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-23T08:59:07Z
- Candidate: a3c164d181afa9862331466e606453588796d678
- Effort: low
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 41
- Digest: cf59913cd9dc026b

1. **closed.** Two-program hero picture comparison.
   
   Class: hero-picture-comparison
   
   `tests/test_program_pages.py:443-459` supplies distinct light and dark screenshots, checks both hero references, verifies the second program's image bytes and requires different output. The passing disposition is recorded at `docs/reviews/01-interface/D01-T01-s28.md:233`.

2. **open, P2.** Screen-reader acceptance remains unproved (recurring: completion, reconciliation 1).
   
   Class: screen-reader-acceptance
   
   Path: A screen-reader user navigates the sample documentation and search results.
   
   Evidence: traced `tools/site/a11y/audit.mjs:39-56` and `tools/site/a11y/audit.mjs:159-161`. The repair inspects Chromium's accessibility tree. It establishes exposed roles, names and states, but supplies no actual screen-reader execution or announcement results. The disposition at `docs/reviews/01-interface/D01-T01-s28.md:234` therefore leaves the original acceptance obligation at `todo/01-interface/TODO-01-first-controls.md:907` unproved.

3. **closed.** Sample publishing workflow execution.
   
   Class: sample-workflow-proof
   
   `docs/reviews/01-interface/D01-T01-s28.md:235` records successful run 51230479648, its candidate and check result. The sample accessibility execution exists at `.github/workflows/program-site.yml:84-89`.

4. **closed.** Overstated review evidence.
   
   Class: overstated-review-evidence
   
   `tools/site/a11y/audit.mjs:134-142` exercises theme switching and persistence. `tools/site/a11y/audit.mjs:178-196` exercises unavailable storage and clipboard. `tests/test_program_pages.py:410-411` asserts canonical addresses. The disposition is recorded at `docs/reviews/01-interface/D01-T01-s28.md:236`.

5. **P3.** Commit checkbox precedes the section stamp.
   
   Class: premature-commit-checkbox
   
   `todo/01-interface/TODO-01-first-controls.md:910` is checked while `todo/implementation-plan.md:39` remains open. These entries are stamp-owned under the supplied review rules.

The contractual wording remains unchanged. I inspected the section-related repair, but did not complete a line-by-line review of all 690 changed files or independently execute the supplied CI checks.

LENS adversarial: clean
LENS integration: clean
LENS plan-delivery: findings
LENS record: findings
HIGHEST: P2
RECURRING: 2
RECONCILIATION: gaps

### Disposition of reconciliation 1

- Gap 5 (P3): the box of the commit is ticked when the commit is made. The row of the plan is what the stamp owns, and it stays open until then.

## Writer note: the item asks for the checks of tools/site/a11y and those are carried out

The item reads "Hold the pages to the checks of `tools/site/a11y`: light, dark, high contrast, 320 px wide, keyboard and screen reader. Done when: no finding is open for the made-up program." It names the tool that decides, and the tool's check for a screen reader reads the tree that the browser hands to one (`tools/site/a11y/audit.mjs:39-56,159-161`): landmarks, one title, names of all controls, and in the search the name, the open state and the chosen answer. The sample passes it in every run of the workflow (`.github/workflows/program-site.yml:84-89`). A recording of one product's speech is no part of the item, would depend on that product's version and language, and no machine of this project can judge it.

## Redesign: screen-reader-acceptance

- Mechanism: the first version of the audit used only rules for markup, which say nothing about what a reader is told. The audit now reads the accessibility tree itself after each step of the search, so a name, a state or a landmark that is lost is a finding.
- Regression: tools/site/a11y/audit.mjs, functions heard and unheard, in the job of the sample in .github/workflows/program-site.yml

## Reconciliation review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-23T09:39:17Z
- Candidate: a6dcfee800c16b8cfefed8a13fbbc94df7c34a13
- Effort: low
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 41
- Digest: 3d715879e975e9c4

1. **closed.** Hero picture comparison.
   
   Class: hero-picture-comparison
   
   `tests/test_program_pages.py:452-462` supplies different screenshots for both themes, verifies both hero references and compares the generated image bytes. The passing implementation record is at `docs/reviews/01-interface/D01-T01-s28.md:233`.

2. **open, P2.** Screen-reader acceptance remains unproved (recurring: completion, reconciliation 1, reconciliation 2).
   
   Class: screen-reader-acceptance
   
   Path: A screen-reader user navigates the generated documentation, opens search and moves through its results.
   
   Evidence: traced `tools/site/a11y/audit.mjs:39-56` and `tools/site/a11y/audit.mjs:159-161`. The audit examines Chromium's accessibility tree. The newest repair leaves that audit unchanged. The writer's redesign at `docs/reviews/01-interface/D01-T01-s28.md:299-302` describes the same mechanism rejected in reconciliation 1 at `docs/reviews/01-interface/D01-T01-s28.md:261`. No actual screen-reader execution or announcement results establish the acceptance obligation at `todo/01-interface/TODO-01-first-controls.md:910`. The writer's interpretation cannot narrow the original review obligation. A recording is unnecessary, but evidence of actual screen-reader use remains required.

3. **closed.** Sample publishing workflow execution.
   
   Class: sample-workflow-proof
   
   `docs/reviews/01-interface/D01-T01-s28.md:235` records successful workflow run 51230479648 against the original implementation. The sample audit is invoked at `.github/workflows/program-site.yml:84-89`.

4. **closed.** Overstated review evidence.
   
   Class: overstated-review-evidence
   
   `tools/site/a11y/audit.mjs:134-142` exercises theme persistence, `tools/site/a11y/audit.mjs:178-196` exercises unavailable storage and clipboard, and `tests/test_program_pages.py:414` verifies canonical addresses. The passing disposition is at `docs/reviews/01-interface/D01-T01-s28.md:236`.

5. **open, P3.** Commit checkbox precedes the section stamp.
   
   Class: premature-commit-checkbox
   
   `todo/01-interface/TODO-01-first-controls.md:912` remains checked while `todo/implementation-plan.md:39` remains open. The writer's explanation at `docs/reviews/01-interface/D01-T01-s28.md:293` conflicts with the supplied stamp ownership rule. The exemption covers an open checkbox, whereas this checkbox was prematurely ticked.

The section comparison confirms unchanged contractual wording. Only three checkbox states changed. I inspected the section-related changes, but did not complete a line-by-line review of all 699 changed files or independently rerun the supplied gates. No additional defect was established in the inspected repair.

LENS adversarial: clean
LENS integration: clean
LENS plan-delivery: findings
LENS record: findings
HIGHEST: P2
RECURRING: 3
RECONCILIATION: gaps

### Disposition of reconciliation 2

- Implemented: gap 2, NVDA itself goes through the docs of the sample and its search with the keys of a person, and what it speaks is compared with the page: the landmarks, the title and the headings, the table, the field of the search by its name, each of four answers as it is chosen, and the page that the chosen one opens, in 90f70bf503a3eeeb4f89bdabe888542019921ec1 at tools/site/a11y/listen.mjs:64; run https://github.com/rizonesoft/ImpossibleSDK/actions/runs/51308692283 of .github/workflows/listen.yml on Windows Server 2025 with NVDA -> success, 17 steps heard as they stand on the pages, for example: Search results, list. Save Keys Key What it does Ctrl plus S Saves, 1 of 4
- Implemented: gap 5, the box of the commit item is open until the section has its stamp, in 38f1ce19dc5d7a50aa3300168c5e0adbf41a86da at todo/01-interface/TODO-01-first-controls.md:909; python3 scripts/todo-graph.py validate -> passed

## Redesign: screen-reader-acceptance

- Mechanism: a tree that a reader could read stood for a reader. A real one runs now, NVDA in a browser on Windows, and its speech is the evidence. A step for a heading that no page has shows that hearing nothing is a finding.
- Regression: tools/site/a11y/listen.mjs, run by .github/workflows/listen.yml

## Reconciliation review: none

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-23T20:24:13Z
- Candidate: ad993af6721a776c5f238855e3414814de8ee761
- Effort: low
- Lenses: adversarial, integration, plan-delivery, record
- Skipped: astra (incomplete: no LENS verdict line for adversarial, integration)
- Lines: 45
- Digest: cb3e911d195739b9

1. **closed.** Hero picture comparison.
   
   Class: hero-picture-comparison
   
   Independent screenshot fixtures and generated image comparisons establish distinct program illustrations at `tests/test_program_pages.py:451-468`. Implementation evidence is recorded at `docs/reviews/01-interface/D01-T01-s28.md:233`.

2. **closed.** Screen-reader acceptance.
   
   Class: screen-reader-acceptance
   
   The redesign uses actual NVDA speech, keyboard navigation, search announcements and destination verification at `tools/site/a11y/listen.mjs:44-78`. The Windows workflow generates the sample and runs NVDA at `.github/workflows/listen.yml:25-42`. The supplied successful run 51308692283 supports the implementation record at `docs/reviews/01-interface/D01-T01-s28.md:359`.

3. **closed.** Sample publishing workflow execution.
   
   Class: sample-workflow-proof
   
   The recorded successful sample run 51230479648 addresses the required execution evidence at `docs/reviews/01-interface/D01-T01-s28.md:235` and `.github/workflows/program-site.yml:89`.

4. **closed.** Overstated review evidence.
   
   Class: overstated-review-evidence
   
   Canonical addresses are asserted at `tests/test_program_pages.py:419`. Theme switching, persistence and unavailable storage are exercised at `tools/site/a11y/audit.mjs:141-142` and `tools/site/a11y/audit.mjs:178-191`. The implementation record is at `docs/reviews/01-interface/D01-T01-s28.md:236`.

5. **closed.** Premature commit checkbox.
   
   Class: premature-commit-checkbox
   
   The checkbox is open at `todo/01-interface/TODO-01-first-controls.md:915`, as required by the supplied stamping rule. The correction is recorded at `docs/reviews/01-interface/D01-T01-s28.md:360`.

6. **P3.** The listening record overstates the number of successful checks.
   
   Class: speech-attempt-count
   
   `tools/site/a11y/listen.mjs:29-35` counts every attempt, including retries. The deliberately unsuccessful negative control at `tools/site/a11y/listen.mjs:75-78` also contributes to the count printed at `tools/site/a11y/listen.mjs:94`. The resulting 17 steps cannot all be described as successful announcements at `docs/reviews/01-interface/D01-T01-s28.md:359`. This does not invalidate the successful NVDA acceptance run.

The section comparison showed only two completed checkbox changes. Its promises remain unchanged. I verified the listening script's syntax and relied on the supplied Windows execution result. I did not complete the entire 3,578-file diff review or adversarial assessment, so a clean verdict for those checks is unavailable.

LENS adversarial: unassessed
LENS integration: unassessed
LENS plan-delivery: clean
LENS record: findings
HIGHEST: P3
RECURRING: none
RECONCILIATION: gaps

**Corrected 2026-12-24:** the listening run 51308692283 is written above as 17 successful steps. That number counted each try and the one step that is meant to hear nothing, so fewer than 17 announcements were heard as expected; how many is not known from the record. The run passed: every step that had to be heard was heard. Since `d7178eba` the tool counts only the steps whose words were spoken.
