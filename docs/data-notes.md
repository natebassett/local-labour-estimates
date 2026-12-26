# Data notes

What each source is, exactly what was downloaded, and the decisions needed to compare the sources fairly. Read this before using any of the data.

Raw files live in `data/raw/`, which is git-ignored. Each raw file has a `.meta.json` record beside it with the request URL, retrieval time, row count and checksum. Every download can be repeated with `lle download <source>`.

## 1. Sources downloaded

| Source | Command | Nomis dataset | Raw file | Rows | Retrieved |
|---|---|---|---|---|---|
| Annual Population Survey (APS) | `lle download aps` | `NM_17_5` | `nomis/aps_unemployment_rate.csv` | 5,600 | 19 Dec 2026 |
| Claimant Count | `lle download claimant` | `NM_162_1` | `nomis/claimant_count.csv` | 32,490 | 19 Dec 2026 |
| ONS model-based unemployment estimates | `lle download model-based` | `NM_127_1` | `nomis/model_based_unemployment.csv` | 5,600 | 26 Dec 2026 |

The exact query for each source, with the reason for every parameter, is in `src/local_labour_estimates/ingest/sources.py`. In each file the row count matches the `RECORD_COUNT` that Nomis reports, and there are no duplicate keys.

Census 2021 is downloaded in Sprint 3 (#6).

## 2. Estimand

The quantity being estimated, for each local authority *d*:

> **The ILO unemployment rate for people aged 16 and over:** the number of unemployed residents aged 16+ divided by the number of economically active residents aged 16+, over a 12-month APS period.

| Part | Definition |
|---|---|
| Population | Residents aged 16 and over |
| Measure | ILO unemployment rate: unemployed ÷ economically active, as a percentage |
| Areas | Local authorities, district / unitary level, on April 2023 boundaries (Nomis `TYPE424`) |
| Scope | Great Britain: 350 areas (England 296, Scotland 32, Wales 22) |
| Main period | July 2025 to June 2026, the latest APS period when downloaded |
| Validation period | October 2020 to September 2021 (see section 3) |

Northern Ireland is out of scope: neither APS nor the ONS model-based estimates cover it (section 4).

The direct estimate of this quantity is the APS `Variable` measure for variable 83, "Unemployment rate - aged 16+".

## 3. Period pairing

APS estimates pool interviews over 12 months, so each other source has to be matched to a 12-month window.

| Use | APS | Claimant Count | ONS model-based | Census 2021 |
|---|---|---|---|---|
| Main estimates | Jul 2025 – Jun 2026 | Mean of the 12 monthly values, Jul 2025 – Jun 2026 | Jul 2025 – Jun 2026 | — |
| Census validation | Oct 2020 – Sep 2021 | Mean of the 12 monthly values, Oct 2020 – Sep 2021 | Oct 2020 – Sep 2021 | Census day, 21 March 2021 |
| Sensitivity checks | Apr 2020 – Mar 2021 and Jul 2020 – Jun 2021 | Mean over the same months | The same periods | — |

Reasons:

- **Oct 2020 – Sep 2021 for the Census comparison.** Of the available 12-month periods, it is the one centred closest to Census day: its midpoint is the end of March 2021. A period ending in March 2021 would put Census day at the edge of the window rather than in the middle. The two neighbouring periods are kept as sensitivity checks, because the choice is a judgement.
- **Mean of 12 monthly claimant values.** APS interviews are spread across the whole 12 months, so the matching covariate is the average over the same months, not a single month.
- **Claimant rate measure.** The main covariate is measure 3, claimants as a proportion of economically active residents aged 16+, because it has the same denominator as the unemployment rate. Measure 2 (proportion of residents aged 16–64) is kept for comparison.
- **The same periods for the model-based estimates.** ONS publishes them for the same 12-month periods as APS, so they pair one to one.

Caveats:

- **The 2020–21 periods fall during the COVID-19 pandemic.** Furloughed workers were counted as employed but temporarily away from work, and the Claimant Count rose partly because of changes to benefit eligibility. Relationships between claimants and unemployment in 2020–21 may differ from those in 2025–26.
- **Census 2021 covers England and Wales only.** Scotland held its census in 2022, so the Census validation covers 318 areas, not 350.
- **Census asks about one week, and the question is self-reported.** It is a different measurement from the APS, so it is a benchmark, not the truth.

## 4. Geography match

Area codes compared across the three Nomis files with `local_labour_estimates.geography.compare_area_codes`:

| Source | Areas |
|---|---|
| APS | 350 |
| Claimant Count | 361 |
| ONS model-based | 350 |
| In all three | **350** |

- **The 350 Great Britain areas match exactly.** The codes are identical, and so are the area names.
- **Unmatched: 11 Northern Ireland areas**, present in Claimant Count only. They are out of scope (section 2) and are listed here rather than dropped silently:

| Code | Area |
|---|---|
| N09000001 | Antrim and Newtownabbey |
| N09000002 | Armagh City, Banbridge and Craigavon |
| N09000003 | Belfast |
| N09000004 | Causeway Coast and Glens |
| N09000005 | Derry City and Strabane |
| N09000006 | Fermanagh and Omagh |
| N09000007 | Lisburn and Castlereagh |
| N09000008 | Mid and East Antrim |
| N09000009 | Mid Ulster |
| N09000010 | Newry, Mourne and Down |
| N09000011 | Ards and North Down |

## 5. Gaps within matched areas

Matching codes does not mean every area has a value in every period. Rate values published, by period:

| Period | APS rate | APS confidence | Model-based rate | Model-based confidence |
|---|---|---|---|---|
| Apr 2020 – Mar 2021 | 301 | 161 | 343 | 330 |
| Jul 2020 – Jun 2021 | 303 | 171 | 343 | 330 |
| Oct 2020 – Sep 2021 | 296 | 166 | 343 | 330 |
| Jul 2025 – Jun 2026 | 301 | 143 | 348 | 329 |

Known gaps:

- **City of London and Isles of Scilly** have no APS rate and no model-based rate in any period. Their populations are very small. Whether they get a model-only estimate or are excluded is decided when the model is built, and the decision will be recorded here.
- **Five areas have no model-based estimate for the 2020–21 periods:** Cumberland, Westmorland and Furness, North Yorkshire, Somerset and North Northamptonshire. All were created by local government reorganisation between April 2021 and April 2023. APS does publish rates for them on the new boundaries, so they have direct estimates but no comparator in the validation period.
- **Isles of Scilly has no claimant rate on measure 3** (economically active denominator). Measure 2 is available.
- **19 areas have a model-based rate but no model-based confidence** in the latest period, for example Cornwall, Wiltshire and County Durham. Most are large unitary authorities. Why ONS publishes no interval for them is still open; see section 6.

## 6. Confidence measures and methodology

To be completed in #8: what the published Confidence values mean, how they become standard errors, how ONS builds its model-based estimates, and the licence for each source.
