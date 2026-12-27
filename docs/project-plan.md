# Local Labour Estimates: Project Plan

Sprint plan, requirements and tracking. Version 0.4, updated 2026-12-19. Update the **Status** columns as work progresses. Sprint-level detail, issues and reviews live in the [sprint log](sprint-log.md).

**Status values:** `Not started` · `In progress` · `Done` · `Blocked` · `Cut`
**Priority (MoSCoW):** Must · Should · Could

---

## 1. Purpose and scope

Local-authority labour market estimates from a survey with falling response rates are noisy and possibly biased. ONS already publishes **model-based estimates of unemployment** for local authorities (Nomis `NM_127_1`), which combine the survey with other sources. This project builds an **independent small-area model from public data**, compares it with the survey alone and with the ONS published estimates, and tests how honest each one's uncertainty is.

It also studies two follow-on questions in a **simulation study** where the truth is known: which weighting method best corrects non-response bias, and where a limited follow-up budget would improve local estimates most.

**In scope**
- A reproducible, tested data pipeline for four area-level sources, joined on local authority.
- Direct estimates, a Fay-Herriot small-area model, and comparison with ONS model-based estimates.
- Validation three ways: simulation (truth known), Census 2021 (real but imperfect), ONS model-based estimates (comparator, not truth).
- A simulation study of non-response weighting and follow-up allocation.
- A web app with results and pipeline-monitoring pages.
- A technical presentation, a stakeholder brief and a full technical paper.
- Deliberate software engineering practice: packaging, testing, CI, containers, orchestration.

**Out of scope**
- Individual-level APS microdata (only published area-level tables are used).
- Claiming an exact replication of the ONS method; some of its inputs may not be public.
- Scotland and Northern Ireland in the Census comparison (Census 2021 covers England and Wales).

**Real vs synthetic.** Survey, claimant count, Census and ONS model-based figures are real published data. The simulation study uses a **synthetic population** built from real Census tables; its results describe the simulation, not real survey behaviour, and are labelled synthetic wherever they appear.

## 2. Research questions

| ID | Question |
|---|---|
| RQ1 | How noisy are direct survey estimates of unemployment for local authorities, and where is the noise worst? |
| RQ2 | Does a Fay-Herriot model using claimant count and Census covariates reduce error compared with direct estimates, and how does it compare with the ONS published model-based estimates? |
| RQ3 | Are the intervals honest? Measured exactly in simulation, and against Census 2021 with its caveats. |
| RQ4 | Under simulated non-response, which weighting method reduces bias most: post-stratification, raking, or propensity weighting (logistic vs gradient boosting)? |
| RQ5 | Given a fixed follow-up budget, which allocation across areas gives the largest gain in precision? |

**Target quantity (estimand):** the ILO unemployment rate for people aged 16+ resident in each local authority, as a percentage of the economically active.

Success is measured, not assumed:
- [ ] Direct, own-model and ONS model-based estimates compared on the same areas, with the same metrics.
- [ ] Interval coverage reported exactly in simulation and against Census 2021 with caveats stated.
- [ ] Every estimate ships with an uncertainty measure and its assumptions.
- [ ] The full pipeline rebuilds from raw data with one command, in CI and in a container.
- [ ] Each method can be explained, from the maths to the code, by the author.

## 3. Deliverables

| Deliverable | Audience | Due |
|---|---|---|
| Repository: pipeline, analysis, tests, documentation | Technical reviewers | Ongoing |
| Web app: results page and pipeline-monitoring page | Anyone | Results S5, monitoring S8 |
| Technical presentation (10-15 minutes) | Technical audience | S7 (29 Jan) |
| Stakeholder brief (2-4 pages, plain language) | Non-technical decision makers | S7 (29 Jan) |
| Full technical paper | Methodologists | S10 (19 Feb) |
| Maths notes in the author's own words | Author | Ongoing |

## 4. Sprint calendar

One-week sprints ending on Fridays. **Phase 1** (S1-S7) makes the project presentation-ready by 29 January. **Phase 2** (S8-S11) deepens the engineering and writing through February. Hours assume 20-30 h/week, lighter over the holidays.

