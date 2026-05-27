"""
loyalty_config.py
-----------------
Single source of truth for all numeric constants in the loyalty scoring engine.

Changing a value here changes the behaviour of the entire model — no other
file needs to be touched.  Each entry is documented with:
    • the classical rationale (where applicable)
    • the max possible contribution to the final score
    • suggested tuning range

Classical sources:
    BPHS    = Brihat Parashara Hora Shastra
    PD      = Phaladeepika
    Saravali= Saravali by Kalyanvarma
    JS      = Jaimini Sutras
"""
from __future__ import annotations
from typing import Dict, Any

# ---------------------------------------------------------------------------
# STRENGTH THRESHOLDS  (0-100 scale produced by strength_calculator.py)
# ---------------------------------------------------------------------------
THRESHOLDS: Dict[str, float] = {
    # Minimum shadbala / combined strength to be considered "strong"
    "strong_strength":    60.0,   # used for Moon, Saturn, Venus, 7th lord
    # Jupiter's own threshold is slightly higher (it needs to be clearly dominant)
    "jupiter_dom_strength": 65.0, # BPHS ch. 47:  Jupiter must be very well-placed
    # Below this → planet is considered weak/afflicted
    "weak_strength":      40.0,
    # Jupiter weak for dharma dimension (harsher: Jupiter must not be compromised)
    "dharma_weak_strength": 35.0,
    # Nakshatra stability index thresholds (our values, 0-1 scale)
    "nak_stable_high":    0.75,   # above → Moon is emotionally steady
    "nak_stable_low":     0.35,   # below → Moon is emotionally volatile
}

# ---------------------------------------------------------------------------
# BASE SCORES  (starting value before bonuses/penalties are applied)
# ---------------------------------------------------------------------------
BASES: Dict[str, int] = {
    "emotional":   12,   # out of max 25
    "romantic":    12,   # out of max 25
    "commitment":  10,   # out of max 20
    "temptation":  20,   # out of max 20  (start full, subtract risk)
    "dharma":       5,   # out of max 10
}

# ---------------------------------------------------------------------------
# DIMENSION 1 — EMOTIONAL LOYALTY  (max 25)
# BPHS ch. 15 (Moon as mind karaka); Phaladeepika ch. 3
# ---------------------------------------------------------------------------
EMOTIONAL: Dict[str, int] = {
    # --- bonuses ---
    "strong_moon":       6,   # Moon strength >= 60 or own/exalted  (tune: 4-8)
    "jupiter_asp_moon":  4,   # Jupiter aspects Moon = moral emotional filter
    "fixed_sign":        3,   # Taurus/Leo/Scorpio/Aquarius = stable affections
    "unafflicted":       2,   # no Rahu/Mars/Saturn on Moon
    "nak_stable":        2,   # nakshatra stability >= 0.75
    "gajakesari_moon":   3,   # Moon in Gajakesari yoga = elephant-strong emotion (Saravali Ch.25)
    "moon_yoga_amplified":2,   # Moon yoga-amplified (Gajakesari via dignity_resolver) [Saravali Ch.25]
    "moon_moolatrikona":  1,   # Moon in Moolatrikona (Taurus 4°-20°) [BPHS Ch.3]
    "moon_mks":          -2,   # Moon in MKS (H8) = emotional turmoil [BPHS Ch.47]
    "moon_gandanta":     -2,   # Moon at gandanta = drowning emotional state [Jataka Parijata Ch.2]
    "moon_chesta_bala":   2,   # Moon with Chesta Bala = driven emotional bond [BPHS Ch.27]
    "moon_pushkara":      2,   # Moon in Pushkara Navamsa = auspicious emotional karma [Jataka Parijata]
    "kemadruma":         -4,   # Kemadruma yoga = Moon isolation, emotional instability [BPHS Ch.24]
    "vish_yoga":         -3,   # Vish Yoga = Moon-Saturn conj, emotional heaviness [Phaladeepika Ch.7]
    # --- penalties ---
    "dual_sign":        -2,   # Gemini/Virgo/Sagittarius/Pisces = restless emotions
    "weak_moon":        -2,   # strength < 40
    "nak_volatile":     -2,   # nakshatra stability < 0.35
    "mars_conj_moon":   -3,   # Mars conjunct Moon = aggression / passion disrupts emotion
    "saturn_conj_moon": -4,   # Saturn conjunct Moon = emotional suppression/detachment
    "rahu_conj_moon":   -6,   # Rahu conjunct Moon = boundary dissolution (most severe)
}

