# Loyalty Scoring Engine — Rules Reference

> **Source of truth for numeric constants:** `app/core/reports/loyalty_config.py`  
> **Algorithm implementation:** `app/core/reports/loyalty.py`  
> **Unit tests:** `app/tests/test_loyalty_scoring.py`

---

## Overview

The engine produces a **0–100 overall loyalty score** by summing five weighted dimensions, then applying navamsa (D9) and Darakaraka (DK) adjustments.

```
Overall = Σ(dimensions)  +  D9 adjustment  +  DK adjustment
        = max(0, min(100, raw))
```

| Dimension             | Max     | Weight (%) |
| --------------------- | ------- | ---------- |
| Emotional Loyalty     | 25      | 25         |
| Romantic Loyalty      | 25      | 25         |
| Commitment Stability  | 20      | 20         |
| Temptation Resistance | 20      | 20         |
| Moral Dharma          | 10      | 10         |
| **Dimension Total**   | **100** | **100**    |

---

## Overall Score Labels

| Range    | Label             |
| -------- | ----------------- |
| 82 – 100 | **Highly Loyal**  |
| 67 – 81  | **Loyal**         |
| 60 – 66  | **Mostly Loyal**  |
| 50 – 59  | **Moderate**      |
| 33 – 49  | **Variable**      |
| 0 – 32   | **Unpredictable** |

_The 60–66 "Mostly Loyal" band captures charts where behavioral dimensions (emotional consistency, temptation resistance) are strong but overall score is pulled down by karmic indicators (Venus placement, D9, Darakaraka). The person is genuinely loyal in character; the lower number reflects astrological relationship challenges, not infidelity risk._

**Cheating risk %** = `100 − overall_score` (raw complement; use `behavioral_risk_pct` for a character-based view).

**`behavioral_loyalty_pct`** = average of emotional (out of 25) and temptation resistance (out of 20), expressed as %. Reflects actual character/behavior independent of karma. `behavioral_risk_pct = 100 − behavioral_loyalty_pct`.

**`context_note`** — auto-generated plain-language explanation of the score split. Fires the "karmic vs character" message when `emotional ≥ 80%` and `temptation ≥ 75%` but `overall < 67`.

**`strength_highlights`** — list of dimension names scoring ≥ 70% of their maximum. Visible in `llm_context`.

**`jup_sat_dominant` flag** fires when both Jupiter and Saturn scores exceed their config thresholds (commitment ≥ 18, dharma ≥ 8).

---

## Dimension Score Labels

| Score (out of max) | Label        |
| ------------------ | ------------ |
| ≥ 80 % of max      | **Strong**   |
| 60 – 79 %          | **Good**     |
| 40 – 59 %          | **Moderate** |
| 20 – 39 %          | **Weak**     |
| < 20 %             | **Poor**     |

---

## Strength Thresholds

Derived from `_CFG["thresholds"]`:

| Threshold            | Value | Usage                                           |
| -------------------- | ----- | ----------------------------------------------- |
| `strong_strength`    | 60    | Planet considered strong (general)              |
| `jupiter_dom`        | 65    | Jupiter considered strong/dominant              |
| `weak`               | 40    | Planet considered weak                          |
| `jup_dom_commitment` | 18    | Commitment score threshold for jup_sat_dominant |
| `jup_dom_dharma`     | 8     | Dharma score threshold for jup_sat_dominant     |

---

## Dimension 1 — Emotional Loyalty (max 25)

**Base:** 12

Measures Moon's stability: sign quality, strength, nakshatra, and afflictions.

### Bonuses

| Rule                                                | Value    | Condition                                     |
| --------------------------------------------------- | -------- | --------------------------------------------- |
| Moon in fixed sign (Taurus/Leo/Scorpio/Aquarius)    | +4       | `moon_rashi in FIXED_SIGNS`                   |
| Moon in movable sign (Aries/Cancer/Libra/Capricorn) | +1       | `moon_rashi in MOVABLE_SIGNS`                 |
| Moon strong (str ≥ 60 or exalted)                   | +4       | `moon_strong`                                 |
| Moon exalted (Taurus)                               | +3 extra | stacks with strong                            |
| Saturn or Jupiter aspects Moon                      | +3       | `"Saturn"/"Jupiter" in moon_drishti_received` |
| Nakshatra stability bonus                           | +2       | low-volatility nakshatra index                |

