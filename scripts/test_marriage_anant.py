from app.core.reports.marriage import generate_marriage_report

natal = {
    "lagna": {"sign": "Gemini"},
    "planets": {
        "Moon":    {"rashi": "Aries",   "is_exalted": False, "is_debilitated": False, "house": 11, "longitude": 42.0,  "nakshatra": "Krittika", "nakshatra_index": 3, "drishti_received": []},
        "Venus":   {"rashi": "Virgo",   "is_exalted": False, "is_debilitated": True,  "house": 4,  "longitude": 171.0, "nakshatra": "Chitra",   "drishti_received": [{"from_planet": "Rahu"}]},
        "Jupiter": {"rashi": "Cancer",  "is_exalted": True,  "is_debilitated": False, "house": 2,  "longitude": 97.0,  "drishti_received": []},
        "Saturn":  {"rashi": "Gemini",  "is_exalted": False, "is_debilitated": False, "house": 1,  "longitude": 62.0,  "drishti_received": []},
        "Mars":    {"rashi": "Leo",     "is_exalted": False, "is_debilitated": False, "is_combust": True, "house": 3, "longitude": 128.0, "drishti_received": ["Saturn"]},
        "Sun":     {"rashi": "Gemini",  "house": 1,  "longitude": 68.0,  "drishti_received": []},
        "Mercury": {"rashi": "Virgo",   "house": 4,  "longitude": 169.0, "drishti_received": []},
        "Rahu":    {"rashi": "Taurus",  "house": 12, "longitude": 43.0,  "drishti_received": []},
        "Ketu":    {"rashi": "Scorpio", "house": 12, "longitude": 223.0, "drishti_received": []},
    },
    "houses": {
        "H1":  {"sign": "Gemini",      "lord": "Mercury", "planets": ["Saturn", "Sun"]},
        "H2":  {"sign": "Cancer",      "lord": "Moon",    "planets": ["Jupiter"]},
        "H3":  {"sign": "Leo",         "lord": "Sun",     "planets": ["Mars"]},
        "H4":  {"sign": "Virgo",       "lord": "Mercury", "planets": ["Venus", "Mercury"]},
        "H5":  {"sign": "Libra",       "lord": "Venus",   "planets": []},
        "H6":  {"sign": "Scorpio",     "lord": "Mars",    "planets": []},
        "H7":  {"sign": "Sagittarius", "lord": "Jupiter", "planets": []},
        "H8":  {"sign": "Capricorn",   "lord": "Saturn",  "planets": []},
        "H9":  {"sign": "Aquarius",    "lord": "Saturn",  "planets": []},
        "H10": {"sign": "Pisces",      "lord": "Jupiter", "planets": []},
        "H11": {"sign": "Aries",       "lord": "Mars",    "planets": ["Moon"]},
        "H12": {"sign": "Taurus",      "lord": "Venus",   "planets": ["Rahu", "Ketu"]},
    },
    "house_strengths": {},
    "strengths": {
        "Moon":    {"strength": 45},
        "Venus":   {"strength": 30},
        "Jupiter": {"strength": 70},
        "Saturn":  {"strength": 65},
        "Mars":    {"strength": 50},
    },
    "karakas": {"Darakaraka": {"planet": "Saturn"}},
    "vimshottari": {"mahadasha": [
        {"planet": "Jupiter", "start": "2020-01-01", "end": "2036-01-01"},
        {"planet": "Saturn",  "start": "2036-01-01", "end": "2055-01-01"},
    ]},
}