# ---------------------------------------------------------------------------
# DIMENSION 2 — ROMANTIC / SEXUAL LOYALTY  (max 25)
# BPHS ch. 24 (Venus karaka); Phaladeepika ch. 13; Saravali ch. 28
# ---------------------------------------------------------------------------
ROMANTIC: Dict[str, int] = {
    # --- Venus bonuses ---
    "venus_own_exalt":   6,   # own sign (Taurus/Libra) or exalted (Pisces)
    "venus_nbr":         4,   # Neech Bhanga Raja Yoga rescue (tune: 3-5)
    "jupiter_asp_venus": 4,   # Jupiter aspects Venus = righteous romantic values
    "venus_fixed_sign":  3,   # Venus in fixed sign = stable romantic values
    "saturn_asp_venus":  2,   # Saturn aspect on Venus = discipline/control overlay
    "sign_dignity_bonus":2,   # Venus in friend sign (softer)
    "venus_yoga_amplified":2,  # Venus yoga-amplified (Malavya etc.) [Brihat Jataka Ch.13]
    "venus_moolatrikona":  1,  # Venus in Moolatrikona (Libra 0°-15°) [BPHS Ch.3]
    # --- Venus penalties ---
    "rahu_on_venus":    -7,   # Rahu conjunct/aspects Venus = strongest corruption (tune: -5 to -9)
    "ketu_on_venus":    -4,   # Ketu conjunct/aspects Venus = detachment/abnormal romantic values (BPHS)
    "mars_conj_venus":  -5,   # Mars conjunct Venus = passion dominates commitment
    "venus_dual_sign":  -4,   # dual sign = romantic wandering
    "venus_plain_debil":-3,   # debilitated Venus with no NBR
    "sign_dignity_pen": -2,   # Venus in enemy sign
    "venus_mks":        -2,   # Venus in MKS (H6) = romance afflicted [BPHS Ch.47]
    "venus_gandanta":   -1,   # Venus at gandanta = love instability [Jataka Parijata]
    "venus_graha_yuddha":-2,  # Venus loses planetary war [BPHS Ch.5]
    "mars_graha_yuddha":-1,   # Mars loses planetary war [BPHS Ch.5]
    "mangal_dosha":     -4,   # Mangal Dosha = Mars in 1/2/4/7/8/12, marital strife [BPHS Ch.77]
    "venus_pushkara":    2,   # Venus in Pushkara Navamsa = auspicious romantic karma [Jataka Parijata]
    "venus_chesta_bala":  1,   # Venus with Chesta Bala = active romantic drive [BPHS Ch.27]
    # --- Venus combustion & retrograde (BPHS Ch.5 / Phaladeepika) ---
    "venus_combust":    -3,   # Venus combust by Sun = desire burnt, romantic capacity dimmed
    "venus_retrograde":  -2,   # Venus retrograde = internalized/confused romantic expression
    # --- Mars impulse modifiers ---
    "mars_rahu_conj":   -5,   # Mars + Rahu together = explosive physical desire
    "mars_combust":     -3,   # combust Mars = uncontrolled sexual energy
    "saturn_asp_mars":   3,   # Saturn aspect on Mars = controls physical impulse
}

