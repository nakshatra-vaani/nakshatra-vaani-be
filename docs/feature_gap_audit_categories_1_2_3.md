# Feature Gap Audit — Categories 1, 2, 3

> Generated from comprehensive codebase audit on 2026-03-06

---

## Current State Summary

### Existing Reports (app/core/reports/)

| Report   | File                       | D-Charts Used      | Score Architecture         |
| -------- | -------------------------- | ------------------ | -------------------------- |
| Career   | `career.py` (2794 lines)   | D1 + D10           | 9 modules, 100 pts         |
| Marriage | `marriage.py` (2753 lines) | D1 + D9            | 10 modules, 100 pts        |
| Loyalty  | `loyalty.py` (1588 lines)  | D1 + D9 adjustment | 5 dimensions + adjustments |
| Matching | `matching/` (7 layers)     | D1 per person      | 7 composite layers         |

### Existing Analysis Engines (app/core/analysis/)

| Engine                    | File                     | Status                                |
| ------------------------- | ------------------------ | ------------------------------------- |
| Vimshottari Dasha         | `vimshottari.py`         | Full (maha + antar + pratyantardasha) |
| Yogini Dasha              | `yogini_dasha.py`        | Full (8-planet, 36-yr cycle)          |
| Chara Dasha (Jaimini)     | `chara_dasha.py`         | Full (sign-based + antardasha)        |
| Varshaphal (Solar Return) | `varshaphal.py`          | Full (Tajika yogas, Sahams)           |
| Yoga Detector             | `yoga_detector.py`       | Marital + General yogas               |
| Ashtakavarga              | `ashtakavarga.py`        | SAV + BAV + reduced tables            |
| Strength Calculator       | `strength_calculator.py` | Full 6-component Shadbala             |
| Remedies                  | `remedies.py`            | Gems, mantras, fasting, dasha-aware   |
| Arudha Padas              | `arudha_padas.py`        | Upapada + other padas                 |
| Karakas                   | `karakas.py`             | Chara karakas (Jaimini)               |
| Aspects Analyzer          | `aspects_analyzer.py`    | Parashara drishti                     |
| Dignity Resolver          | `dignity_resolver.py`    | Exalt/debil/own/friend/enemy          |
| Affliction Resolver       | `affliction_resolver.py` | Papakartari, Graha Yuddha, combustion |

### Existing Predictive Engines (app/core/prediction/)

| Engine         | File                | Status                                                              |
| -------------- | ------------------- | ------------------------------------------------------------------- |
| Transit Scorer | `transit_scorer.py` | Full (Gochar, SAV, dasha, Tara Bala, Sade Sati detection)           |
| Event Rules    | `event_rules.py`    | 10 life domains (career, wealth, health, education, children, etc.) |
| Backtest       | `backtest.py`       | Precision/recall/F1 calibration                                     |

### Existing Divisional Charts (app/core/charts/)

| Chart | Generator              | Service Endpoint    | Used in Reports     |
| ----- | ---------------------- | ------------------- | ------------------- |
| D1    | `planet_calculator.py` | `/generate_kundali` | All reports         |
| D7    | `d7_generator.py`      | `/generate_d7`      | **None** (orphaned) |
| D9    | `d9_generator.py`      | `/generate_d9`      | Marriage, Loyalty   |
| D10   | `d10_generator.py`     | `/generate_d10`     | Career              |
| D12   | `d12_generator.py`     | `/generate_d12`     | **None** (orphaned) |
| D60   | `d60_generator.py`     | `/generate_d60`     | **None** (orphaned) |
| D2    | `d2_generator.py`      | **No endpoint**     | **None**            |
| D3    | `d3_generator.py`      | **No endpoint**     | **None**            |
| D4    | `d4_generator.py`      | **No endpoint**     | **None**            |
| D6    | `d6_generator.py`      | **No endpoint**     | **None**            |
| D20   | `d20_generator.py`     | **No endpoint**     | **None**            |
| D24   | `d24_generator.py`     | **No endpoint**     | **None**            |
| D27   | `d27_generator.py`     | **No endpoint**     | **None**            |
| D30   | `d30_generator.py`     | **No endpoint**     | **None**            |
| D40   | `d40_generator.py`     | **No endpoint**     | **None**            |
| D45   | `d45_generator.py`     | **No endpoint**     | **None**            |