### Penalties

| Rule                                                | Value | Condition                         |
| --------------------------------------------------- | ----- | --------------------------------- |
| Rahu conjuncts or aspects Moon                      | −6    | `rahu_conj_moon or rahu_asp_moon` |
| Saturn conjuncts Moon                               | −4    | `saturn_conj_moon`                |
| Moon in dual sign (Gemini/Virgo/Sagittarius/Pisces) | −2    | `moon_rashi in DUAL_SIGNS`        |
| Volatile nakshatra (Ardra, Swati, Shatabhisha…)     | −2    | nakshatra index in volatile list  |
| Moon weak (str < 40)                                | −3    | `moon_weak`                       |

> **Score is clamped to [0, 25].**

---

## Dimension 2 — Romantic Loyalty (max 25)

**Base:** 12

Measures Venus's integrity: dignity, influences, and marriage significators.

### Sign Dignity Modifiers

Venus's score receives a preliminary adjustment based on the ruler of Venus's rashi:

| Lord relationship to Venus | Adjustment  |
| -------------------------- | ----------- |
| Own sign (Taurus / Libra)  | inherent +3 |
| Friend sign                | +2          |
| Neutral sign               | 0           |
| Enemy sign                 | −2          |

### Bonuses

| Rule                                      | Value | Condition                                    |
| ----------------------------------------- | ----- | -------------------------------------------- |
| Venus own/exalted sign                    | +3    | `v_own_exalt`                                |
| Neech Bhanga Raja Yoga (NBR)              | +4    | `_nbr("Venus", natal)` — see NBR rules below |
| Saturn aspects Mars (disciplined passion) | +3    | `"Saturn" in mars_drishti_received`          |

### Penalties

| Rule                            | Value | Condition                       |
| ------------------------------- | ----- | ------------------------------- |
| Venus debilitated (no NBR)      | −3    | `venus_debil and not v_nbr`     |
| Rahu conjuncts or aspects Venus | −7    | `rahu_ven_conj or rahu_ven_asp` |
| Venus in dual sign              | −4    | `venus_rashi in DUAL_SIGNS`     |
| Mars combust                    | −3    | `mars_combust`                  |

### NBR (Neech Bhanga) — Venus in Virgo

Venus's debilitation is cancelled if **any one** of these holds:

1. The dispositor (Mercury for Virgo) is in a kendra house (1, 4, 7, 10).
2. The lord of Venus's exaltation sign (Jupiter, ruler of Pisces) is in a kendra.
3. Mercury is conjunct (same house as) Venus.
4. Mercury aspects Venus (in `drishti_received`).
5. Jupiter aspects Venus.

> **Score is clamped to [0, 25].**

---

## Dimension 3 — Commitment Stability (max 20)

**Base:** 10

Measures Saturn's role as the planet of duty and the strength of the 7th house significator.

### Bonuses

| Rule                                      | Value | Condition      |
| ----------------------------------------- | ----- | -------------- |
| Saturn strong (str ≥ 60, own, or exalted) | +6    | `sat_strong`   |
| Saturn in kendra (1/4/7/10)               | +2    | `sat_kendra`   |
| Saturn in trikona (5/9)                   | +1    | `sat_trikona`  |
| 7th lord strong                           | +6    | `lord_strong`  |
| 7th lord in kendra                        | +2    | `lord_kendra`  |
| Saturn is Darakaraka                      | +3    | `saturn_is_dk` |

### Penalties

| Rule                                      | Value | Condition     |
| ----------------------------------------- | ----- | ------------- |
| Rahu in H7                                | −5    | `rahu_h == 7` |
| 7th lord weak (str < 40)                  | −3    | `lord_weak`   |
| 7th lord afflicted (Rahu/Ketu/Mars in H7) | −2    | `lord_aff`    |
| Saturn weak (str < 40)                    | −4    | `sat_weak`    |

> **Score is clamped to [0, 20].**

---

