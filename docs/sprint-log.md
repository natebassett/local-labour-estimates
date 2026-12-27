# Sprint log

A record of what each sprint planned and what actually happened. Sprint goals and requirements live in the [project plan](project-plan.md); live issue status lives in GitHub Issues.

## How to use this log

- **At sprint start:** add a section for the sprint with its goal, capacity and planned issues, each with an estimate in hours. Create the matching GitHub issues and record their numbers.
- **During the sprint:** when an issue closes, update its row here in the same sitting: status, closed date and actual hours. Never edit the estimate or created date after planning, so planned and actual can be compared honestly at the end.
- **At sprint end:** mark any unfinished issues as carried over or dropped, then complete the review.

Every issue must meet the [Definition of Done](definition-of-done.md) before it is closed.

**Status values:** Open, Done, Carried over (moved to the next sprint), Dropped (no longer needed, with the reason in the review).

---

## Sprint 1: data spike and project setup

- **Dates:** 11 to 18 December 2026
- **Goal:** Download all four data sources for every local authority, define what each measure means, and set up the repository with packaging and linting.
- **Capacity:** 20 to 30 hours.

> Issue tracking started part-way through this sprint, on 15 December. Work finished before then is listed separately below, and the issue table was planned on that date.

### Done before issue tracking started

| Work | Branch | Merged into `development` |
|---|---|---|
| Line endings, ignore rules and branching model | `chore/s1-project-scaffold` | 12 Dec |
| Installable package, runtime dependencies and `lle` command | `chore/s1-package-skeleton` | 13 Dec |
| Ruff linting and formatting, pre-commit hooks | `chore/s1-linting` | 14 Dec |

### Planned issues

Issue numbers match the GitHub issues in the S1 milestone.

| # | Issue | Req | Priority | Estimate (h) | Created | Status | Closed | Actual (h) |
|---|---|---|---|---|---|---|---|---|
| #1 | Set up issue tracking: definition of done, issue template, sprint log, milestones and labels | NFR-08 | Must | 2 | 15 Dec | Done | 15 Dec | 2.5 |
| #2 | Shared Nomis client that downloads a dataset and saves the raw response with metadata | FR-01 to FR-03, NFR-16 | Must | 4 | 15 Dec | Done | 19 Dec | 3.5 |
| #3 | Download APS unemployment rate 16+ (`NM_17_5`, variable 83) for all local authorities | FR-01 | Must | 2 | 15 Dec | Carried over | | |
| #4 | Download Claimant Count (`NM_162_1`) on April 2023 local authorities | FR-02 | Must | 1.5 | 15 Dec | Carried over | | |
| #5 | Download ONS model-based unemployment estimates (`NM_127_1`) | FR-03 | Must | 1.5 | 15 Dec | Carried over | | |
| #6 | Census 2021 client and economic activity by local authority | FR-04 | Must | 4 | 15 Dec | Carried over | | |
| #7 | Write the estimand and period pairing, and a first geography match across sources | FR-05 | Must | 3 | 15 Dec | Carried over | | |
| #8 | Define the Confidence measures and read the ONS model-based methodology; start the data notes | FR-09, NFR-12 | Must | 3 | 15 Dec | Carried over | | |
| #9 | Smoke tests for the package and command line | NFR-06 | Should | 1 | 15 Dec | Done | 15 Dec | 1 |

**Planned total:** 22 hours.

### Review

Written on 19 December.