# ---------------------------------------------------------------------------
# DIMENSION 3 — COMMITMENT STABILITY  (max 20)
# BPHS ch. 26 (7th house / Saturn); Sanketa Nidhi; Saravali ch. 34
# ---------------------------------------------------------------------------
COMMITMENT: Dict[str, int] = {
    # --- bonuses ---
    "saturn_strong":             6,   # Saturn strength >= 60 or Capricorn/Aquarius/exalt
    "saturn_asp_venus_or_h7":    4,   # Saturn aspect on Venus or H7 = loyally disciplined
    "h7lord_strong":             4,   # 7th lord str>=60 (not exalt/own) (was 6, split into tiers)
    "h7lord_exalted":            8,   # 7th lord exalted = strongest possible (BPHS: exalted 7L locks vows)
    "h7lord_own":                6,   # 7th lord in own sign = very stable commitment
    "ketu_own_dusthana":         2,   # Ketu in own sign in dusthana = destroys enemies of marriage (BPHS Ch.36)
    "saturn_kendra_trine":       2,   # Saturn in kendra/trikona = structurally sound
    "saturn_dk_bonus":           3,   # Saturn as Darakaraka (JS) = maximum commitment karaka
    "saturn_yoga_amplified":     1,   # Saturn yoga-amplified (Sasa yoga) [Brihat Jataka Ch.13]
    "saturn_moolatrikona":       1,   # Saturn in Moolatrikona (Aquarius 0°-20°) [BPHS Ch.3]
    "h7lord_yoga_amplified":     2,   # H7 lord yoga-amplified [Brihat Jataka Ch.13]
    "h7lord_moolatrikona":       1,   # H7 lord in Moolatrikona [BPHS Ch.3]
    # --- penalties ---
    "saturn_weak":              -6,   # Saturn weak = vow-keeping capacity collapses
    "h7lord_afflicted":         -3,   # 7th lord debil/combust/dusthana = weak commitment energy
    "saturn_mks":               -2,   # Saturn in MKS (H1) = structural karaka weakened [BPHS Ch.47]
    "saturn_graha_yuddha":      -2,   # Saturn loses planetary war [BPHS Ch.5]
    "h7lord_mks":               -2,   # H7 lord in Marana Karaka Sthana [BPHS Ch.47]
    "h7lord_graha_yuddha":      -1,   # H7 lord loses planetary war [BPHS Ch.5]
    "shakata_yoga":             -3,   # Shakata Yoga = Moon 6/8 from Jupiter, fortune reversals [Brihat Jataka Ch.13]
    "saturn_chesta_bala":        1,   # Saturn Chesta Bala = extra structural resilience [BPHS Ch.27]
    "h7lord_lagna_lord":         2,   # H7 lord = Lagna lord, self-identity fused with marriage
    "rahu_in_h7":               -5,   # Rahu in 7th = disruptive relationship patterns
    "ketu_in_h7":               -4,   # Ketu in 7th = karmic detachment/separation from spouse (BPHS)
    "papakartari_h7":           -4,   # Papakartari on H7 = malefic siege on marriage house [Phaladeepika Ch.7]
    "shubhakartari_h7":          3,   # Shubhakartari on H7 = benefic embrace on marriage house
}

# ---------------------------------------------------------------------------
# DIMENSION 4 — TEMPTATION / AFFAIR RESISTANCE  (max 20)
# KEY PRINCIPLE: Jupiter + Saturn together OVERRIDE Rahu/Venus afflictions
# BPHS ch. 47; Saravali ch. 28
# ---------------------------------------------------------------------------
TEMPTATION: Dict[str, int] = {
    # --- Rahu/Ketu/risk disruption penalties ---
    "rahu_venus":        -8,   # Rahu on Venus (most seductive corruption)  (tune: -6 to -10)
    "rahu_h7":           -7,   # Rahu in 7th house = disruptive partnership
    "ketu_h7":           -4,   # Ketu in 7th house = detached/withdrawn from partner (BPHS)
    "rahu_moon":         -6,   # Rahu on Moon = emotional boundary crossing
    "rahu_mars":         -5,   # Rahu on Mars = explosive physical desire
    "strong_h12":        -4,   # Venus in H12 or 2+ malefics in H12 = hidden pleasures risk
    "venus_mks_weaken":  -2,   # Venus in MKS (H6) weakens resistance [BPHS Ch.47]
    "moon_mks_weaken":   -2,   # Moon in MKS (H8) weakens emotional guard [BPHS Ch.47]
    # --- Jupiter + Saturn protection (each independently strong) ---
    "jupiter_protection": 5,   # Jupiter strong = dharmic conscience (tune: 4-7)
    "saturn_protection":  4,   # Saturn strong = self-restraint  (tune: 3-6)
    # SYNERGY: BOTH Jupiter AND Saturn strong = ethical backbone completely active
    # Even Rahu on Venus (-8) cannot override: +5+4+3 = +12 CANCELS -8
    "jup_sat_synergy":    3,   # additional joint anchor bonus  (tune: 2-5)
    # --- Jupiter purifying dusthana houses (BPHS Ch.15) ---
    "jup_dusthana_purify":2,   # per dusthana (6/8/12) aspected by Jupiter (max 2 counted)
    # --- Rahu-Ketu axis favorability ---
    "rahu_ketu_good_axis":2,   # Rahu-Ketu NOT on 1-7 or 2-8 axis = nodes away from marriage
    # --- Kala Sarpa ---
    "kala_sarpa":        -5,   # Kala Sarpa Yoga = all planets in nodal arc, karmic sweep [BPHS]
    "h8_lord_weak":      -2,   # 8th lord weak = secret behavior, hidden tendencies [BPHS Ch.7]
    "rahu_ketu_in_h8":   -3,   # Rahu/Ketu in H8 = karmic secrecy, hidden desires [BPHS Ch.15]
    "mars_in_h8":        -1,   # Mars in H8 = aggressive hidden impulses
    "h8_lord_strong":     1,   # 8th lord strong = controlled transformation
    # --- D9 protection ---
    "d9_venus_protection":2,   # D9 Venus strong = karmic layer of protection
    # --- Dasha scored modifiers ---
    "dasha_risk_planet":  -3,   # Rahu/Mars mahadasha active = temptation window
    "dasha_safe_planet":   2,   # Saturn/Jupiter/Venus mahadasha = loyalty supported
}