### Phase 1: presentation-ready

| Sprint | Dates | Hours | Goal | Exit criteria | Status |
|---|---|---|---|---|---|
| **S1** | 11-18 Dec | 20-30 | Data spike and project setup | All four sources downloaded for all areas; raw files saved; estimand and period pairing written; Confidence measures defined; ONS model-based methodology read; repo scaffold with packaging and linting | Done (data work carried over to S2) |
| **S2** | 18-25 Dec | 10-15 (Christmas) | Finish the data spike and CI | Three Nomis sources downloaded for all areas; estimand, period pairing and Nomis geography match written; Confidence measures defined; ONS model-based methodology read; GitHub Actions running lint and tests | Done |
| **S3** | 25 Dec-1 Jan | 10-15 (New Year) | Census and pipeline foundations | Census 2021 downloaded and matched to the Nomis geography; DuckDB staging tables and marts; pandera tests; one-command run with run-log | Not started |
| **S4** | 1-8 Jan | 20-30 | Direct estimates and Fay-Herriot model | Direct estimates with variances; maths notes on estimators, bias/variance, CLT; EBLUP fitted; MSE estimated; shrinkage diagnostics; synthetic and composite estimators compared; R cross-check with `sae` or `emdi` | Not started |
| **S5** | 8-15 Jan | 20-30 | Validation and MVP | Comparison with ONS model-based estimates; Census 2021 validation; benchmarking; transformation sensitivity; results page v1. **MVP checkpoint** | Not started |
| **S6** | 15-22 Jan | 20-30 | Simulation study | Synthetic population; repeated survey draws with known non-response; weighting comparison; exact coverage results | Not started |
| **S7** | 22-29 Jan | 20-30 | Allocation and communication | Follow-up allocation results; presentation deck; stakeholder brief; README; rehearsal | Not started |

### Phase 2: depth and polish

| Sprint | Dates | Hours | Goal | Exit criteria | Status |
|---|---|---|---|---|---|
| **S8** | 29 Jan-5 Feb | 20-30 | Containers and monitoring | Docker image runs the full pipeline; monitoring page live; structured logging and config | Not started |
| **S9** | 5-12 Feb | 20-30 | Orchestration and test depth | Pipeline orchestrated with Prefect; coverage target met; technical paper draft | Not started |
| **S10** | 12-19 Feb | 20-30 | Technical paper | Technical paper complete; stretch work if time allows | Not started |
| **S11** | 19-26 Feb | 20-30 | Review and final polish | Final review; release tagged; presentation rehearsal; buffer | Not started |

**Minimum viable version (end of S5):** pipeline with CI, direct vs Fay-Herriot vs ONS comparison, Census validation, results page, README.

**Cut order if Phase 1 runs behind:** (1) present allocation as preliminary, (2) transformation sensitivity, (3) benchmarking. Never cut validation, the ONS comparison or documentation. Phase 2 absorbs anything that slips.

## 5. Functional requirements

### Pipeline

| ID | Requirement | Priority | Sprint | Status |
|---|---|---|---|---|
| FR-01 | Ingest APS (Nomis `NM_17_5`) unemployment rate 16+ (variable 83) with its Confidence measure, for all local authorities, for the latest period and the periods nearest March 2021 | Must | S1 | Done |
| FR-02 | Ingest Claimant Count (Nomis `NM_162_1`) on the April 2023 local-authority geography | Must | S1 | Done |
| FR-03 | Ingest ONS model-based unemployment estimates (Nomis `NM_127_1`) with their confidence measure | Must | S1 | Done |
| FR-04 | Ingest Census 2021 economic activity by local authority, plus the age and sex breakdowns the simulation needs | Must | S3, S6 | Not started |
| FR-05 | Build a geography and period lookup aligning all sources; list unmatched areas explicitly, never drop silently | Must | S2-S3 | In progress |
| FR-06 | Produce cleaned staging tables and analysis-ready marts in DuckDB | Must | S3 | Not started |
| FR-07 | Data-quality tests (pandera): schema, value ranges, duplicates, row counts | Must | S3 | Not started |
| FR-08 | Run the whole pipeline with one command; each step logs row counts, duration and test results to a run-log table | Must | S3 | Not started |