### Existing API Endpoints

| Route File             | Endpoints                                                                                                                   |
| ---------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| `routes_charts.py`     | generate_kundali, generate_d9, generate_d7, generate_d10, generate_d12, generate_d60                                        |
| `routes_reports.py`    | health, loyalty_report, marriage_report, career_report, general_yogas, arudha_padas, remedies, chart_image, full_report_pdf |
| `routes_predictive.py` | transit_score, forecast, backtest, yogini_dasha, chara_dasha, varshaphal                                                    |
| `routes_matching.py`   | 1 matching endpoint                                                                                                         |
| `routes_soulmate.py`   | soulmate endpoints                                                                                                          |

---

## CATEGORY 1: Enhanced Report Depth / New Report Modules

**Impact**: Highest — reports are the primary user-facing deliverables. Currently only 3 life domains have dedicated reports (Career, Marriage, Loyalty). Four major Vedic report types are completely absent.

### 1.1 Health Report (Priority: CRITICAL)

**Current state**: Zero. Health exists only as a transit forecast domain label (`event_rules.py` → `health_vitality`) and a Nadi Koota sub-factor in matching. No standalone health analysis.

**What to build**:

- 100-point additive health scoring architecture (mirrors career/marriage pattern)
- Modules: H1 (vitality), H6 (disease), H8 (longevity/chronic), Lagna lord, Sun strength, Mars strength, Moon (mental health), D-chart validation, Dasha timing
- D-chart integration: **D6 (Shashthamsha)** for disease patterns, **D30 (Trimsamsha)** for misfortune/illness type
- Medical astrology rules: BPHS Ch. 8 (Ayu/longevity), Phaladeepika Ch. 8
- Vulnerable body parts per sign/house
- Mental health indicators (Moon, 4th house, Mercury)

**Files to create**:

- `app/core/reports/health.py` — main scoring engine (~1500-2000 lines)
- `app/core/services/health_service.py` — DB-backed wrapper (fetches D1 + D6 + D30)

**Files to modify**:

- `app/api/routes_reports.py` — add `/health_report` endpoint
- `app/models/input_models.py` — add `HealthReportInput` if needed (or reuse `DivisionalChartInput`)
- `app/core/output/report_pdf.py` — add health section to full PDF

**Tests needed**:

- `app/tests/test_health_report.py` — module scoring, boundary conditions, affliction penalties

---

### 1.2 Wealth Report (Priority: HIGH)

**Current state**: Wealth is referenced extensively in career report (Module 8: H2/H6/H11 support houses, Dhana Yoga detection in yoga_detector) and in matching (layer_practical: wealth compatibility). But there is **no standalone Wealth/Finance report**.

**What to build**:

- Dedicated wealth scoring (100 pts) — goes deeper than career's 10-pt H2/H6/H11 module
- Modules: H2 (accumulated wealth), H11 (gains/income), H5 (speculation/investment), H9 (fortune/luck), Dhana Yogas (expanded), Jupiter analysis, Venus analysis, D2 (Hora) validation, Dasha timing for wealth peaks
- **D2 (Hora)** chart integration: Sun-hora = self-earned, Moon-hora = inherited/passive
- Lakshmi Yoga, Kubera Yoga, Chandal Yoga (wealth destruction) detection
- Investment timing via transit correlation

**Files to create**:

- `app/core/reports/wealth.py` — main scoring engine (~1500 lines)
- `app/core/services/wealth_service.py` — DB wrapper (fetches D1 + D2)

**Files to modify**:

