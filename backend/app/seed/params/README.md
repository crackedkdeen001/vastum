# Seed parameters (DA-SYN)

The seed generator (`uv run python -m app.seed.cli`, BE-SEED) reads two CSV files from this folder.

**The files here are placeholders.** The data analyst's real `item_parameters.csv` and `region_drivers.csv` (DA-NB-03) replace them with **no code change**, as long as they keep:
- the same file names;
- the same column names (extra columns are ignored, and column order doesn't matter).

To try other files without replacing these, run `--params <folder>`.

The loader (`app/seed/params.py`) checks every row. A bad file stops the seed with a message naming the file, the row (the header is row 1) and the column.

## item_parameters.csv: one row per catalogue item

| Column | Type | Meaning | Rule |
|---|---|---|---|
| `item_code` | text | Stable key for the item. Seeds the item's random streams and its event ids, so keep codes stable between versions | Unique |
| `name` | text | Catalogue name shown in the app | Required |
| `category` | text | `drug`, `consumable`, `reagent`, `equipment` or `other` (BE-DM-04) | One of these |
| `base_unit` | text | Unit quantities are counted in (e.g. `vial`, `pair`) | Required |
| `pack_size` | whole number | Units per pack. Orders are rounded **up** to whole packs | ≥ 1 |
| `unit_cost_ngn` | number | Unit cost in naira (DA-SYN-01). Stored as integer kobo. The analyst converts the DA-SRC-02 USD prices at one stated rate | > 0 |
| `shelf_life_days` | whole number or blank | Shelf life of a fresh batch (DA-SYN-06). Blank means the item has no expiry | Drugs **180–730** (required); consumables **1,095+**; reagents **90–365**; equipment and other have no limit |
| `lead_time_days` | whole number | Usual days from order to delivery (DA-SYN-05). Clamped to 3–30 when used, and lengthened by 50% in the Acute Pandemic phase | ≥ 1 |
| `waste_weight_grams` | number | Packaged weight of one unit, for kg of waste (DA-SYN-11, DA-MET-10) | ≥ 0 |
| `driver_group` | text | Which quarterly driver scales its usage (DA-SYN-03): `respiratory`, `icu`, `general_ward`, `theatre` or `chronic` | One of these |
| `usage_emergency`, `usage_pharmacy`, `usage_theatre`, `usage_maternity`, `usage_male_ward` | number | Base weekly usage in base units for each department, at driver index 1.0 (DA-SYN-02). Fractions are fine for slow movers | ≥ 0, and at least one above 0 |
| `usage_cv` | number | Week-to-week usage variation as a coefficient of variation (DA-SYN-04) | 0.15–0.30 |

**Derived, not in the file:**
- **Home department:** an item used by exactly one department is stocked there; anything else is stocked in Pharmacy, the central store. Stock-ins and expiry write-offs are logged against the home department, which is how the Theatre expiry rate is measured.
- **Reorder level (BE-DM-04):** base weekly usage × (lead time ÷ 7 + 2 weeks of safety stock).

**Slow movers:** when a department's driven weekly mean is under 10 units, the generator draws Poisson counts instead of applying `usage_cv`, because stock is in whole units.

## region_drivers.csv: one row per quarter

| Column | Type | Meaning | Rule |
|---|---|---|---|
| `year_quarter` | text | Quarter label in the official format, e.g. `2020 Q2` | Continuous quarters, no gaps or duplicates; must include all four 2019 quarters |
| `pandemic_phase` | text | Official phase of the quarter: `Pre-Pandemic`, `Acute Pandemic`, `Recovery` or `Post-Pandemic` | One of these |
| `respiratory` | number | Driver for respiratory items: the region's `respiratory_illness_pct` | > 0 |
| `icu` | number | Driver for ICU items: `icu_occupancy_pct` | > 0 |
| `general_ward` | number | Driver for general ward consumables: `beds_per_1000 × avg_length_of_stay_days` | > 0 |
| `theatre` | number | Driver for theatre items: inverse of `elective_wait_weeks` (fewer procedures while waits are long, a surge as the backlog clears) | > 0 |
| `chronic` | number | Driver for chronic-disease drugs: `cardiovascular_prevalence_pct` and `diabetes_prevalence_pct` combined | > 0 |

**Indexing (DA-SYN-03):** the loader divides each driver column by its 2019 average, so 2019 averages exactly 1.0. The file can therefore hold either indexes or the raw regional figures.

**Phase dates** come only from the `pandemic_phase` column. The generator never hard-codes them, so the official phase dates apply as soon as the analyst's file is dropped in.

**Coverage:** the seed range (`--from` / `--to`, default 2018-01-01 to 2024-12-31) must lie inside the quarters in this file.

## About the placeholder values

| Topic | Placeholder choice |
|---|---|
| Region | One Nigerian region (NGA-R01) |
| Pandemic phases | Pre-Pandemic 2018 Q1–2019 Q4, Acute Pandemic 2020 Q1–2021 Q2, Recovery 2021 Q3–2022 Q4, Post-Pandemic 2023 Q1–2024 Q4. Replace with the official dates |
| Driver shapes | Respiratory peaks at 2.3 in 2020 Q2. ICU follows it more gently. Theatre dips to 0.45 in Acute, then surges to about 1.4 in 2022 as the elective backlog clears. Chronic drifts up about 1.5% a year. General ward is almost flat |
| Prices | Rough Lagos 2019 NGN prices, not DA-SRC-02 |

## Facility behaviour (code constants, not in these files)

These live in `app/seed/simulation.py` and are placeholders until the analyst confirms them:
- A weekly order review uses the last 4 weeks' usage, with 2 weeks of safety stock and 4 weeks of cover.
- Orders are over-ordered by 20–50% (DA-SYN-07).
- During Acute, respiratory and ICU items are panic-bought at 2× once they have run out, and the store keeps reordering at twice its usual level.
- During Acute, suppliers ration respiratory and ICU deliveries to 30–60% of the order.
- Other waste runs at 2–4% of usage (DA-SYN-09).
- The share of short-dated deliveries is **calibrated automatically**, so drug expiry is about 8.5% and Theatre about 13% of received value over 2018–2024 (DA-SYN-08).