### Small-area estimation

| ID | Requirement | Priority | Sprint | Status |
|---|---|---|---|---|
| FR-09 | Direct estimates with variances derived from the published Confidence measure | Must | S2-S4 | In progress |
| FR-10 | Variance smoothing, because published variances are themselves noisy and the model treats them as known | Should | S4 | Not started |
| FR-11 | Fay-Herriot EBLUP using claimant count and Census covariates, with shrinkage diagnostics | Must | S4 | Not started |
| FR-12 | MSE estimation for model estimates (analytic Prasad-Rao, with parametric bootstrap as a check) | Must | S4 | Not started |
| FR-13 | Compare synthetic (regression-only) and composite estimators with direct and EBLUP | Should | S4 | Not started |
| FR-14 | Cross-check the Fay-Herriot results against R (`sae` or `emdi`) | Should | S4 | Not started |
| FR-15 | Compare own estimates with ONS model-based estimates: differences, interval widths, where they disagree | Must | S5 | Not started |
| FR-16 | Validate against Census 2021, stating definition and timing caveats | Must | S5 | Not started |
| FR-17 | Benchmark local estimates so they are consistent with precise regional or national direct estimates | Should | S5 | Not started |
| FR-18 | Sensitivity analyses: transformation of rates, variance assumption, period choice, covariate set | Should | S5 | Not started |

### Simulation study (synthetic)

| ID | Requirement | Priority | Sprint | Status |
|---|---|---|---|---|
| FR-19 | Build a synthetic population for each local authority from Census 2021 tables, with documented assumptions | Must | S6 | Not started |
| FR-20 | Draw repeated samples with a known non-response mechanism | Must | S6 | Not started |
| FR-21 | Compare post-stratification, raking and propensity weighting (logistic vs gradient boosting) on bias, variance and coverage; check calibration of propensity models | Must | S6 | Not started |
| FR-22 | Cross-check raking against the R `survey` package | Should | S6 | Not started |
| FR-23 | Compare follow-up allocation rules under a fixed budget: equal, proportional, Neyman-style and greedy marginal gain | Should | S7 | Not started |
| FR-24 | Bandit-based adaptive allocation as an extension | Could | S10 | Not started |

### Analytics and communication

| ID | Requirement | Priority | Sprint | Status |
|---|---|---|---|---|
| FR-25 | Web app results page: direct vs own model vs ONS estimates, intervals, map or ranked chart | Must | S5 | Not started |
| FR-26 | Web app monitoring page: data freshness, row counts, failed tests, run history | Should | S8 | Not started |
| FR-27 | Technical presentation deck, 10-15 minutes | Must | S7 | Not started |
| FR-28 | Stakeholder brief, 2-4 pages, plain language, decision-focused | Must | S7 | Not started |
| FR-29 | Full technical paper: methods, results, limitations, reproducibility | Should | S9-S10 | Not started |
| FR-30 | Maths notes in the author's own words: estimators, bias/variance, CLT, EBLUP and shrinkage, raking, optimal allocation | Must | S3-S11 | Not started |

## 6. Non-functional requirements