# ---------------------------------------------------------------------------
# DIMENSION 5 — MORAL / DHARMA  (max 10)
# Jupiter as ethical conscience — the "will not cheat" internal barrier
# BPHS ch. 16 (Guru karaka); Saravali ch. 28
# ---------------------------------------------------------------------------
DHARMA: Dict[str, int] = {
    # --- bonuses ---
    "jupiter_strong":         5,   # Jupiter exalt/own/str>=65 = full dharmic will
    "jup_asp_venus_or_moon":  3,   # Jupiter aspects Venus or Moon = filters desire
    "d9_jupiter_strong":      2,   # D9 Jupiter strong = post-marriage dharma layer
    "sun_own_exalt":          2,   # Sun in own/exalted sign = strong dharma/self-respect (Surya = atma-karaka)
    "gajakesari":             2,   # Gajakesari yoga = Jupiter in kendra from Moon (BPHS Ch.36)
    "jup_yoga_amplified":      2,   # Jupiter yoga-amplified (Hamsa / Gajakesari) [Brihat Jataka Ch.13]
    "jup_moolatrikona":        1,   # Jupiter in Moolatrikona (Sagittarius 0°-10°) [BPHS Ch.3]
    # --- penalties ---
    "jupiter_weak":          -5,   # Jupiter weak/debil = dharmic conscience compromised
    "rahu_on_jupiter":       -3,   # Rahu on Jupiter = dharmic judgment clouded
    "jup_mks":               -2,   # Jupiter in MKS (H3) = wisdom karaka weakened [BPHS Ch.47]
    "jup_gandanta":          -1,   # Jupiter at gandanta = dharmic instability [Jataka Parijata]
    "jup_graha_yuddha":     -2,   # Jupiter loses planetary war [BPHS Ch.5]
    "sun_saturn_pen":       -2,   # Sun-Saturn conj/aspect weakens dharmic authority [BPHS Ch.25]
    "jupiter_chesta_bala":   1,   # Jupiter Chesta Bala = active dharmic drive [BPHS Ch.27]
}

# ---------------------------------------------------------------------------
# D9 ADJUSTMENT  (effective range approx -12 to +15 after baseline subtraction)
# Navamsa = marriage chart; CONFIRMS or DENIES D1 natal indications.
# Conceptual model: D9 is a MODIFIER, not an additive bonus.
#   Average D9 (1 planet dignified) → 0 adjustment (baseline subtracted)
#   Strong D9 (exalt/own + vargottamas) → positive
#   Weak D9 (nothing dignified, Rahu on Venus) → negative
# BASELINE is subtracted from raw points so the adjustment is centred at 0
# for an average chart — prevents D9 from inflating everyone's score.
# ---------------------------------------------------------------------------
NAVAMSA: Dict[str, int] = {
    "venus_strong":       4,   # D9 Venus exalt/own/(kendra+str55) = karmic faithfulness
    "venus_rahu":        -6,   # D9 Venus Rahu-afflicted = karmic marital risk
    "h7lord_strong":      4,   # D9 7th lord strong = healthy marriage energy in karma
    "jupiter_strong":     3,   # D9 Jupiter strong = dharma amplified in marriage
    "saturn_strong":      2,   # D9 Saturn strong = discipline amplified in marriage
    "venus_vargottama":   3,   # Venus same rashi D1+D9 = doubled relationship values
    "jupiter_vargottama": 2,   # Jupiter same rashi D1+D9 = doubled ethics
    "saturn_vargottama":  2,   # Saturn same rashi D1+D9 = doubled discipline
    # BASELINE: subtracted from the raw D9 sum so that an average chart
    # with ~1 dignified planet gets D9 adj ≈ 0.  Increase if still inflating.
    "baseline":           4,   # typical raw for avg chart: 1 planet exalt/own = 4 raw
}