- `app/api/routes_reports.py` — add `/wealth_report` endpoint
- `app/core/output/report_pdf.py` — add wealth section
- `app/core/analysis/yoga_detector.py` — expand Dhana Yoga detection (currently basic 2-11 / 5-9 connections; add Kubera, Lakshmi, Vishnu yogas)

**Tests needed**:

- `app/tests/test_wealth_report.py`

---

### 1.3 Children/Progeny Report (Priority: HIGH)

**Current state**: Children exists only as a transit domain label in `event_rules.py` → `children_creativity`. D7 (Saptamsha) generator exists with an API endpoint but is **completely orphaned** — no report consumes it.

**What to build**:

- Putra Bhava (H5) comprehensive analysis
- D7 (Saptamsha) as primary divisional validation
- Jupiter (Putrakaraka) detailed analysis
- Modules: H5 lord, H5 occupants, Jupiter strength, D7 validation, affliction penalties (Putra Dosha), timing of childbirth via dasha, Santan Yoga detection
- Gender prediction indicators (classical rules)
- Number of children indicators (BPHS Ch. 16)

**Files to create**:

- `app/core/reports/children.py` — scoring engine (~1200 lines)
- `app/core/services/children_service.py` — DB wrapper (fetches D1 + D7)

**Files to modify**:

- `app/api/routes_reports.py` — add `/children_report` endpoint
- `app/core/output/report_pdf.py` — add children section

**Tests needed**:

- `app/tests/test_children_report.py`

---

### 1.4 Education Report (Priority: MEDIUM)

**Current state**: Education exists only as a transit domain in `event_rules.py` → `education_knowledge`. No standalone education analysis.

**What to build**:

