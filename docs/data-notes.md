# Data notes

What each source is, exactly what was downloaded, and the decisions needed to compare the sources fairly. Read this before using any of the data.

Raw files live in `data/raw/`, which is git-ignored. Each raw file has a `.meta.json` record beside it with the request URL, retrieval time, row count and checksum. Every download can be repeated with `lle download <source>`. How the raw files become database tables is described in [pipeline.md](pipeline.md).

## 1. Sources downloaded

| Source | Command | Dataset | Raw file | Rows | Retrieved |
|---|---|---|---|---|---|
| Annual Population Survey (APS) | `lle download aps` | Nomis `NM_17_5` | `nomis/aps_unemployment_rate.csv` | 5,600 | 19 Dec 2026 |
| Claimant Count | `lle download claimant` | Nomis `NM_162_1` | `nomis/claimant_count.csv` | 32,490 | 19 Dec 2026 |
| ONS model-based unemployment estimates | `lle download model-based` | Nomis `NM_127_1` | `nomis/model_based_unemployment.csv` | 5,600 | 26 Dec 2026 |
| Census 2021 | `lle download census` | ONS Census 2021 API: `UR` × `ltla23` × `economic_activity_status_12a` | `census/economic_activity_ltla23.json` | 3,816 | 27 Dec 2026 |

The exact query for each source is in `src/local_labour_estimates/ingest/sources.py`. The reasons for the Census query are in section 1.1, and for every Nomis parameter in section 1.2. In each Nomis file the row count matches the `RECORD_COUNT` that Nomis reports, and there are no duplicate keys.