# ---------------------------------------------------------------------------
# DARAKARAKA ADJUSTMENT  (approx -7 to +6)
# Jaimini Sutras ch. 1: planet with lowest sign-degree = spouse karaka
# ---------------------------------------------------------------------------
DARAKARAKA: Dict[str, int] = {
    "dk_strong":            2,   # DK exalt/own/str>=60 = strong spouse energy (was 3)
    "dk_favorable_house":   2,   # DK in 1/4/5/7/9 = partner energy in dharmic house (was 3)
    "dk_dusthana":         -4,   # DK in 6/8/12 = marriage karma under stress
    "dk_rahu_ketu_conj":   -3,   # DK conjunct Rahu/Ketu = karmic confusion about partner
    # Nature bonus by planet (inherent loyalty quality of the karaka)
    "nature_jupiter":       1,   # Jupiter DK = dharmic partner  (was 2)
    "nature_saturn":        1,   # Saturn DK = disciplined partner  (was 2)
    "nature_venus":         0,   # Venus DK = affectionate partner (neutral loyalty)
    "nature_mars":         -1,   # Mars DK = impulsive partner
    "nature_rahu":         -3,   # Rahu DK = karmic disruption
    "nature_ketu":         -2,   # Ketu DK = detachment
    "nature_default":       0,   # Sun / Moon / Mercury
}

# ---------------------------------------------------------------------------
# UPAPADA LAGNA ADJUSTMENT  (approx -5 to +4)
# Jaimini Sutras: A12 (Arudha of 12th) = spouse/marriage indicator
# ---------------------------------------------------------------------------
UPAPADA: Dict[str, int] = {
    "ul_lord_strong":       2,   # UL lord exalted/own/str>=60
    "ul_lord_weak":        -2,   # UL lord debilitated/str<35
    "ul_benefic_aspect":    1,   # Jupiter/Venus aspects UL
    "ul_malefic_aspect":   -2,   # Rahu/Saturn aspects UL
    "second_from_ul_ok":    1,   # 2nd from UL has benefic or strong lord
    "second_from_ul_bad":  -2,   # 2nd from UL afflicted → marriage sustenance risk
}

# ---------------------------------------------------------------------------
# JUP + SAT DOMINANCE FLAG
# When BOTH commitment_stability and moral_dharma cross their thresholds,
# "ethical backbone" is declared active — overrides Rahu/Venus-based risk.
# Used by: generate_loyalty_report, routing in llm_context summary
# ---------------------------------------------------------------------------
DOMINANCE: Dict[str, int] = {
    "commitment_min": 18,   # out of 20  (tune: 16-19)
    "dharma_min":      8,   # out of 10  (tune: 7-9)
}

# ---------------------------------------------------------------------------
# SCORE LABELS
# ---------------------------------------------------------------------------
OVERALL_LABELS = [
    (82, "Highly Loyal"),
    (67, "Loyal"),
    (60, "Mostly Loyal"),   # 60-66: strong character dims, held back by karmic factors
    (50, "Moderate"),
    (33, "Variable"),
    ( 0, "Unpredictable"),
]

DIM_LABELS = [
    (80, "Strong"),
    (60, "Good"),
    (40, "Moderate"),
    (20, "Weak"),
    ( 0, "Poor"),
]

# ---------------------------------------------------------------------------
# ASPECT ORB FACTORS
# aspects_analyzer.py stores strength 0.0–1.0 on every drishti entry:
#   1.0 = planet exactly at the ideal aspect angle
#   0.0 = planet at the edge of the aspected sign (30° off ideal)
# Loyalty scoring applies these multiplicative factors to bonuses/penalties
# so a weak-orb Jupiter aspect gives partial credit, not full.
# Conjunctions (same house) always use full_factor = 1.0.
# ---------------------------------------------------------------------------
ORB_FACTORS: Dict[str, float] = {
    "full":           0.70,   # strength >= 0.70 → full delta (1.0×)
    "partial":        0.40,   # strength 0.40–0.69 → partial (0.7×)
    # strength < 0.40 → weak (0.3×) — still present, just diminished
    "full_factor":    1.0,
    "partial_factor": 0.7,
    "weak_factor":    0.3,
}