| ID | Category | Requirement | How it is checked | Sprint | Status |
|---|---|---|---|---|---|
| NFR-01 | Reproducibility | A fresh clone plus one command rebuilds all outputs from raw data; dependencies and random seeds are pinned | Run on a clean checkout and in CI | S3 | Not started |
| NFR-02 | Transparency | README states what is real vs synthetic and what the author did; synthetic outputs are labelled where shown | Read the README and every chart title | S7 | Not started |
| NFR-03 | Data governance | No raw or licensed data in the repo; licence recorded per source | `git ls-files` review; data-source table | S1 | Done |
| NFR-04 | Packaging | Installable package (`pyproject.toml`, `src/` layout) with a command-line entry point | `pip install -e .` then run the command | S1 | Done |
| NFR-05 | Code quality | Docstring on every module and function; comments on non-obvious steps; ruff lint and format pass; type hints on public functions | Ruff in pre-commit and CI | S1 | In progress |
| NFR-06 | Testing | Known-answer unit tests for estimators; data tests for the pipeline; coverage of at least 80% on core modules | pytest with coverage in CI | S2-S9 | In progress |
| NFR-07 | Continuous integration | GitHub Actions runs lint and tests on every push and pull request | Green checks on `main` | S2 | Done |
| NFR-08 | Version control workflow | Feature branch per issue, pull request with self-review, CI must pass before merge; a release tag at the end of each sprint | GitHub history | S1-S11 | In progress |
| NFR-09 | Portability | Docker image builds and runs the full pipeline | `docker build` and run | S8 | Not started |
| NFR-10 | Orchestration | Pipeline steps run as a Prefect flow with retries and run history | Prefect run log | S9 | Not started |
| NFR-11 | Observability | Structured logging; settings in a config file, not hard-coded | Inspect logs and config | S8 | Not started |
| NFR-12 | Documentation | Data notes, data dictionary, methods note, decision log, architecture diagram | Files exist and are current | S1-S11 | In progress |
| NFR-13 | Maintainability | A new teammate can run the project from a one-page quick start | Dry-run the quick start | S7 | Not started |
| NFR-14 | Statistical honesty | Every estimate has an uncertainty measure; assumptions and limitations are documented | Methods note review | S3-S11 | Not started |
| NFR-15 | Security | No secrets, tokens or credentials committed | Secret scan; `.gitignore` check | S1 | Not started |
| NFR-16 | API etiquette | Downloads are cached, chunked within limits and not repeated unnecessarily | Re-run uses cache | S1 | In progress |

## 7. Data sources

Status as verified on 2026-12-11. Re-check each before relying on it. What was downloaded, the estimand, period pairing and geography match are recorded in the [data notes](data-notes.md).

| Source | Role | Access | Verified | Key caveat |
|---|---|---|---|---|
| Annual Population Survey, Nomis `NM_17_5` | Direct survey estimates (y) and their uncertainty (v) | Nomis API; 25,000-cell limit per csv download | Live; variable 83 "Unemployment rate - aged 16+" with Variable, Numerator, Denominator, Confidence measures | Published intervals only, no design information; confirm what Confidence means; small-area values may be suppressed |
| Claimant Count, Nomis `NM_162_1` | Administrative covariate (x) | Nomis API | Live | New data only on April 2023 local authorities; older versions end Dec 2025; measures benefit claims, not ILO unemployment |
| ONS model-based unemployment, Nomis `NM_127_1` | Official comparator | Nomis API | Live; Great Britain; April 2023 local authorities; from 2004; value and confidence | Comparator, not truth; method inputs may not all be public |
| Census 2021, ONS API | Covariates (x), benchmark, simulation population | ONS API (beta) | Live; downloaded 27 Dec 2026: usual residents (`UR`) by `ltla23` (318 areas, April 2023 boundaries) and `economic_activity_status_12a` | England and Wales only; self-reported; March 2021 reference week; definition differs from ILO; disclosure control |
| Synthetic population and samples | Simulation study | Created by code in the repo | n/a | Built from Census tables; joint distributions assumed; always labelled synthetic |

Licences are confirmed in the data notes: all ONS and Nomis sources are under the Open Government Licence. The Understanding Society teaching dataset was considered and dropped (see decision log).

## 8. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Holiday sprints (S2, S3) have less capacity | Phase 1 slips | Light scope in S2 and S3; follow the cut order; Phase 2 absorbs slippage |
| APS Confidence definition unclear | Wrong variances in the model | Confirm in technical notes in S1; record the assumption |
| Unemployment counts are small in some areas; values may be suppressed | Missing direct estimates | Profile in S1; treat suppressed areas as out-of-sample predictions in the model |
| ONS model uses inputs that are not public | Results cannot match exactly | Frame as an independent model compared with ONS, not a replication |
| Census and APS differ in definition and timing | Benchmark misleads | Treat Census as an imperfect benchmark; rely on simulation for exact coverage |
| Synthetic population is built from marginal tables | Simulation less realistic | Document the assumptions; test sensitivity to them |
| Nomis geography changes; ONS API is beta | Ingest or joins break | Pin geography types and parameters; cache raw responses; test the lookup |
| Learning new engineering tools takes longer than planned | Phase 2 overruns | Engineering work sits in Phase 2, which has slack before March |