d9 = {
    "planets": {
        "Venus":   {"rashi": "Virgo",     "is_exalted": False, "is_debilitated": True,  "drishti_received": []},
        "Jupiter": {"rashi": "Libra",     "is_exalted": False, "is_debilitated": False, "drishti_received": []},
        "Saturn":  {"rashi": "Scorpio",   "is_exalted": False, "is_debilitated": False, "drishti_received": []},
        "Rahu":    {"rashi": "Gemini",    "drishti_received": []},
        "Moon":    {"rashi": "Sagittarius","drishti_received": []},
        "Mars":    {"rashi": "Taurus",    "is_exalted": False, "drishti_received": []},
        "Sun":     {"rashi": "Cancer",    "drishti_received": []},
        "Mercury": {"rashi": "Pisces",    "is_debilitated": True,  "drishti_received": []},
        "Ketu":    {"rashi": "Sagittarius","drishti_received": []},
    },
    "houses": {
        "H1":  {"sign": "Scorpio",     "lord": "Mars",    "planets": ["Saturn"]},
        "H2":  {"sign": "Sagittarius", "lord": "Jupiter", "planets": ["Moon", "Ketu"]},
        "H5":  {"sign": "Pisces",      "lord": "Jupiter", "planets": ["Mercury"]},
        "H7":  {"sign": "Taurus",      "lord": "Venus",   "planets": ["Mars"],
                "drishti_incoming": [{"from_planet": "Saturn"}]},
        "H8":  {"sign": "Gemini",      "lord": "Mercury", "planets": ["Rahu"]},
        "H9":  {"sign": "Cancer",      "lord": "Moon",    "planets": ["Sun"]},
        "H11": {"sign": "Virgo",       "lord": "Mercury", "planets": ["Venus"]},
        "H12": {"sign": "Libra",       "lord": "Venus",   "planets": ["Jupiter"]},
    },
    "house_strengths": {},
    "strengths": {
        "Jupiter": {"strength": 25},
        "Saturn":  {"strength": 65},
    },
}

ashtakavarga = {"SAV": {"Sagittarius": 32}}
active_dasha  = {"maha": "Rahu", "antar": "Rahu"}

result = generate_marriage_report(natal, d9, ashtakavarga, active_dasha=active_dasha)

bd  = result["breakdown"]
det = result["details"]
sm  = result["summary"]

SEP  = "=" * 60
SEP2 = "-" * 60

def section(title):
    print()
    print(SEP)
    print("  " + title)
    print(SEP)


# ── Header ─────────────────────────────────────────────────────────────────
section("ANANT CHART  --  INDIVIDUAL MARRIAGE STRENGTH SCORE")
print("  Lagna (D1)   : Gemini      Darakaraka  : Saturn (Jaimini)")
print("  D9 Lagna     : Scorpio     Active Dasha: Rahu MD / Rahu AD")
print(SEP)
print("  TOTAL SCORE  : %s / 100   =>  %s" % (sm["score"], sm["label"]))
print("  Post-marriage outlook : %s" % sm["post_marriage_outlook"].upper())
print("  Dasha favorable       : %s" % sm["dasha_favorable"])

# ── Score table ─────────────────────────────────────────────────────────────
section("SCORE TABLE")
print("  %-40s  %3s / %-3s   BAR" % ("MODULE", "SCR", "MAX"))
print("  " + "-"*40 + "  " + "-"*3 + "   " + "-"*3 + "   " + "-"*30)

module_meta = [
    ("h7_lord",      "MODULE 1  7th House + 7th Lord  [BPHS]",    10),
    ("navamsa",      "MODULE 2  Navamsa (D9)          [Jaimini]",   7),
    ("upapada",      "MODULE 3  Upapada Lagna         [Jaimini]",   7),
    ("venus",        "MODULE 4  Venus                 [Phaladp.]",  5),
    ("moon",         "MODULE 5  Moon Emotional Stab.",               5),
    ("saturn",       "MODULE 6  Saturn Commitment",                  5),
    ("jupiter",      "MODULE 7  Jupiter Dharma",                     3),
    ("second_house", "MODULE 8  2nd House Family     (max 10)",      5),
    ("eighth_house", "MODULE 9  8th House Longevity",                3),
    ("dasha_timing", "MODULE 10 Dasha (informational)",              3),
]
grand_total = 0
for key, label, base in module_meta:
    d   = bd[key]
    bar = "#" * d["score"] + "." * (d["max"] - d["score"])
    print("  %-40s  %3d / %-3d  [%s]" % (label, d["score"], d["max"], bar))
    grand_total += d["score"]
yoga_score = bd.get("yoga_adjustments", {}).get("score", 0)
if yoga_score != 0:
    print("  %-40s  %+3d / ±15" % ("Yoga bonus / penalty", yoga_score))
    grand_total += yoga_score
grand_total = max(0, min(100, grand_total))
print("  " + "-"*40 + "  " + "-"*3 + "   " + "-"*3)
print("  %-40s  %3d / 100" % ("TOTAL", grand_total))