- **Done:** project setup (packaging, linting, pre-commit hooks, branching model), issue tracking (#1), smoke tests (#9) and the shared Nomis client (#2), checked against the live API.
- **Carried over, and why:** #3 to #8, all to Sprint 2. Setup and process work took most of the sprint, and the downloads depend on the Nomis client, which was finished last.
- **Added mid-sprint:** none since the issues were planned on 15 December.
- **Estimate vs actual:** 7 h estimated and about 7 h actual for the three closed issues. Actual hours were estimated afterwards because time was not logged.
- **Went well:** the engineering foundations are in place and tested; the live check found the APS measure codes and that APS uses April 2021 local authority boundaries, while Claimant Count and the model-based estimates use April 2023 boundaries.
- **Did not go well:** the sprint goal was not met; issues were planned part-way through the sprint; time was not logged.
- **Change next sprint:** log start and end times on each issue; do the data work before further tooling; plan only what fits the week's capacity.
- **Release:** `v0.1`

---

## Sprint 2: finish the data spike and add CI

- **Dates:** 18 to 25 December 2026
- **Goal:** Download the three Nomis sources for every local authority, define the estimand, periods and Confidence measures, and run lint and tests automatically on every push.
- **Capacity:** 10 to 15 hours (Christmas week).

> The planned goal (pipeline foundations and CI) was changed on 19 December. The Sprint 1 carry-over alone fills this week's capacity, and the pipeline needs the data first. Census (#6) and the pipeline foundations move to Sprint 3. Planning happened on 19 December, a day into the sprint.

### Planned issues

| # | Issue | Req | Priority | Estimate (h) | Created | Status | Closed | Actual (h) |
|---|---|---|---|---|---|---|---|---|
| #3 | Download APS unemployment rate 16+ (`NM_17_5`, variable 83) for all local authorities | FR-01 | Must | 2 | 15 Dec | Done | 19 Dec | 2.5 |
| #4 | Download Claimant Count (`NM_162_1`) on April 2023 local authorities | FR-02 | Must | 1.5 | 15 Dec | Done | 19 Dec | 1 |
| #5 | Download ONS model-based unemployment estimates (`NM_127_1`) | FR-03 | Must | 1.5 | 15 Dec | Done | 26 Dec | 1 |
| #7 | Write the estimand and period pairing, and a geography match across the Nomis sources | FR-05 | Must | 3 | 15 Dec | Done | 26 Dec | 2.5 |
| #8 | Define the Confidence measures and read the ONS model-based methodology; start the data notes | FR-09, NFR-12 | Must | 3 | 15 Dec | Done | 26 Dec | 3 |
| #11 | Run lint and tests in GitHub Actions on every push and pull request | NFR-07 | Must | 2 | 19 Dec | Done | 26 Dec | 1.5 |

**Planned total:** 13 hours. Estimates for carried-over issues are kept as first planned.

**Deferred to Sprint 3:** #6 (Census client). The Census part of the geography match in #7 moves with it.

### Review

Written on 26 December.

- **Done:** all six planned issues: the three Nomis downloads (#3, #4, #5), the estimand, period pairing and geography match (#7), the Confidence measures, ONS method and licences (#8), and CI running lint and tests on GitHub (#11).
- **Carried over, and why:** none. Census (#6) had already moved to Sprint 3 when this sprint was planned.
- **Added mid-sprint:** none. The CI issue is #11 on GitHub, because number 10 was deleted; its merge commit refers to #10 by mistake, so #11 was closed by hand with a link to the merge.
- **Estimate vs actual:** 13 h planned, about 11.5 h actual, estimated afterwards because time was still not logged. The sprint finished one day late, on 26 December.
- **Went well:** every source was checked against the live API before its query was written, which caught two silent traps: `time` reading two values as a range, and a measures filter blanking half the APS rates. The 350 Great Britain areas match exactly across all three Nomis sources. CI is green on `development`.
- **Did not go well:** time was not logged; the sprint ran a day over; an issue number was assumed instead of checked. The ONS method summary in the data notes still needs restating by the author before the presentation.
- **Change next sprint:** log start and end times on each issue; check issue numbers on GitHub before using them in documents or commits.
- **Release:** `v0.2`

## Sprint 3: Census and pipeline foundations

- **Dates:** 26 December 2026 to 1 January 2027
- **Goal:** Download Census 2021 economic activity and match it to the Nomis areas, then build the first pipeline: DuckDB staging tables, one analysis table per area and period, data-quality checks, and a single command that runs it all.
- **Capacity:** 10 to 15 hours (New Year week).

> Sprint 2 finished a day late, so this sprint starts on 26 December, not 25 December.

### Planned issues

| # | Issue | Req | Priority | Estimate (h) | Created | Status | Closed | Actual (h) |
|---|---|---|---|---|---|---|---|---|
| #6 | Census 2021 client and economic activity by local authority | FR-04, FR-05 | Must | 4 | 15 Dec | Done | 27 Dec | 4 |
| #12 | Load raw Nomis files into DuckDB staging tables | FR-06, NFR-01 | Must | 3 | 26 Dec | Done | 27 Dec | 3 |
| #13 | Build the analysis mart with one row per area and period | FR-06, FR-05, FR-09 | Must | 2.5 | 26 Dec | Open | | |
| #14 | Add pandera data-quality checks to staging tables and the mart | FR-07, NFR-06 | Must | 2.5 | 26 Dec | Open | | |
| #15 | Run the whole pipeline with `lle run` and record a run log | FR-08, NFR-01 | Should | 2.5 | 26 Dec | Open | | |
| #16 | Make code comments concise and move explanations into the docs | NFR-04, NFR-12 | Should | 2.5 | 27 Dec | Open | | |

**Planned total:** 14.5 hours, at the top of capacity. #15 is the first to carry over if the week runs short.

**Added mid-sprint:** #16 (2.5 h), at the owner's request, done after #6 and #12 and before #13. #13 also gained the Census staging and columns, with its estimate kept.

**Order:** #6 and #12 can be done in either order; #13 needs #12; #14 needs #12 and #13; #15 comes last.

**Out of this sprint:** Census age and sex breakdowns for the simulation (Sprint 6); filling in missing APS variances (Sprint 4).

### Review

Fill in on 1 January.

- **Done:**
- **Carried over, and why:**
- **Added mid-sprint:**
- **Estimate vs actual:**
- **Went well:**
- **Did not go well:**
- **Change next sprint:**
- **Release:** `v0.3`

---

## Change log

| Date | Change |
|---|---|
| 15 Dec 2026 | Log created with the Sprint 1 plan. |
| 15 Dec 2026 | Sprint 1 issue numbers recorded; #1 and #9 closed (actual hours estimated afterwards, as time was not logged). |
| 19 Dec 2026 | #2 closed (actual hours estimated afterwards). |
| 19 Dec 2026 | Sprint 1 review written; #3 to #8 carried over. Sprint 2 planned with a changed goal; #6 deferred to Sprint 3. |
| 19 Dec 2026 | #3 closed (actual hours estimated afterwards). |
| 19 Dec 2026 | #4 closed (actual hours estimated afterwards). |
| 26 Dec 2026 | #5 closed (actual hours estimated afterwards). |
| 26 Dec 2026 | #7 closed (actual hours estimated afterwards). |
| 26 Dec 2026 | #8 closed (actual hours estimated afterwards). |
| 26 Dec 2026 | #11 closed (actual hours estimated afterwards). |
| 26 Dec 2026 | Sprint 2 review written; CI issue number corrected to #11. |
| 26 Dec 2026 | Sprint 3 planned: #6 updated, #12 to #15 created. |
| 27 Dec 2026 | #16 added mid-sprint; Census staging and columns moved into #13. |
| 27 Dec 2026 | #6 closed (actual hours estimated afterwards). |
| 27 Dec 2026 | #12 closed (actual hours estimated afterwards). |