## Dimension 4 — Temptation Resistance (max 20)

**Base:** 20

Measures how well Jupiter and Saturn shield Venus from Rahu's destabilising influence.

### Disruption Rules (reduce base)

| Rule                            | Value | Condition                       |
| ------------------------------- | ----- | ------------------------------- |
| Rahu conjuncts or aspects Venus | −8    | `rahu_ven_conj or rahu_ven_asp` |
| Rahu in H7                      | −7    | `rahu_h == 7`                   |
| Rahu conjuncts Moon             | −4    | `rahu_moon`                     |
| Ketu in H7                      | −3    | `ketu_h == 7`                   |

### Protection Rules (offset disruptions)

| Rule                                                         | Value | Condition                   |
| ------------------------------------------------------------ | ----- | --------------------------- |
| Jupiter strong (str ≥ 65, or own Sag/Pis, or exalted Cancer) | +5    | `jup_strong`                |
| Saturn strong (str ≥ 60, or own Cap/Aqr, or exalted Libra)   | +4    | `sat_strong`                |
| Jupiter + Saturn both strong (synergy)                       | +3    | `jup_strong and sat_strong` |

> Protection bonuses are only active if there is at least one disruption (`rahu_risks > 0`).  
> **Score is clamped to [0, 20].**

---

## Dimension 5 — Moral Dharma (max 10)

**Base:** 5

Measures Jupiter's capacity for wisdom, restraint, and spiritual ethics.

### Bonuses

| Rule                                   | Value | Condition             |
| -------------------------------------- | ----- | --------------------- |
| Jupiter strong (str ≥ 65 or own/exalt) | +5    | `jup_strong`          |
| Jupiter aspects Venus or Moon          | +3    | `jup_asp_ven_or_moon` |

### Penalties

| Rule                    | Value    | Condition        |
| ----------------------- | -------- | ---------------- |
| Jupiter weak (str < 40) | −3       | `jup_weak`       |
| Rahu conjuncts Jupiter  | −3       | `rahu_conj_jup`  |
| Jupiter debilitated     | −2 extra | stacks with weak |

> **Score is clamped to [0, 10].**

---

## Navamsa (D9) Adjustment

The D9 chart reflects karma from past lives. It modifies the overall score when `navamsa` data is supplied.

| Rule                                       | Points | Condition                     |
| ------------------------------------------ | ------ | ----------------------------- |
| D9 Venus strong (kendra/own/exal/str ≥ 60) | +5     | `ven_strong and not ven_rahu` |
| D9 7th lord strong                         | +5     | `d9_h7lord_strong`            |
| D9 Saturn strong                           | +3     | `d9_sat_strong`               |
| D9 Jupiter strong                          | +4     | `d9_jup_strong`               |
| Vargottama Venus (same rashi in D1 and D9) | +3     | `vargottama_venus`            |
| Vargottama Jupiter                         | +2     | `vargottama_jup`              |
| Vargottama Saturn                          | +2     | `vargottama_sat`              |
| Rahu afflicts D9 Venus (same house)        | −6     | `d9_venus_rahu_afflicted`     |

When `context.get("loyalty_after_marriage") is True` the D9 adjustment is **doubled** (post-marriage, the D9 has greater weight).

---

## Darakaraka (DK) Adjustment

The planet with the lowest degree in the chart becomes the Darakaraka — the significator of the spouse.

| Darakaraka  | Points | Notes                              |
| ----------- | ------ | ---------------------------------- |
| **Jupiter** | +8     | Wisest, most dharmic               |
| **Venus**   | +6     | Natural significator of love       |
| **Moon**    | +5     | Emotional bonding                  |
| **Mercury** | +3     | Communicative, adaptable           |
| **Saturn**  | +3     | Extra +4 if Saturn in H1/H4/H7/H10 |
| **Sun**     | +1     | Ego-driven loyalty                 |
| **Mars**    | −3     | Impulsive, conflict-prone          |
| **Rahu**    | −5     | Volatile obsession                 |
| **Ketu**    | −3     | Detachment                         |

**Additional penalty:** DK planet conjunct Rahu in the same house → −4.

---

## Nakshatra Volatility Reference