## 9. Ways of working

- **Cadence:** plan at sprint start, check mid-sprint, review and retrospective at the end (Fridays). Tag a release at each sprint end (`v0.1` after S1, and so on).
- **Tracking:** one GitHub milestone per sprint (`S1` to `S11`). At the start of each sprint its work is split into GitHub issues, each small enough to finish within the sprint and linked to one or more requirement IDs; a requirement may need several issues. Issues are written from the [task template](../.github/ISSUE_TEMPLATE/task.md) and recorded with estimates in the [sprint log](sprint-log.md), whose rows are updated as issues close. A requirement's Status here becomes `Done` when all of its issues are closed.
- **Branching:** `main` holds only reviewed, released work; `development` is the integration branch. Each piece of work gets its own branch off `development` named after its issue (for example `feat/12-nomis-client`), merged back into `development` by pull request after self-review and green CI. At the end of each sprint, `development` is merged into `main` by pull request and tagged as a release.
- **Definition of done:** every issue meets the shared checklist in the [Definition of Done](definition-of-done.md) as well as its own acceptance criteria.
- **Commits:** small, plain-language messages; one logical change each.

## 10. Sprint reviews

Each sprint's review (what was done, what slipped and why, estimate vs actual, and changes for the next sprint) is written at the end of that sprint's section in the [sprint log](sprint-log.md).

## 11. Decision log

| Date | Decision | Reason |
|---|---|---|
| 2026-12-11 | Python first; R only for independent cross-checks | One main language; R gives an independent check |
| 2026-12-11 | Estimand changed from employment rate to ILO unemployment rate 16+ | Claimant count is a strong covariate for unemployment; ONS publishes model-based unemployment estimates to compare against; local unemployment is noisier, so modelling matters more |
| 2026-12-11 | Add ONS model-based estimates (`NM_127_1`) as a comparator | Turns the project into an independent check of an official method |
| 2026-12-11 | Drop the Understanding Society teaching dataset; use a simulation study instead | Different survey and no confirmed area identifier; simulation gives known truth for bias and coverage |
| 2026-12-11 | Replace reinforcement-learning allocation with optimal allocation rules; bandit kept as an extension | Standard survey-methodology approach, derivable by hand and easier to defend |
| 2026-12-11 | Validate three ways: simulation, Census 2021, ONS comparator | Each has different strengths; none alone is the truth |
| 2026-12-11 | R cross-checks: `sae` or `emdi` for Fay-Herriot, `survey` for raking | `survey` needs unit-level data, which only the simulation has |
| 2026-12-11 | Keep full engineering scope (CI, Docker, Prefect, two app pages) as deliberate practice, mostly in Phase 2 | Learning goal; Phase 2 gives time for it |
| 2026-12-11 | Two papers: stakeholder brief (S7) and full technical paper (S10) | Practise writing for both non-technical and technical audiences |
| 2026-12-11 | Extend plan to 11 sprints (to 26 Feb) | More time for engineering and the technical paper; Phase 1 still ends 29 Jan |
| 2026-12-15 | Track work as GitHub issues per sprint, with a sprint log and a shared definition of done | Small issues with acceptance criteria make progress measurable; the log keeps planned vs actual for each sprint's review |
| 2026-12-19 | Sprint 1 work carried into Sprint 2; Sprint 2 now finishes the data spike and adds CI; Census and pipeline foundations move to Sprint 3; direct estimates join the Fay-Herriot sprint | The carry-over filled Sprint 2's holiday capacity, and the pipeline needs the data first. Phase 1 is about one sprint behind; Phase 2 and the cut order absorb it |
| 2026-12-27 | Census variable `economic_activity_status_12a`, not `activity_last_week` | It keeps economically active full-time students separate, so the Census rate can be computed with or without them; it is the most detailed version, so the 4, 7 and 10-category versions can be rebuilt from it |