- H4 (primary education), H5 (intelligence/creative learning), H9 (higher education/philosophy)
- Mercury (intelligence), Jupiter (wisdom/teaching), D24 (Chaturvimshamsha) validation
- Modules: H4 lord, H5 lord, H9 lord, Mercury analysis, Jupiter analysis, D24 validation, Saraswati Yoga, Vidya Yogas, Dasha timing for academic peaks
- Field of study prediction (extends career's field logic from H10 to H4/H5/H9)

**Files to create**:

- `app/core/reports/education.py` — scoring engine (~1200 lines)
- `app/core/services/education_service.py` — DB wrapper (fetches D1 + D24)

**Files to modify**:

- `app/api/routes_reports.py` — add `/education_report` endpoint
- `app/core/analysis/yoga_detector.py` — add Saraswati Yoga, Vidya Yoga detection
- `app/core/output/report_pdf.py` — add education section

**Tests needed**:

- `app/tests/test_education_report.py`

---

### 1.5 Spirituality / Moksha Report (Priority: MEDIUM-LOW)

**Current state**: Only a transit domain label. D12 (Dwadashamsha) and D20 (Vimshamsha) generators exist but are orphaned.

**What to build**:

- H9 (dharma), H12 (moksha/liberation), Ketu analysis, Jupiter analysis
- D20 (Vimshamsha) for spiritual pursuits validation
- D12 for past-life/ancestral spiritual patterns
- Moksha Yoga, Pravrajya Yoga (renunciation) detection

**Files to create**:

- `app/core/reports/spirituality.py` — scoring engine (~1000 lines)
- `app/core/services/spirituality_service.py`

**Files to modify**:

- `app/api/routes_reports.py` — add `/spirituality_report` endpoint

**Tests needed**:

- `app/tests/test_spirituality_report.py`

---

## CATEGORY 2: Missing Analysis Engines

**Impact**: High — these are computational engines that multiple reports and endpoints would consume. Currently missing entirely or only partially implemented.

### 2.1 Ashtottari Dasha System (Priority: CRITICAL)

**Current state**: **Completely absent.** Zero references in codebase. The app has Vimshottari (120-yr cycle), Yogini (36-yr cycle), and Chara (Jaimini sign-based), but not Ashtottari (108-yr cycle, conditional system used when Rahu is in a kendra/trikona from Lagna lord).

**What to build**:

- 8-planet dasha system (excludes Ketu): Sun(6), Moon(15), Mars(8), Mercury(17), Saturn(10), Jupiter(19), Rahu(12), Venus(21) = 108 years
- Applicability check: Rahu in kendra/trikona from Lagna lord (BPHS Ch. 46)
- Maha + Antar + Pratyantardasha levels
- Night-birth variant consideration

**Files to create**:

- `app/core/analysis/ashtottari_dasha.py` — full dasha computation (~300-400 lines, mirrors yogini_dasha.py structure)

**Files to modify**:

- `app/api/routes_predictive.py` — add `/ashtottari_dasha` endpoint
- `app/models/input_models.py` — reuse `KundaliInput`
- `app/core/output/report_pdf.py` — add Ashtottari section to PDF
- `app/core/prediction/transit_scorer.py` — optionally incorporate Ashtottari as alternative dasha boost

**Tests needed**:

- `app/tests/test_ashtottari_dasha.py` — period calculation, sequence, applicability conditions

---

### 2.2 Sade Sati Dedicated Analysis (Priority: HIGH)

**Current state**: **Partially implemented.** `transit_scorer.py` has a `_saturn_sade_sati()` helper (lines ~456-504) that detects the current phase (start/peak/exit) and Ashtama Shani as part of transit scoring. But there is:

- No dedicated Sade Sati endpoint
- No historical timeline (all 7.5-year periods across a lifetime)
- No remedies specific to Sade Sati phase
- No intensity scoring per phase
- No integration with natal chart strength to predict severity

**What to build**:

- Full Sade Sati timeline generator: compute all Saturn transits through H12/H1/H2 from Moon for 0-100 years
- Phase classification: Rising (12th from Moon), Peak (over Moon), Setting (2nd from Moon)
- Severity scoring: account for natal Saturn strength, functional benefic/malefic status, ashtakavarga bindus of Moon sign
- Retrograde periods within Sade Sati (extra intensity)
- Specific Sade Sati remedies (subset of existing remedies engine)
- Small Panoti (Dhaiya / 2.5-year Saturn transit through 4th/8th from Moon)

**Files to create**:

- `app/core/analysis/sade_sati.py` — timeline + severity engine (~400-500 lines)
- `app/core/services/sade_sati_service.py` — DB-backed wrapper

**Files to modify**:

- `app/api/routes_predictive.py` — add `/sade_sati` endpoint
- `app/core/prediction/transit_scorer.py` — refactor `_saturn_sade_sati()` to call shared module
- `app/core/analysis/remedies.py` — add Sade Sati-specific remedy set

**Tests needed**:

- `app/tests/test_sade_sati.py` — timeline accuracy, severity grading, remedy generation

---

### 2.3 Muhurta / Electional Astrology Engine (Priority: HIGH)

**Current state**: **Completely absent.** The word "Muhurta" appears only in classical text citations (marriage.py: "Muhurta Chintamani"). No electional astrology computation exists.

**What to build**:

- Muhurta quality scoring for a given date/time/location
- Panchanga computation: Tithi, Vara (weekday), Nakshatra, Yoga, Karana — the 5 limbs
- Tithi classification (Nanda, Bhadra, Jaya, Rikta, Purna)
- Nakshatra suitability per activity type (marriage, travel, business, medical, etc.)
- Chaughadia / Hora timing (auspicious sub-day periods)
- Rahu Kalam, Yamagandam, Gulika Kalam computation
- Activity-specific Muhurta rules (marriage muhurta, griha pravesh, business launch, etc.)

**Files to create**:

- `app/core/analysis/panchanga.py` — Tithi/Vara/Nakshatra/Yoga/Karana computation (~500-600 lines)
- `app/core/analysis/muhurta.py` — electional scoring engine using Panchanga + transit overlay (~600-800 lines)
- `app/core/services/muhurta_service.py` — DB-free (stateless, date-based)

**Files to modify**:

- `app/api/routes_predictive.py` — add `/panchanga` and `/muhurta` endpoints
- `app/models/input_models.py` — add `MuhurtaInput` model (date, time, location, activity_type)

**Tests needed**:

- `app/tests/test_panchanga.py` — Tithi/Karana/Yoga calculation against known almanac dates
- `app/tests/test_muhurta.py` — activity-specific scoring, Rahu Kalam accuracy

---

### 2.4 Transit Engine Enhancements (Priority: MEDIUM)

**Current state**: Transit scoring is robust (Gochar Phala, Tara Bala, SAV integration, dasha alignment, Sade Sati detection, exact-hit scoring). But several gaps:

- No Kakshya-based transit refinement (within Ashtakavarga bindus per planet per sign)
- No Sarvatobhadra Chakra (nakshatra-based transit mapping)
- No separate "transit calendar" endpoint (currently buried in forecast)
- Double-transit (Jupiter + Saturn) theory not explicit

**What to build**:

- Double Transit of Jupiter-Saturn (Parashari principle): both must aspect a house for event to manifest
- Kakshya transit refinement: within a sign, each planet traverses 8 kakshyas (sub-divisions belonging to different planets)
- Monthly transit summary view (more accessible than raw forecast)

**Files to modify**:

- `app/core/prediction/transit_scorer.py` — add double-transit check, kakshya scoring
- `app/core/prediction/event_rules.py` — add double-transit filter to event likelihood

**Tests needed**:

- Extended transit test cases in `app/tests/test_transit_improvements.py`

---

### 2.5 Shadbala Enhancement (Priority: MEDIUM-LOW)

**Current state**: `strength_calculator.py` (832 lines) implements all 6 Shadbala components. But it outputs a single 0-100 score. Classical Shadbala gives separate Rupa values per component.

**What to build**:

- Per-component Rupa breakdowns (Sthana Bala in Rupas, Dig Bala in Rupas, etc.)
- Ishta Phala / Kashta Phala computation (benefic vs malefic potential of a planet)
- Bhava Bala (house strength via Shadbala method — different from current house_strength approach)

**Files to modify**:

- `app/core/analysis/strength_calculator.py` — extend output to include per-component Rupas

**Tests needed**:

- Extend `app/tests/test_strength_calculator.py`

---

## CATEGORY 3: Integration & Cross-Report Linkages

**Impact**: Medium-High — this is the "glue" that makes the system greater than the sum of its parts. New D-charts were built (Category 4) but are unused. Reports don't cross-reference.

### 3.1 New D-Charts → Existing Report Integration (Priority: CRITICAL)

**Current state**: 10 new D-chart generators (D2, D3, D4, D6, D20, D24, D27, D30, D40, D45) exist as pure generators but have **zero consumers**. Even the older D7, D12, D60 are orphaned (D7 endpoint exists but no report uses it, D12/D60 have endpoints but no report integration).

**Specific integrations needed**:

| D-Chart                    | Should Feed Into          | Report Module                    | Rationale                                   |
| -------------------------- | ------------------------- | -------------------------------- | ------------------------------------------- |
| **D2 (Hora)**              | Wealth Report (new)       | Wealth accumulation validation   | Sun-hora vs Moon-hora = earned vs inherited |
| **D3 (Drekkana)**          | Marriage, Health reports  | Coborn/sibling analysis, courage | 3rd house matters, also Bhaava of valor     |
| **D4 (Chaturthamsha)**     | Property / Wealth         | Property/vehicle/fixed assets    | 4th house divisional                        |
| **D6 (Shashthamsha)**      | Health Report (new)       | Disease patterns                 | 6th house divisional for disease/enemies    |
| **D7 (Saptamsha)**         | Children Report (new)     | Progeny validation               | 5th house divisional — already orphaned     |
| **D12 (Dwadashamsha)**     | Spirituality, Matching    | Parents/ancestors                | 12th house divisional — already orphaned    |
| **D20 (Vimshamsha)**       | Spirituality Report (new) | Spiritual pursuits               | 20th harmonic for upasana (worship)         |
| **D24 (Chaturvimshamsha)** | Education Report (new)    | Academic validation              | Higher education divisional                 |
| **D27 (Saptavimshamsha)**  | Health Report             | Physical strength/stamina        | Strength & endurance divisional             |
| **D30 (Trimsamsha)**       | Health Report             | Misfortune/illness type          | Evil/misfortune divisional                  |
| **D40 (Khavedamsha)**      | Spirituality Report       | Auspicious/inauspicious karma    | Matrilineal half-shashtiamsha               |
| **D45 (Akshavedamsha)**    | Spirituality Report       | General auspiciousness           | Patrilineal half-shashtiamsha               |
| **D60 (Shashtiamsha)**     | All major reports         | Past-life karmic overlay         | Most granular divisional — already orphaned |

**Files to modify (per chart integration)**:

- Each target report file (health.py, wealth.py, children.py, education.py, spirituality.py, career.py, marriage.py, loyalty.py)
- Each target service file (to fetch/generate the D-chart on demand)

**Tests needed**:

- Integration tests validating D-chart data flows into report scoring

---

### 3.2 API Endpoints for New D-Charts (Priority: HIGH)

**Current state**: Only D1, D7, D9, D10, D12, D60 have API endpoints. The 10 new charts (D2, D3, D4, D6, D20, D24, D27, D30, D40, D45) have generators but **no API endpoints and no service-layer wrappers**.

**What to build**:

- Service functions in `kundali_service.py` for each new chart (generate_d2 through generate_d45)
- API endpoints in `routes_charts.py` for each

**Files to modify**:

- `app/core/services/kundali_service.py` — add 10 new `generate_dXX()` functions
- `app/api/routes_charts.py` — add 10 new `/generate_dXX` endpoints

**Tests needed**:

- Endpoint tests in `app/tests/test_api_endpoints.py`

---

### 3.3 Cross-Report Linkage System (Priority: HIGH)

**Current state**: Reports run independently. Career doesn't reference marriage timing. Marriage doesn't reference wealth stability. No centralized "life analysis" that shows connections.

**What to build**:

- **Unified Life Report Generator**: orchestrator that runs all reports and produces cross-links
  - Career peak timing vs Marriage timing alignment
  - Wealth periods correlated with career dasha windows
  - Health vulnerabilities during career stress periods
  - Children timing vs relationship stability scores
- **Cross-report metadata**: each report emits "signals" (e.g., career.peak_dasha_planets, marriage.timing_window) that the orchestrator can correlate

**Files to create**:

- `app/core/reports/life_overview.py` — orchestrator that runs all sub-reports and cross-links (~800-1000 lines)
- `app/core/services/life_overview_service.py` — DB wrapper

**Files to modify**:

- `app/api/routes_reports.py` — add `/life_overview` endpoint
- Each existing report module — add signal emission (return timing windows, peak periods, key flags)
- `app/core/output/report_pdf.py` — add life overview section

**Tests needed**:

- `app/tests/test_life_overview.py`

---

### 3.4 Dasha System Cross-Integration (Priority: MEDIUM)

**Current state**: Vimshottari is used in career/marriage/transit scoring. Yogini and Chara are standalone endpoints with no report integration. Varshaphal is standalone.

**What to build**:

- Yogini Dasha integration into reports (confirmation layer alongside Vimshottari)
- Chara Dasha integration (Jaimini sign-based timing in career/marriage reports)
- Multi-dasha consensus: when Vimshottari + Yogini + Chara all point to the same domain activation → high-confidence timing prediction

**Files to modify**:

- `app/core/reports/career.py` — add optional Yogini/Chara timing confirmation
- `app/core/reports/marriage.py` — add Chara Dasha timing (DK sign → marriage window)
- `app/core/prediction/event_rules.py` — multi-dasha consensus scoring

**Tests needed**:

- Multi-dasha consensus test fixtures

---

### 3.5 Remedies Enhancement via Report Integration (Priority: MEDIUM)

**Current state**: `remedies.py` generates generic remedies based on planet afflictions + dasha awareness. Not report-specific.

**What to build**:

- Report-specific remedy tags: "for career improvement," "for marital harmony," "for health recovery"
- Priority ordering based on which report scored lowest
- D-chart-aware remedies (e.g., if D6 shows Saturn affliction → health-specific Saturn remedy)

**Files to modify**:

- `app/core/analysis/remedies.py` — add context-aware remedy generation
- Each report service — pass domain context to remedies engine

---

## Implementation Priority Matrix

| #   | Item                                     | Category | Effort (days) | Impact   | Dependencies                      |
| --- | ---------------------------------------- | -------- | ------------- | -------- | --------------------------------- |
| 1   | Ashtottari Dasha                         | Cat 2    | 2-3           | High     | None — standalone engine          |
| 2   | Panchanga Engine                         | Cat 2    | 3-4           | High     | None — standalone engine          |
| 3   | Muhurta Scoring                          | Cat 2    | 3-4           | High     | Panchanga (#2)                    |
| 4   | D-Chart API Endpoints (10)               | Cat 3    | 1-2           | Medium   | Generators already exist          |
| 5   | Sade Sati Dedicated Module               | Cat 2    | 2-3           | High     | None (transit_scorer has partial) |
| 6   | Health Report                            | Cat 1    | 4-5           | Critical | D6, D30 integration (Cat 3)       |
| 7   | Wealth Report                            | Cat 1    | 4-5           | Critical | D2 integration (Cat 3)            |
| 8   | Children Report                          | Cat 1    | 3-4           | High     | D7 integration (Cat 3)            |
| 9   | Education Report                         | Cat 1    | 3-4           | High     | D24 integration (Cat 3)           |
| 10  | Cross-Report Linkages                    | Cat 3    | 3-4           | High     | Items 6-9                         |
| 11  | D-Chart → Report Integration (13 charts) | Cat 3    | 5-7           | Critical | Items 6-9                         |
| 12  | Spirituality Report                      | Cat 1    | 3-4           | Medium   | D20, D12 integration              |
| 13  | Dasha Cross-Integration                  | Cat 3    | 2-3           | Medium   | Items 6-9                         |
| 14  | Transit Enhancements                     | Cat 2    | 2-3           | Medium   | None                              |
| 15  | Life Overview Orchestrator               | Cat 3    | 3-4           | High     | Items 6-9, 10, 13                 |
| 16  | Remedies Enhancement                     | Cat 3    | 2-3           | Medium   | Items 6-9                         |
| 17  | Shadbala Enhancement                     | Cat 2    | 2-3           | Low      | None                              |

### Recommended Execution Order

**Phase A — Standalone Engines (no dependencies)**:

1. Ashtottari Dasha (#1)
2. Panchanga Engine (#2)
3. Sade Sati Module (#5)
4. D-Chart API Endpoints (#4)

**Phase B — New Reports (consume D-charts)**: 5. Health Report + D6/D27/D30 integration (#6, #11 partial) 6. Wealth Report + D2 integration (#7, #11 partial) 7. Children Report + D7 integration (#8, #11 partial) 8. Education Report + D24 integration (#9, #11 partial)

**Phase C — Linkages & Polish**: 9. Muhurta Scoring (#3) 10. Cross-Report Linkages (#10) 11. Dasha Cross-Integration (#13) 12. Life Overview Orchestrator (#15) 13. Remaining D-chart integrations (#11 remainder: D3, D4, D12, D20, D40, D45, D60) 14. Spirituality Report (#12) 15. Remedies Enhancement (#16) 16. Transit Enhancements (#14) 17. Shadbala Enhancement (#17)

---

## File Creation Summary

### New Files (22 total):

| File                                         | Category | Lines Est. |
| -------------------------------------------- | -------- | ---------- |
| `app/core/reports/health.py`                 | Cat 1    | ~1800      |
| `app/core/reports/wealth.py`                 | Cat 1    | ~1500      |
| `app/core/reports/children.py`               | Cat 1    | ~1200      |
| `app/core/reports/education.py`              | Cat 1    | ~1200      |
| `app/core/reports/spirituality.py`           | Cat 1    | ~1000      |
| `app/core/reports/life_overview.py`          | Cat 3    | ~1000      |
| `app/core/services/health_service.py`        | Cat 1    | ~150       |
| `app/core/services/wealth_service.py`        | Cat 1    | ~150       |
| `app/core/services/children_service.py`      | Cat 1    | ~150       |
| `app/core/services/education_service.py`     | Cat 1    | ~150       |
| `app/core/services/spirituality_service.py`  | Cat 1    | ~150       |
| `app/core/services/life_overview_service.py` | Cat 3    | ~200       |
| `app/core/services/sade_sati_service.py`     | Cat 2    | ~100       |
| `app/core/services/muhurta_service.py`       | Cat 2    | ~100       |
| `app/core/analysis/ashtottari_dasha.py`      | Cat 2    | ~400       |
| `app/core/analysis/panchanga.py`             | Cat 2    | ~600       |
| `app/core/analysis/muhurta.py`               | Cat 2    | ~800       |
| `app/core/analysis/sade_sati.py`             | Cat 2    | ~450       |
| `app/tests/test_health_report.py`            | Cat 1    | ~300       |
| `app/tests/test_wealth_report.py`            | Cat 1    | ~300       |
| `app/tests/test_children_report.py`          | Cat 1    | ~250       |
| `app/tests/test_education_report.py`         | Cat 1    | ~250       |
| `app/tests/test_spirituality_report.py`      | Cat 1    | ~200       |
| `app/tests/test_ashtottari_dasha.py`         | Cat 2    | ~200       |
| `app/tests/test_panchanga.py`                | Cat 2    | ~250       |
| `app/tests/test_muhurta.py`                  | Cat 2    | ~250       |
| `app/tests/test_sade_sati.py`                | Cat 2    | ~200       |
| `app/tests/test_life_overview.py`            | Cat 3    | ~300       |

### Files to Modify (13 total):

| File                                       | Changes                                                                         |
| ------------------------------------------ | ------------------------------------------------------------------------------- |
| `app/api/routes_reports.py`                | +6 endpoints (health, wealth, children, education, spirituality, life_overview) |
| `app/api/routes_predictive.py`             | +3 endpoints (ashtottari_dasha, sade_sati, muhurta/panchanga)                   |
| `app/api/routes_charts.py`                 | +10 D-chart endpoints                                                           |
| `app/core/services/kundali_service.py`     | +10 generate_dXX() functions                                                    |
| `app/core/analysis/yoga_detector.py`       | +Saraswati, Vidya, expanded Dhana, Moksha yogas                                 |
| `app/core/analysis/remedies.py`            | +report-context-aware and Sade-Sati-specific remedies                           |
| `app/core/prediction/transit_scorer.py`    | +double-transit, refactor Sade Sati to shared module                            |
| `app/core/prediction/event_rules.py`       | +double-transit filter, multi-dasha consensus                                   |
| `app/core/output/report_pdf.py`            | +health, wealth, children, education, spirituality, life overview sections      |
| `app/core/reports/career.py`               | +signal emission, optional Yogini/Chara timing                                  |
| `app/core/reports/marriage.py`             | +signal emission, Chara Dasha timing                                            |
| `app/models/input_models.py`               | +MuhurtaInput model                                                             |
| `app/core/analysis/strength_calculator.py` | +per-component Rupa output, Ishta/Kashta Phala                                  |