# ── Per-module calculations ──────────────────────────────────────────────────
section("DETAILED CALCULATIONS PER MODULE")
for key, label, base in module_meta:
    d       = bd[key]
    tot_add = sum(d["adds"].values())
    tot_sub = sum(d["subs"].values())
    raw     = base + tot_add - tot_sub
    clamped = d["score"]
    print()
    print("  +-- %s" % label)
    print("  |")
    print("  |   Starting base          = %d" % base)
    if d["adds"]:
        print("  |")
        print("  |   BONUSES applied:")
        for rule, val in sorted(d["adds"].items(), key=lambda x: -x[1]):
            print("  |     %4d   %s" % (val, rule))
        print("  |         ---- subtotal bonuses = %d" % tot_add)
    else:
        print("  |   BONUSES: (none)")
    if d["subs"]:
        print("  |")
        print("  |   PENALTIES applied:")
        for rule, val in sorted(d["subs"].items(), key=lambda x: -x[1]):
            print("  |     %4d   %s" % (val, rule))
        print("  |         ---- subtotal penalties = %d" % tot_sub)
    else:
        print("  |   PENALTIES: (none)")
    clamp_note = ""
    if raw != clamped:
        clamp_note = "  [clamped from %d to max %d]" % (raw, d["max"])
    print("  |")
    print("  |   FORMULA : %d (base) + %d (bonuses) - %d (penalties) = %d" % (base, tot_add, tot_sub, raw))
    print("  |   RESULT  : %d / %d%s" % (clamped, d["max"], clamp_note))
    print("  +%s" % ("-"*58))

# ── Planetary context ────────────────────────────────────────────────────────
section("PLANETARY PLACEMENTS USED IN SCORING")

h7  = det["seventh_house"]
nav = det["navamsa"]
ven = det["venus"]
moo = det["moon"]
sat = det["saturn"]
jup = det["jupiter"]
dsh = det["dasha"]
kd  = h7["kuja_dosha"]
kt  = h7["kartari"]

print("  D1 7th House")
print("    Sign        : %s" % h7["sign"])
print("    Lord        : %s  (in house H%s,  dignity=%s)" % (h7["lord"], h7["lord_house"], h7["lord_dignity"]))
print("    Planets H7  : %s" % (h7["planets_in_h7"] or "none"))
print("    SAV score   : %s  (>=28 good, >=35 strong)" % h7["sav"])
print("    BAV Venus   : %s  BAV Jupiter: %s" % (
    h7.get("bav", {}).get("Venus"), h7.get("bav", {}).get("Jupiter")))
print("    Kuja Dosha  : present=%s  cancelled=%s  reasons=%s" % (
    kd["present"], kd["cancelled"], kd["cancel_reasons"] or "N/A"))
print("    Papakartari : %s  planets H6=%s  H8=%s" % (
    kt["papakartari"],
    kt["papakartari_planets"]["H6"],
    kt["papakartari_planets"]["H8"]))
print("    Shubhakart. : %s  planets H6=%s  H8=%s" % (
    kt["shubhakartari"],
    kt["shubhakartari_planets"]["H6"],
    kt["shubhakartari_planets"]["H8"]))

print()
print("  D9 Navamsa")
print("    D9 7th Sign : %s  Lord: %s" % (nav["d9_h7_sign"], nav["d9_h7_lord"]))
dk_d1_h = nav.get("darakaraka_d1_house") or "?"
dk_d9_h = nav.get("darakaraka_d9_house") or "?"
print("    Darakaraka  : %s  (D1 house: H%s  D9 house: H%s)" % (nav["darakaraka"], dk_d1_h, dk_d9_h))
print("    Post-marriage outlook : %s" % nav["post_marriage_outlook"])

ul = det.get("upapada") or {}
print()
print("  Upapada Lagna (Jaimini - Arudha of H12)")
print("    UL House    : H%s  Sign: %-12s  Lord: %s" % (
    ul.get("upapada_house", "?"), ul.get("upapada_sign", "?"), ul.get("upapada_lord", "?")))
print("  UL 2nd from : H%s  Planets: %s" % (ul.get("ul_2nd_house", "?"), ul.get("ul2_planets") or []))

print()
print("  Significator Planets (D1)")
print("    %-8s  H%-2s  %-12s  dignity=%-12s  combust=%s  retro=%s  nakshatra=%s (nak_delta=%+d)" % (
    "Venus", ven["venus_house"], ven["venus_rashi"], ven["venus_dignity"],
    ven["venus_combust"], ven["venus_retro"],
    ven.get("venus_nakshatra", "?"), ven.get("venus_nak_delta", 0)))