| Nakshatra # | Name        | Classification |
| ----------- | ----------- | -------------- |
| 6           | Ardra       | Volatile       |
| 15          | Swati       | Volatile       |
| 22          | Shravana    | _Stable_       |
| 24          | Shatabhisha | Volatile       |
| 27          | Revati      | _Stable_       |

Volatile nakshatras reduce `emotional_loyalty` by **−2** (before clamping).

---

## Configuration Parameterisation

All numeric constants are declared in `app/core/reports/loyalty_config.py` under the `LOYALTY_CONFIG` dict.  
Import pattern in the algorithm:

```python
from app.core.reports.loyalty_config import LOYALTY_CONFIG as _CFG

_CFG["emotional"]["rahu_moon"]          # -6
_CFG["temptation"]["rahu_venus"]        # -8
_CFG["commitment"]["saturn_dk_bonus"]   # +3
_CFG["navamsa"]["d9_venus_strong"]      # +5
```

Changing a weight in `loyalty_config.py` automatically propagates to the algorithm and is caught by the unit tests.

---

## Data Requirements

### Natal (D1) input shape

```json
{
  "lagna": { "sign": "Gemini" },
  "planets": {
    "Moon": {
      "rashi": "Aries",
      "is_exalted": false,
      "is_debilitated": false,
      "nakshatra_index": 3,
      "drishti_received": []
    },
    "Venus": {
      "rashi": "Virgo",
      "is_debilitated": true,
      "drishti_received": [{ "from_planet": "Rahu" }]
    },
    "Jupiter": {
      "rashi": "Cancer",
      "is_exalted": true,
      "drishti_received": []
    },
    "Saturn": { "rashi": "Gemini", "drishti_received": [] },
    "Mars": {
      "rashi": "Leo",
      "is_combust": true,
      "drishti_received": ["Saturn"]
    },
    "Rahu": { "rashi": "Taurus", "drishti_received": [] }
  },
  "houses": {
    "H1": { "sign": "Gemini", "lord": "Mercury", "planets": ["Saturn"] },
    "H7": {
      "sign": "Sagittarius",
      "lord": "Jupiter",
      "planets": [],
      "drishti_incoming": []
    }
  },
  "strengths": {
    "Moon": { "strength": 45 },
    "Venus": { "strength": 30 },
    "Jupiter": { "strength": 70 },
    "Saturn": { "strength": 65 }
  },
  "karakas": { "Darakaraka": { "planet": "Saturn" } }
}
```

### Navamsa (D9) input shape

Same structure as natal. Only `planets`, `houses`, and `strengths` are used.

### Context (optional)

```json
{
  "loyalty_after_marriage": true,
  "current_dasha_planet": "Rahu"
}
```

---

## Worked Example — Anant Chart (Gemini Lagna)

| Dimension             | Score        | Notes                                                                                                     |
| --------------------- | ------------ | --------------------------------------------------------------------------------------------------------- |
| Emotional Loyalty     | 14 / 25      | Moon in Aries (movable +1), Krittika (stable), Saturn in H1 not aspecting Moon directly                   |
| Romantic Loyalty      | 7 / 25       | Venus in Virgo debil but NBR (Mercury in H4 kendra), Rahu aspects Venus −7, dual sign −4, Mars combust −3 |
| Commitment Stability  | 20 / 20      | Saturn strong H1, Jupiter strong H7 lord, Saturn as DK → caps at 20                                       |
| Temptation Resistance | 20 / 20      | Jupiter exalted + Saturn both strong → full synergy overwhelms Rahu in H12                                |
| Moral Dharma          | 10 / 10      | Jupiter exalted → +5 strong + +5 base → caps at 10                                                        |
| **Core total**        | **71**       |                                                                                                           |
| D9 adjustment         | +13          | Venus kendra H7 +5, H7lord Venus +5, Saturn own Capricorn +3                                              |
| DK adjustment         | +8           | Saturn in H1 (kendra) +3 base + 4 kendra bonus +1                                                         |
| **Overall**           | **92 / 100** | **Highly Loyal**                                                                                          |
| Cheating Risk         | 8 %          |                                                                                                           |
