# Functional Spec — Data Analysis

Nov 29, 2026 · @Kamadeen Baiyewu Olumuyiwa

The data analyst owns the evidence: real datasets with sources, the metric definitions every other part of the system must follow, the forecasting notebook, the interactive dashboard and the impact assessment. Document 4 of 4; read the PRD first.

## DA-0. Scope and handoffs

**Covers PRD features:** F3 (metric definitions), F5 (full dashboard), F6 (model selection), plus the hackathon deliverables: the analytical report the challenge brief requires (DA-BRF), dataset, notebooks, trained model, dashboard and impact assessment.

**Requirement IDs:** DA-SRC (sources), DA-MET (metrics), DA-SYN (synthetic data), DA-NB (notebook), DA-MOD (model), DA-DSH (dashboard), DA-IMP (impact), DA-AC.

**Handoffs — who needs what, and when:**

| From analyst | To | Needed by | Used in |
| --- | --- | --- | --- |
| DA-MET metric formulas | Backend | Day 1 | BE-VIEW, BE-API-20–23 |
| DA-SYN parameters | Backend | Day 1–2 | BE-SEED |
| DA-MOD chosen model and settings | Backend | Before the AI phase | BE-AI-01 |
| Dashboard embed URL | Frontend | Before demo build | BE-API-31, FE-ANA |
| DA-IMP results | Everyone | Before slides | Pitch, slides, proposal |

| From | To analyst | Used in |
| --- | --- | --- |
| Backend | Read-only access to BE-VIEW views | Dashboard, notebook |
| Backend | Seeded database (BE-SEED) | Notebook, dashboard, impact |

## DA-SRC. Datasets and sources

The official hackathon dataset is the primary source. It is synthetic and covers health system capacity, outcomes, workforce and spending by region and quarter. It has **no supply, stock, waste or procurement fields**. Supply and waste figures therefore come from the app's simulated facility ledger, which is driven by the official dataset (DA-SYN). Say this plainly in the method notes, proposal and slides.