# ---------------------------------------------------------------------------
# NAKSHATRA EMOTIONAL STABILITY (0.0 = most volatile, 1.0 = most stable)
# Classical basis: nakshatra lord + deity + psychological quality
# Thresholds: >= nak_stable_high (0.75) → +2; < nak_stable_low (0.35) → -2
#
# Volatile (< 0.35) — Rahu/Mars/Ketu lords; destructive deities:
#   Ardra(6) Rahu, Ashlesha(9) serpent, Jyeshtha(18) Indra-jealousy,
#   Mula(19) Ketu-destruction, Shatabhisha(24) Rahu, Swati(15) Rahu,
#   Bharani(2) Yama, Purva Phalguni(11) pleasure/indulgence,
#   Purva Bhadrapada(25) Mars-Jupiter fanaticism
#
# Stable (>= 0.75) — Jupiter/Moon/Saturn lords; nurturing deities:
#   Rohini(4) Moon, Pushya(8) Saturn, Uttara Phalguni(12) Uttara Ashadha(21),
#   Shravana(22) Moon, Uttara Bhadrapada(26) Saturn, Revati(27) Mercury-nurture
# ---------------------------------------------------------------------------
NAKSHATRA_STABILITY: Dict[int, float] = {
    1:  0.55,   # Ashwini      — Ketu lord; healing, impulsive starts
    2:  0.30,   # Bharani      — Venus/Yama lord; intense desire & sacrifice
    3:  0.65,   # Krittika     — Sun lord; sharp but focused
    4:  0.90,   # Rohini       — Moon lord; most stable, sensuous grounding
    5:  0.60,   # Mrigashira   — Mars lord; curious, moderately stable
    6:  0.20,   # Ardra        — Rahu lord; stormy, dissolves boundaries
    7:  0.55,   # Punarvasu    — Jupiter lord; renewal, moderate
    8:  0.85,   # Pushya       — Saturn lord; most benign, very stable
    9:  0.25,   # Ashlesha     — Mercury/serpent; deceptive, jealous love
    10: 0.60,   # Magha        — Ketu/ancestors; regal but not unstable
    11: 0.35,   # Purva Phalguni — Venus lord; pleasure-seeking, wanders
    12: 0.80,   # Uttara Phalguni — Sun lord; steady, marital promise
    13: 0.70,   # Hasta        — Moon lord; crafty but emotionally sound
    14: 0.40,   # Chitra       — Mars lord; beauty-driven, restless
    15: 0.25,   # Swati        — Rahu lord; independent, boundary-crossing
    16: 0.50,   # Vishakha     — Jupiter-Mars; goal-driven, ambivalent
    17: 0.80,   # Anuradha     — Saturn lord; devoted, very stable
    18: 0.25,   # Jyeshtha     — Mercury lord; jealous, competitive
    19: 0.20,   # Mula         — Ketu/Nirrti; uprooting, most volatile
    20: 0.45,   # Purva Ashadha — Venus lord; passionate, moderate risk
    21: 0.85,   # Uttara Ashadha — Sun lord; invincible resolve, very stable
    22: 0.75,   # Shravana     — Moon lord; listening, stable
    23: 0.55,   # Dhanishta    — Mars lord; ambitious over relationships
    24: 0.28,   # Shatabhisha  — Rahu lord; secretive, emotionally volatile
    25: 0.28,   # Purva Bhadrapada — Jupiter-Mars; fanatical oscillation
    26: 0.85,   # Uttara Bhadrapada — Saturn lord; ascetic stability
    27: 0.80,   # Revati       — Mercury/Pushan; nurturing, stable
}

# ---------------------------------------------------------------------------
# CONVENIENCE: flat export for easy import inside loyalty.py
# ---------------------------------------------------------------------------
LOYALTY_CONFIG: Dict[str, Any] = {
    "thresholds":          THRESHOLDS,
    "bases":               BASES,
    "emotional":           EMOTIONAL,
    "romantic":            ROMANTIC,
    "commitment":          COMMITMENT,
    "temptation":          TEMPTATION,
    "dharma":              DHARMA,
    "navamsa":             NAVAMSA,
    "darakaraka":          DARAKARAKA,
    "upapada":             UPAPADA,
    "dominance":           DOMINANCE,
    "overall_labels":      OVERALL_LABELS,
    "dim_labels":          DIM_LABELS,
    "nakshatra_stability": NAKSHATRA_STABILITY,
    "orb_factors":         ORB_FACTORS,
}