The Census file is JSON from the [ONS API](https://developer.ons.gov.uk/createyourowndataset/), not a Nomis CSV. It counts all usual residents (`UR`) in each 2023 local authority (`ltla23`) by economic activity status (12 categories). Its rows are observations, one per area and category: 318 areas × 12 categories = 3,816, matching the `total_observations` the API reports, with no blocked areas.

### 1.1 Census 2021 query and API

Checked against the live API and the ONS developer hub on 27 Dec 2026.

Query choices (`CENSUS_ECONOMIC_ACTIVITY` in `sources.py`):

- **Population `UR`:** all usual residents, the main Census population base. Economic activity applies from age 16; "Does not apply" holds the residents aged 15 and under (section 2.1).
- **Areas `ltla23`:** 2023 lower tier local authorities, 318 areas (England 296, Wales 22), on the same April 2023 boundaries and codes as the Nomis queries (section 4). The older `ltla` area type (331 areas) has the boundaries from before the April 2023 reorganisations; for example, it still has Allerdale, now part of Cumberland.
- **Variable `economic_activity_status_12a`:** the most detailed version of economic activity in the API. It counts the unemployed and keeps economically active full-time students separate, so the rate can be worked out with or without them. The coarser versions (`_4a`, `_7a`, `_10a`) group its categories, so they can be rebuilt by summing: for England and Wales the sums match the published coarser tables to within 3 people, the difference being perturbation (section 2.1). Its extra categories, such as self-employment, are candidate covariates.
- **Not `activity_last_week`:** its 8-category version gives the same totals (1,675,185 unemployed in England and Wales, equal to 12a categories 4 and 6) but does not separate economically active full-time students. Its 3-category version only splits employed from not employed, which gives no unemployment rate.

The ONS API:

- **Endpoint:** `https://api.beta.ons.gov.uk/v1/population-types/<population type>/census-observations?area-type=<area type>&dimensions=<a,b>`. Only population types of type "microdata", such as `UR`, can be used ([create a custom dataset](https://developer.ons.gov.uk/createyourowndataset/)).
- **One response holds the whole table,** with no paging. A query that would return too many rows is refused with status 403.
- **Response:** a JSON object with `observations`, `total_observations`, `total_areas`, `areas_returned`, `blocked_areas` and `links`. Each observation lists one option per dimension, the area first (`dimension_id`, `option_id`, `option`), and its count in `observation`.
- **Blocked areas:** ONS withholds a custom table for areas where it fails disclosure checks ([Protecting personal data in Census 2021 results](https://www.ons.gov.uk/peoplepopulationandcommunity/populationandmigration/populationestimates/methodologies/protectingpersonaldataincensus2021results)). `blocked_areas` appears to count them (section 10).
- **Rate limits:** 120 requests per 10 seconds and 200 per minute. Beyond that the API returns 429 with a `Retry-After` header, and ignoring it can lead to a block of up to an hour ([rate limiting guide](https://developer.ons.gov.uk/bots/)). A download is a single request. The guide also asks for a named, versioned User-Agent with no personal details, which the client sends.
- **Retirement:** the endpoint sent no `Deprecation` or `Sunset` headers, which ONS uses to announce that an endpoint will be retired ([retirement guide](https://developer.ons.gov.uk/retirement/)).

The download is refused unless the table has no blocked areas, every area and observation the API reports, exactly one observation for each area and category, a whole count of zero or more in every cell, and the 12 expected categories. A category missing from every area would still form a complete grid, which is why the category count is checked.

### 1.2 Nomis queries and API

The APS and Claimant Count queries were checked against the live API on 19 Dec 2026, and the model-based query on 26 Dec 2026.

Query choices (`sources.py`):

- **Geography `TYPE424`, in all three:** local authorities, district / unitary level, on April 2023 boundaries. APS and the model-based estimates cover the 350 Great Britain areas. Claimant Count also covers Northern Ireland, 361 areas in all; those areas stay in the raw file and are handled in the geography match (section 4). With the same boundaries, the three sources line up without re-mapping.
- **APS (`APS_UNEMPLOYMENT`, `NM_17_5`):**
  - `variable=83`: "Unemployment rate - aged 16+".
  - `date=2021-03,2021-06,2021-09,2026-06`: the three 12-month periods around Census day (21 March 2021), so the Census pairing could be chosen later (section 3), plus the latest period. The codes are explicit, not `latest`, so the same request always returns the same periods. The parameter is `date`, not `time`: `time` reads a pair of values as a range of every period between them.
  - **No `measures` filter:** all four measures (rate, numerator, denominator and confidence) are kept. Asking for the rate alone blanks the rate for areas whose confidence interval is unreliable, which is about half of them.
- **Claimant Count (`CLAIMANT_COUNT`, `NM_162_1`):** it comes from administrative records, so it has no sampling error, which makes it the model's main covariate (section 8).
  - `gender=0`, `age=0`: all genders, all ages 16+.
  - `measure=1,2,3`: 1 = claimant count; 2 = as a proportion of residents aged 16–64; 3 = as a proportion of economically active residents aged 16+. Measure 3 has the same denominator as the unemployment rate (section 3).
  - `measures=20100`: the value. The alternative, 20301 (percent), was blank for every area and measure when checked, so it adds nothing.
  - `date`: every month covered by the four APS periods, April 2020 to September 2021 and July 2025 to June 2026 (30 months). How the months are combined is in section 3.
- **ONS model-based (`MODEL_BASED_UNEMPLOYMENT`, `NM_127_1`):** ONS's own small-area estimates, the comparator for this project's estimates (section 7).
  - `item=1,2`: 1 = unemployment count; 2 = unemployment rate, both model based.
  - `date`: the same four periods as APS, so each model-based estimate has a matching direct estimate.
  - **No `measures` filter:** both the value and the confidence are kept.

The Nomis API, from its [help page](https://www.nomisweb.co.uk/api/v01/help), checked 15 Dec 2026:

- **Endpoint:** `https://www.nomisweb.co.uk/api/v01/dataset/<dataset id>.data.csv` with query parameters. Dataset IDs look like `NM_17_5`: "NM", the dataset number, then the version.
- **Paging:** each request returns at most 25,000 cells, the largest page allowed for anonymous use, and one CSV row holds one cell. `recordoffset` (zero-based) and `recordlimit` page through larger results. Each page repeats the header line.
- **Parameter names are not case-sensitive.**
- **Concurrent requests are limited,** so the client sends one request at a time.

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

### 2.1 Census 2021 measure

The Census validation (section 3) compares estimates with a rate built from the Census counts. The 12 categories of `economic_activity_status_12a` are grouped like this:

| Code | Census category | Counted as |
|---|---|---|
| -8 | Does not apply | Not in the population (aged 15 and under) |
| 1–3 | Economically active (excluding full-time students): in employment, as an employee, self-employed with employees, or self-employed without employees | Active: employed |
| 4 | Economically active (excluding full-time students): unemployed | Active: unemployed |
| 5 | Economically active and a full-time student: in employment | Active: employed |
| 6 | Economically active and a full-time student: unemployed | Active: unemployed |
| 7–11 | Economically inactive: retired, student, looking after home or family, long-term sick or disabled, other | Inactive |

> **Census unemployment rate** = unemployed (categories 4 and 6) ÷ economically active (categories 1 to 6) × 100, for usual residents aged 16 and over.

- **Full-time students who are working or looking for work are included,** as in the ILO definition the APS uses. The 12 categories keep them separate, so a rate without them can be tried as a sensitivity check.
- **"Does not apply" is the usual residents aged 15 and under.** Economic activity applies from age 16 ([ONS variable definition](https://www.ons.gov.uk/census/census2021dictionary/variablesbytopic/labourmarketvariablescensus2021/economicactivitystatus)). That definition also lists students and schoolchildren living away during term-time, but in this usual-resident table the category holds no one aged 16 or over: cross-tabulated with age (`resident_age_3a`) in the API, it is exactly the 11,031,169 residents of England and Wales aged 15 and under (checked 27 Dec 2026).
- **Summed over the 318 areas,** 1,675,198 unemployed ÷ 29,448,869 economically active gives 5.7%.

Caveats:

- **Census asks about one week, 15 to 21 March 2021, ending on Census day, and the answers are self-reported.** Looking for work counts over the four weeks from 22 February to 21 March. On the same variable definition page, ONS notes that the Census definition differs from the ILO definition used in the Labour Force Survey, so the two are not directly comparable, and advises care with Census 2021 labour market data because it was collected during a period of rapid change. The Census rate is a benchmark, not the truth.
- **Counts are protected by two disclosure controls** ([Protecting personal data in Census 2021 results](https://www.ons.gov.uk/peoplepopulationandcommunity/populationandmigration/populationestimates/methodologies/protectingpersonaldataincensus2021results), ONS, revised 9 March 2023):
  - **Targeted record swapping.** Households with unusual characteristics were swapped with similar households in nearby areas, changing the area of 7% to 10% of households. Swaps are within the same local authority except in rare cases, and keep the numbers of people and households in each area, so local authority figures are little affected.
  - **Cell key perturbation.** Each table has small amounts of noise added: in a typical table about 14% of counts change slightly, small counts most often. So sums over areas differ a little from national tables: 11,031,167 aged 15 and under summed over the 318 areas, against 11,031,169 in the England and Wales table.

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
- **Census 2021 covers England and Wales only.** Scotland held its census in 2022, so the Census validation covers 318 areas, not 350 (section 4).
- **Census asks about one week, and the question is self-reported.** It is a different measurement from the APS, so it is a benchmark, not the truth (section 2.1).

## 4. Geography match

Area codes compared across the three Nomis files and the Census file with `local_labour_estimates.geography.compare_area_codes`:

| Source | Areas |
|---|---|
| APS | 350 |
| Claimant Count | 361 |
| ONS model-based | 350 |
| Census 2021 | 318 |
| In all three Nomis sources | **350** |
| In all four sources | **318** |

- **The 350 Great Britain areas match exactly across the Nomis sources.** The codes are identical, and so are the area names.
- **All 318 Census areas are among the 350:** England's 296 and Wales's 22, with the same codes. The names match too, except that the Census leaves the suffix off three: Kingston upon Hull (", City of"), Herefordshire (", County of") and Bristol (", City of"). Sources are joined on codes, so this does not affect the join.
- **Not in the Census: Scotland's 32 areas** (codes beginning `S12`), present in all three Nomis sources. Scotland held its own census in 2022, so these areas are in the main estimates but not in the Census validation.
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
- **19 areas have a model-based rate but no model-based confidence** in the latest period, for example Cornwall, Wiltshire and County Durham. Most are large unitary authorities. Why ONS publishes no interval for them is still open; see section 7.
- **Census 2021 has no gaps.** Every one of its 318 areas has a count in all 12 categories, and none is zero. That includes City of London, Isles of Scilly and the five reorganised areas above, which the Census gives on their 2023 boundaries. Small counts are the most likely to have been perturbed (section 2.1); Isles of Scilly, for example, has 14 unemployed residents in category 4 and 1 in category 6.

## 6. Confidence measures

### 6.1 What the published Confidence value is

**APS (`NM_17_5`).** Confidence is the half-width of an approximate 95% confidence interval, in the same units as the estimate. For a rate that means percentage points. Nomis describes APS estimates as presented "together with approximate 95 per cent confidence intervals (in most cases)" ([Nomis APS article](https://www.nomisweb.co.uk/articles/210.aspx)). So:

> standard error = Confidence ÷ 1.96

For example, Darlington in Jul 2025 – Jun 2026 has a rate of 5.7% with Confidence 2.2, giving a standard error of about 1.12 percentage points.

**How Nomis calculates it.** The only published method is the 2005 APS publication rules ([Nomis publication rules](https://www.nomisweb.co.uk/articles/news/files/APS_publication_rules.pdf)):

- For a rate *p* (%), the standard error is 100 × √((*p*/100)(1 − *p*/100) / (*n* − 1)), where *n* is the number of sample observations behind the denominator.
- The interval is 1.96 standard errors either side.
- A design factor is applied only to estimates involving ethnicity.

So the published intervals assume simple random sampling. ONS's published design factors for ILO unemployment are mostly above 1: the median across local authorities is about 1.13 for 2025 ([LFS user guide, volume 6, Annex C](https://www.ons.gov.uk/file?uri=/employmentandlabourmarket/peopleinwork/employmentandemployeetypes/methodologies/labourforcesurveyuserguidance/volume6mainv2september2026.pdf)). The published intervals are therefore likely to understate the true sampling variance. No newer Nomis document confirms the 2005 method is still used.

**Numerator and denominator** are weighted population estimates, rounded to the nearest hundred, not sample counts. Darlington's 3,000 ÷ 52,700 = 5.69% matches the published 5.7%. The sample size *n* is not published.

**ONS model-based (`NM_127_1`).** Confidence is also treated as a 95% half-width. The ONS user guide gives intervals as the estimate ± 1.96 standard errors, and recovers the standard error as (upper limit − estimate) ÷ 1.96 ([ONS user guide, 2006](https://www.ons.gov.uk/file?uri=/employmentandlabourmarket/peopleinwork/employmentandemployeetypes/methodologies/subnationallabourmarket/modelbasedestimatesunemploymenttcm77252969.pdf)). The Nomis metadata for this dataset does not state it, so this is an assumption, checked against the published values (Darlington 5.3 ± 1.3).

### 6.2 Status codes

Descriptions as Nomis gives them, with counts for the APS Confidence measure in Jul 2025 – Jun 2026:

| Code | Nomis description | APS Confidence, latest period |
|---|---|---|
| A | Normal Value | 143 |
| G | Estimate and confidence interval unreliable since the group sample size is small (3-9) | 158 |
| F | Estimate and confidence interval not available since the group sample size is zero or disclosive (0-2) | 48 |
| Q | These figures are missing. | 1 |
| B | These figures are suppressed as statistically unreliable | 0 (appears on 3 numerators) |
| H | Estimate is less than 500 | 0 (appears on 2 numerators in 2021 periods) |

With status G, the rate is still published but the Confidence value is blank. With F, neither is published. The figures 3–9 and 0–2 count the sample cases of the measured group, here the unemployed.

### 6.3 What this means for the model

The Fay-Herriot model treats each area's sampling variance as known, but only 143 of the 301 published APS rates in the latest period come with one. Variances therefore have to be supplied for the other 158, and the method is a modelling decision, not ONS guidance. Options for Sprint 4 (FR-10, variance smoothing):

1. **A generalised variance function:** fit the relationship between published variances and the rate and denominator on the 143 areas, then predict for the rest.
2. **The simple random sampling formula,** with the sample size estimated from the denominator and the area's average grossing factor (LFS user guide, Annex B), and optionally a design factor from Annex C.
3. **Smoothing every variance,** including the published ones, since published variances are themselves noisy.

The chosen method and its sensitivity will be recorded here.

## 7. ONS model-based estimates: how they are made

From the ONS user guide (2006), the only full description ONS publishes ([user guide](https://www.ons.gov.uk/file?uri=/employmentandlabourmarket/peopleinwork/employmentandemployeetypes/methodologies/subnationallabourmarket/modelbasedestimatesunemploymenttcm77252969.pdf); linked from the [subnational labour market methodology page](https://www.ons.gov.uk/employmentandlabourmarket/peopleinwork/employmentandemployeetypes/methodologies/subnationallabourmarket)):

- **Model.** A random-effects model on the logit of the survey's direct estimate of the unemployment proportion, fitted to six age and sex cells within each area, with a random effect for each area.
- **Covariates.** The claimant count proportion for the cell and for the area (on the logit scale, with age and sex interactions), age and sex, region, and an area classification.
- **Estimate.** In effect, a weighted combination of the direct estimate and the regression (synthetic) estimate. The direct estimate gets more weight where the sample is larger.
- **Levels and benchmarking.** Modelled proportions are turned into levels, calibrated to direct survey totals for regions and national age and sex groups, and summed to the area. The rate is the modelled unemployment level divided by economically active people aged 16+.
- **Uncertainty.** The standard error combines model prediction error, sampling error in the survey population estimates and the between-area variation. The 95% interval is ± 1.96 standard errors.
- **Changes since 2006.** ONS announced in 2016 that the model would use the Claimant Count, including Universal Credit, in place of Jobseeker's Allowance ([regional labour market bulletin, June 2016](https://cy.ons.gov.uk/employmentandlabourmarket/peopleinwork/employmentandemployeetypes/bulletins/regionallabourmarket/june2016/pdf)). No newer method document was found, and the technical report the guide refers to is not published.

Coverage:

- Great Britain only, for every local authority.
- City of London and Isles of Scilly are excluded "for reasons of disclosure".
- 16 large unitary authorities formed by merging districts have a rate but no interval in every recent period, for example Cornwall, Wiltshire and County Durham. ONS gives no reason. A likely explanation is that their figures are sums of predecessor-district estimates, whose combined precision the guide says cannot be measured.

What this means for the comparison:

- **It is a comparator, not the truth.** It has its own model error, and its intervals are model-based.
- **It is not independent of this project's model.** Both use the Claimant Count as the main covariate, so close agreement is partly built in, and does not by itself validate either model. The Census comparison and the simulation study give the independent checks.
- **Shrinkage pulls extreme areas towards the average.** The guide warns that rankings are reliable only where intervals do not overlap.
- **Status.** Nomis lists the dataset as current, last updated October 2026. ONS describes it as official statistics in development.

## 8. Claimant Count and ILO unemployment

The Claimant Count is the number of people claiming Jobseeker's Allowance, plus Universal Credit claimants who are required to seek and be available for work ([Nomis Claimant Count notes](https://www.nomisweb.co.uk/sources/cc); [Claimant Count QMI](https://www.ons.gov.uk/employmentandlabourmarket/peopleinwork/employmentandemployeetypes/methodologies/claimantcountqmi)). It is counted on one day each month from administrative records. ONS says it "does not attempt to measure unemployment":

- **It can be lower than ILO unemployment.** Some unemployed people cannot claim or do not claim, for example full-time students and people over State Pension age.
- **It can be higher.** Some people in low-paid work, and some economically inactive people, can claim Universal Credit.
- **Universal Credit widened who is counted,** so levels after its roll-out are not comparable with earlier years.

ONS notes that it is widely used as an indicator for small areas, because eligibility differences are fairly stable between areas and over short periods. That is why it is used here as a covariate, never as a measure of unemployment.

## 9. Licences

| Source | Licence | Attribution |
|---|---|---|
| APS, Claimant Count and model-based estimates (via Nomis) | Open Government Licence ([Nomis copyright](https://www.nomisweb.co.uk/home/copyright.asp)) | "Source: Office for National Statistics" |
| ONS website and Census 2021 (ONS API) | Open Government Licence v3.0 ([ONS terms](https://www.ons.gov.uk/help/termsandconditions); [ONS developer hub](https://developer.ons.gov.uk/)) | "Source: Office for National Statistics licensed under the Open Government Licence v.3.0" |

Outputs of this project are derived from these sources, so they carry: "Adapted from data from the Office for National Statistics licensed under the Open Government Licence v.3.0". Maps also need "Contains OS data © Crown copyright and database right [year]" ([ONS geography licences](https://www.ons.gov.uk/methodology/geography/licences)).

Raw data is not redistributed in this repository; anyone can download it again with `lle download`.

## 10. Open questions

- Is the 2005 simple-random-sampling method still how Nomis calculates APS intervals?
- Why do 16 merged unitary authorities have no model-based interval?
- What exactly does the current ONS model use, since the 2016 change and after the 2027 APS reweighting?
- APS is still weighted to 2022-based population estimates, with reweighting planned. Recent figures may be revised.
- What exactly does the ONS API's `blocked_areas` count? It is taken to be the areas withheld by disclosure checks, but the ONS developer hub does not document the field. It was 0 for the Census table used here, and the client refuses any table where it is not.