print("    %-8s  H%-2s  %-12s  dignity=%-12s  nakshatra=%s (nak_delta=%+d)" % (
    "Moon", moo["moon_house"], moo["moon_rashi"], moo["moon_dignity"],
    moo["moon_nakshatra"], moo.get("moon_nak_delta", 0)))
print("    %-8s  H%-2s  %-12s  dignity=%-12s  aspects_H7=%s" % (
    "Saturn", sat["saturn_house"], sat["saturn_rashi"], sat["saturn_dignity"], sat["saturn_aspects_h7"]))
print("    %-8s  H%-2s  %-12s  dignity=%-12s  asp_H7=%-5s  asp_Venus=%s" % (
    "Jupiter", jup["jupiter_house"], jup["jupiter_rashi"], jup["jupiter_dignity"],
    jup["jupiter_aspects_h7"], jup["jupiter_aspects_venus"]))

print()
print("  Dasha Timing")
print("    Active dasha   : %s MD  /  %s AD" % (dsh["active"]["maha"], dsh["active"]["antar"]))
print("    Favorable      : %s  (Jupiter in important set: %s)" % (
    dsh["dasha_favorable"], sorted(dsh["important_planets"])))
print("    Alignment pct  : %s%%" % dsh["dasha_score_pct"])

# ── Yoga detection ──────────────────────────────────────────────────────────
section("YOGA DETECTION")
yoga_det = det.get("yogas", {})
pos_yogas  = yoga_det.get("positive", [])
neg_yogas  = yoga_det.get("negative", [])
yoga_adds  = yoga_det.get("score_adds", {})
yoga_subs  = yoga_det.get("score_subs", {})
yoga_bonus = yoga_det.get("yoga_bonus", 0)
nbry       = yoga_det.get("neechabhanga", {})
ksy        = yoga_det.get("kala_sarpa", {})

print("  Yoga bonus applied : %+d pts (cap: +15 / -15)" % yoga_bonus)
print()
print("  POSITIVE YOGAS:")
if pos_yogas:
    for y in pos_yogas:
        bonus = yoga_adds.get(y["name"].split("_")[0].lower() +
                              "_" + "_".join(y["name"].split("_")[1:]).lower(), "")
        print("    [+]  %-35s  [%s]" % (y["name"], y["source"]))
        print("         %s" % y["desc"])
        if y.get("reasons"):
            print("         Cancellation reasons: %s" % y["reasons"])
else:
    print("    (none)")
print()
print("  SCORE ADDS from yogas :", yoga_adds if yoga_adds else "(none)")
print()
print("  NEGATIVE YOGAS:")
if neg_yogas:
    for y in neg_yogas:
        print("    [!]  %-35s  [%s]" % (y["name"], y["source"]))
        print("         %s" % y["desc"])
else:
    print("    (none)")
print()
print("  SCORE SUBS from yogas :", yoga_subs if yoga_subs else "(none)")
print()
print("  Kala Sarpa      : present=%s  type=%s" % (ksy.get("present"), ksy.get("type")))
print()
print("  Neechabhanga checks:")
for planet, nb in nbry.items():
    if nb.get("present"):
        print("    %s: debilitated=True  cancelled=%s  reasons=%s" % (
            planet, nb.get("cancelled"), nb.get("reasons", [])))
    else:
        print("    %s: not debilitated (skipped)" % planet)

# ── Final interpretation ────────────────────────────────────────────────────
section("FINAL INTERPRETATION")
print("  Score : %s / 100   =>   %s" % (sm["score"], sm["label"]))
print()
print("  STRENGTHS:")
for x in sm["strength_areas"]:
    print("    [+]  %s" % x)
if not sm["strength_areas"]:
    print("    (none)")
print()
print("  WEAK AREAS:")
for x in sm["weak_areas"]:
    print("    [-]  %s" % x)
if not sm["weak_areas"]:
    print("    (none)")
print()
print("  RISK FACTORS:")
for x in sm["risk_factors"]:
    print("    [!]  %s" % x)
if not sm["risk_factors"]:
    print("    (none)")
print()
print(SEP)
div = sm.get("divorce_vulnerability") or {}
print("  DIVORCE VULNERABILITY INDEX: %s / 10  =>  %s" % (div.get("score"), div.get("label")))
for f in (div.get("factors") or []):
    print("    [!]  %s" % f)
print()
print(SEP)