| ID | Source | Use | Notes |
| --- | --- | --- | --- |
| DA-SRC-01 | [Official 10Alytics Health Track dataset](https://drive.google.com/drive/folders/1yzjchjj5GMOLUcM-bXeISxjlqzgCXSly): country.csv, date.csv, health\_system.csv, fact\_health\_performance.csv, workforce.csv, DATA\_DICTIONARY.md, CHALLENGE\_BRIEF.docx | Primary analysis (DA-BRF) and the demand drivers for the simulated facility ledger (DA-SYN) | Synthetic. 2018 Q1–2024 Q4 by quarter; 32 countries, 212 fictional regions (Nigeria has 4); spending in USD. Quarterly series have no seasonal pattern by design. The dictionary calls the fact file health\_performance.csv; the folder file is fact\_health\_performance.csv |
| DA-SRC-02 | [USAID Supply Chain Shipment Pricing Data](https://data.amerigeoss.org/dataset/supply-chain-shipment-pricing-data) | Unit prices and pack sizes for items only (the official dataset has none) | Real data, 2006–2015. Licence CC BY-ND 4.0: cite it, and check the no-derivatives term before publishing a modified copy |
| DA-SRC-03 | [USAID GHSC-PSM Health Commodity Delivery dataset](https://catalog.data.gov/dataset/usaid-global-health-supply-chain-program-procurement-and-supply-management-ghsc-psm-health) | Lead times and price sanity checks | Real data |
| DA-SRC-04 | [Supply Chain Brain: 7–10% of medical products expire on shelves (Cardinal Health estimate)](https://supplychainbrain.com/articles/print/24833-a-prescription-for-the-ills-of-medical-supply-chains) | Baseline expiry rate for the simulated ledger | Industry estimate, US context |
| DA-SRC-05 | [Owens & Minor / AORN: 13% average expired-product waste in operating rooms](https://www.owens-minor.com/?p=1020982) | Higher expiry rate for the Theatre department | Survey, US context |
| DA-SRC-06 | [Abdulkadir et al. (2025), revolving fund medicine stockouts in Nigeria](https://researchonline.ljmu.ac.uk/id/eprint/26497/) | Nigerian context in the problem statement | Qualitative |
| DA-SRC-07 | [Ege & Adeyi, Drug supply chain in Lagos public secondary facilities](https://journals.unilag.edu.ng/index.php/UJTL/article/download/2179/1717) | Lagos context | Qualitative |

| ID | Requirement |
| --- | --- |
| DA-SRC-08 | Keep raw downloads unchanged in data/raw with a SOURCES.md listing URL, access date and licence |
| DA-SRC-09 | Processed tables go in data/processed with a data dictionary (column, type, unit, meaning) |
| DA-SRC-10 | Every visual built on DA-SRC-01 or the simulated ledger carries the footer "Synthetic data — simulated for the 10Alytics Hackathon; not real-world evidence" (required by the challenge brief) |
| DA-SRC-11 | Never cite DA-SRC-01 figures as real-world evidence. Real-world claims cite DA-SRC-02 to 07 only |
| DA-SRC-12 | In the data model, keep health\_system → country inactive or omit it (two filter paths to country make the model ambiguous, per the dictionary) |

## DA-BRF. Challenge brief: required analysis and report

The brief casts the team as healthcare operations analysts advising a regional health authority board. Judges expect an analytical report on DA-SRC-01 in addition to the app.

| ID | Analysis area (from the brief) | Cut to start from | Bridge to our product |
| --- | --- | --- | --- |
| DA-BRF-01 | Pandemic shock in acute care | ICU occupancy pre vs acute pandemic by country; ED 4-hour performance by quarter (find the lowest point); respiratory illness through the phases and when it recovered | Demand surges are when supplies run out and when panic over-ordering creates later expiry |
| DA-BRF-02 | Elective backlog and recovery | Elective waits 2019 vs 2021 overall and by country (count countries that moved by a similar amount); Nordics and Germany after 2021 quarterly; UK vs EU members year by year | Backlog recovery means more planned procedures, so a predictable rise in theatre consumables |
| DA-BRF-03 | Health spending | Health spend per person, UK vs EU members, whole-period average and year by year | Sets the budget context for waste as a share of spend |
| DA-BRF-04 | Workforce under strain | Burnout by year and its peak; vacancy rate vs burnout scatter for every region and survey year; UK vs EU vacancies; burnout after 2022, UK vs other high-income countries | Strained staff cannot spend time counting stock: the case for fast logging and automated analysis |
| DA-BRF-05 | Long-running disease trends | Cardiovascular and diabetes trends by WHO region; cancer incidence, high vs low income (discuss what "recorded" means) | Chronic-disease demand is steady and forecastable, so it suits reorder automation |

| ID | Report requirement (from the brief) |
| --- | --- |
| DA-BRF-06 | Executive summary: three to five key findings, each with its measured number, plus one headline recommendation for the board |
| DA-BRF-07 | Detailed analysis: visualisations covering capacity, supply availability, wastage and procurement, and environmental impact. Capacity visuals come from DA-SRC-01; supply, wastage, procurement and environmental visuals come from the simulated facility ledger and DA-IMP. Every visual carries the DA-SRC-10 footer |
| DA-BRF-08 | Method notes: the measure, filters and period behind every headline number, including derived formulas |
| DA-BRF-09 | Actionable insights: recommendations for the scenario, with caveats wherever the data cannot show a cause |
| DA-BRF-10 | A tested pattern that is not there is a valid finding: report it with the cut used |
| DA-BRF-11 | Nigeria angle: where a cut allows it, show Nigeria's 4 regions against the lower-middle-income group and the African Region |

## DA-MET. Metric definitions (shared contract)

These formulas are binding for the backend views (BE-VIEW), the API (BE-API-20–23), the app's KPI cards and the dashboard. All use ACCEPTED events only, with reversals netted out, grouped by Africa/Lagos date. Change them only by editing this table and telling backend.

| ID | Metric | Formula | Unit |
| --- | --- | --- | --- |
| DA-MET-01 | Total spend | Σ (STOCK\_IN quantity × batch unit\_cost) in period | NGN |
| DA-MET-02 | Waste value (M1) | Σ (WASTE quantity × batch unit\_cost) in period | NGN |
| DA-MET-03 | Waste rate (M2) | Waste value ÷ (Usage value + Waste value) in period, where Usage value = Σ USAGE quantity × unit\_cost. Uses consumption rather than spend so a large one-off purchase does not distort it | % |
| DA-MET-04 | Expiry loss (M3) | Waste value where waste\_reason = EXPIRED | NGN |
| DA-MET-05 | Stockout events (M4) | Count of item-days flagged in vw\_stockouts (BE-RULE-10) | count |
| DA-MET-06 | Items near expiry | Distinct items with a batch where on\_hand > 0 and days\_to\_expiry ≤ 30 | count |
| DA-MET-07 | Items below reorder | Distinct items where on\_hand ≤ reorder\_level | count |
| DA-MET-08 | At-risk value | Σ at\_risk\_qty × unit\_cost over vw\_expiry\_risk | NGN |
| DA-MET-09 | Days of stock | on\_hand ÷ (average daily usage over the last 28 days) | days |
| DA-MET-10 | Waste avoided (M6) | Baseline waste quantity − projected waste quantity, × item waste\_weight\_grams ÷ 1,000 | kg |
| DA-MET-11 | Projected saving (M5) | Σ estimated\_saving of OPEN + DONE recommendations in period | NGN |
| DA-MET-12 | Forecast accuracy | Mean absolute percentage error (MAPE) and mean absolute error (MAE) on a held-out final 8 weeks | % and units |

## DA-SYN. Synthetic data parameters

The official dataset has no supply data, so the facility ledger is simulated. The analyst produces a parameter file that the backend seed generator (BE-SEED) reads. The simulated facility sits in one official Nigerian region (system\_code NGA-R01 unless the team picks another), and its demand moves with that region's quarterly figures, so the app's supply story and the report's capacity story share one timeline (2018 Q1–2024 Q4).

| ID | Parameter | Per | Rule |
| --- | --- | --- | --- |
| DA-SYN-01 | Unit cost | item | From DA-SRC-02 unit prices in USD; the app shows NGN converted at one stated exchange rate (record rate and date) |
| DA-SYN-02 | Base weekly usage | item × department | Set so the catalogue spans fast movers (gloves, syringes) to slow movers (specialist drugs) |
| DA-SYN-03 | Demand drivers | item group × quarter | Scale base usage by the region's quarterly figures from DA-SRC-01: respiratory items by respiratory\_illness\_pct; ICU items by icu\_occupancy\_pct; general ward consumables by beds\_per\_1000 × avg\_length\_of\_stay\_days; theatre items inversely to elective\_wait\_weeks (longer waits mean fewer procedures done); chronic-disease drugs by cardiovascular\_prevalence\_pct and diabetes\_prevalence\_pct. Each driver is indexed to its 2019 average = 1.0 |
| DA-SYN-04 | Usage noise | item | Weekly usage drawn around the driven mean with 15–30% variation. No extra seasonality: the official series have none by design |
| DA-SYN-05 | Lead time (days) | item | From DA-SRC-02/03 delivery timing; clamp to 3–30 days. Lengthen by 50% during the Acute Pandemic phase |
| DA-SYN-06 | Shelf life (days) | item | Drugs 180–730; consumables 1,095+; reagents 90–365 |
| DA-SYN-07 | Ordering behaviour | facility | Reorders when stock looks low, over-ordering by 20–50%. In the Acute Pandemic phase, panic-buy respiratory and ICU items at 2×, which creates expiry waste in the Recovery phase |
| DA-SYN-08 | Expiry rate | facility | Tune so 7–10% of received drug value expires overall (DA-SRC-04); Theatre around 13% (DA-SRC-05) |
| DA-SYN-09 | Other waste reasons | item | Damaged, spoiled, lost and overstock disposal together about 2–4% of usage |
| DA-SYN-10 | Planted stories | — | Match BE-SEED-05: Acute Pandemic stockouts of respiratory items, Recovery-phase expiry pile-up from panic-buying, and a theatre surge as the elective backlog clears |
| DA-SYN-11 | Waste weight (grams per unit) | item | Typical packaged weight; record assumptions in the data dictionary |

**Validation of the simulated ledger (in the notebook):** it must reproduce DA-SYN-08 within ±2 percentage points, show usage tracking the DA-SYN-03 drivers on a plot against the official regional series, and contain the planted stories.

## DA-NB. Notebook structure

One notebook per stage, numbered so they run top to bottom from a clean checkout. Each starts with a short markdown cell stating its purpose, inputs and outputs.

| ID | Notebook | Contents | Output |
| --- | --- | --- | --- |
| DA-NB-01 | 01\_official\_data | Load DA-SRC-01, check row counts against the dictionary (32 / 28 / 212 / 5,936 / 1,484), types, nulls and key integrity; build the star model | data/processed/official\_\*.csv |
| DA-NB-02 | 02\_brief\_analysis | DA-BRF-01 to 05, one section per area, each ending with its finding and number (or a clear "no pattern found" with the cut used) | Findings list + visuals for the report |
| DA-NB-03 | 03\_simulation\_parameters | Prices from DA-SRC-02/03; demand drivers from the chosen Nigerian region (DA-SYN-03) | data/processed/item\_parameters.csv, region\_drivers.csv |
| DA-NB-04 | 04\_ledger\_eda | Read the seeded ledger through the BE-VIEW views; waste by reason, category, department and pandemic phase; DA-SYN validation checks | Charts + findings list |
| DA-NB-05 | 05\_forecast\_model | Model comparison per DA-MOD | Chosen method and settings (handed to backend) |
| DA-NB-06 | 06\_impact | Impact calculation per DA-IMP | Impact table for the report and slides |

## DA-MOD. Forecast model selection

| ID | Requirement |
| --- | --- |
| DA-MOD-01 | Target: weekly usage quantity per item (vw\_usage\_weekly), forecast 8 weeks ahead |
| DA-MOD-02 | Hold out the final 8 weeks of the 2018–2024 ledger as the test set; never tune on it. Also report accuracy separately for the Acute Pandemic phase, where any model will struggle |
| DA-MOD-03 | Compare at least: naive (last week repeated), 4-week moving average, simple exponential smoothing, and exponential smoothing with trend. Skip yearly seasonality: the official drivers have none by design |
| DA-MOD-04 | Report MAPE and MAE per method, overall and for the top 10 items by spend (DA-MET-12). Items with near-zero usage use MAE only |
| DA-MOD-05 | Choose the simplest method that beats naive on MAE by at least 10%. Hand backend: method name, smoothing parameters or how to fit them, and minimum history length |
| DA-MOD-06 | Back-test the reorder rule (BE-AI-02) on the test period: how many stockouts and how much expiry it would have produced vs the seeded ordering behaviour. This feeds DA-IMP |

## DA-DSH. Dashboard

Built in the analyst's chosen dashboard tool, reading only the BE-VIEW views through a read-only connection. Published with an embeddable URL handed to backend for BE-API-31. Public embeds must use synthetic data only.

| ID | Page | Visuals | Filters |
| --- | --- | --- | --- |
| DA-DSH-01 | Board summary | The 3–5 headline findings (DA-BRF-06) as KPI tiles with numbers; headline recommendation | Pandemic phase |
| DA-DSH-02 | System capacity (official data) | DA-BRF-01 and 02: ICU occupancy, ED 4-hour, respiratory illness, elective waits by phase and country | Country, WHO region, income group, phase |
| DA-DSH-03 | Workforce, spending and disease (official data) | DA-BRF-03 to 05: spend per person, burnout and vacancy scatter, disease trends | Country, WHO region, income group, year |
| DA-DSH-04 | Facility supplies and waste (app ledger) | KPI tiles for DA-MET-01 to 07; spend vs waste trend; waste by reason, department and pandemic phase; top 10 wasted items; expiry watch | Period, department, category |
| DA-DSH-05 | Forecasts | Actual vs forecast for a selected item; error by item; items below reorder point | Item, category |
| DA-DSH-06 | Impact | Baseline vs projected waste value, expiry loss, stockouts, kg waste and CO₂e (DA-IMP) | Scenario |

| ID | Requirement |
| --- | --- |
| DA-DSH-06 | Every app-ledger number must equal the same number from BE-API-20–23 for the same filters (spot-check 5 values before demo). Every page shows the DA-SRC-10 synthetic data footer |
| DA-DSH-07 | Each page has a one-line headline stating its main finding with a number |
| DA-DSH-08 | Works at the width of a laptop screen inside the app's embed frame; no horizontal scrolling |
| DA-DSH-09 | Refresh at least daily after the nightly AI job (02:00), or live if the tool supports direct query |

## DA-IMP. Impact assessment

Compares a baseline (the seeded ordering behaviour, DA-SYN-07) with a projected scenario (the same demand, but ordering and actions follow the app's recommendations), over the 8-week test period and annualised.

| ID | Requirement |
| --- | --- |
| DA-IMP-01 | Projected scenario: replay the test-period demand with BE-AI-02 reorder quantities and assume EXPIRY\_RISK recommendations are acted on at a stated rate (default 50%; also report 25% and 75%) |
| DA-IMP-02 | Operational metrics, baseline vs projected: waste value, expiry loss, waste rate, stockout events, average days of stock (DA-MET-02 to 05, 09) |
| DA-IMP-03 | Environmental metrics: kg of waste avoided (DA-MET-10) and CO₂e avoided = kg avoided × an emission factor for incineration of healthcare waste from a published source, cited by DA-SRC ID. Add the source to DA-SRC before using it |
| DA-IMP-04 | Annualise by scaling the 8-week result × 6.5; label it clearly as an estimate |
| DA-IMP-05 | Scale-up figure for the pitch: per-facility annual saving × a stated number of facilities, with the assumption written next to it |
| DA-IMP-06 | Output a one-page impact table and three headline sentences, each with its number and assumption, for the slides and proposal |
| DA-IMP-07 | State limitations: synthetic ledger, US-sourced waste benchmarks, acting rate assumption |

## DA-AC. Deliverables and acceptance criteria

| ID | Deliverable | Done when |
| --- | --- | --- |
| DA-AC-01 | Analytical report | Executive summary, detailed analysis, method notes and actionable insights per DA-BRF-06 to 09; all five analysis areas covered; footer on every visual |
| DA-AC-02 | Dataset with sources | data/raw and data/processed exist; SOURCES.md lists every DA-SRC with URL, access date, licence; data dictionary complete |
| DA-AC-03 | Metric definitions | DA-MET agreed with backend on day 1; BE-VIEW built to match |
| DA-AC-04 | Simulation parameters | Parameter and driver files delivered; seeded ledger passes the DA-SYN validation checks |
| DA-AC-05 | Notebooks | All six run top to bottom without errors on a fresh checkout |
| DA-AC-06 | Model | Chosen method beats naive by ≥ 10% MAE on the held-out 8 weeks; settings handed to backend |
| DA-AC-07 | Dashboard | All six pages live, embed URL delivered, 5 spot-checked values match the API |
| DA-AC-08 | Impact assessment | Impact table and three headline sentences delivered, with assumptions and limitations |
