from app.core.calculators.house_calculator import build_house_structure


def test_build_house_structure_print():
    # sample cusps: start at Aries 10°, then every 30° +10 offset
    cusps = [10 + i * 30 for i in range(12)]
    asc = cusps[0]

    # sample planets
    planets = {
        "Sun": {"longitude": 12.0},      # H1 (Aries)
        "Mercury": {"longitude": 15.0},  # H1 (Aries)
        "Mars": {"longitude": 100.0},    # H4 (Cancer)
        "Jupiter": {"longitude": 250.0}  # H9 (Sagittarius)
    }

    houses = build_house_structure(cusps, asc, planets)

    # pick H1
    h1 = houses.get('H1')
    print('\nH1 details:', h1)

    # basic assertions
    assert h1 is not None
    assert h1['sign'] == 'Aries'
    assert h1['lord'] is not None
    assert 'Sun' in h1['planets']
    assert 'Mercury' in h1['planets']

    # No "Ascendant" key in houses anymore — eliminated as duplicate of H1
    assert 'Ascendant' not in houses, "Ascendant alias should not be present (duplicate of H1)"

    # House-distance drishti: Jupiter is in H9, its 5th aspect lands on H1
    # (H9 + 5 - 2) % 12 + 1 = 12 % 12 + 1 = 1 → H1
    h1_incoming = h1.get('drishti_incoming', [])
    assert any(item.get('from_planet') == 'Jupiter' for item in h1_incoming), \
        f"Jupiter(H9) 5th aspect should reach H1; got: {h1_incoming}"

    # House drishti does NOT contain raw graha degree angles — only house distances
    for k in [k for k in houses if k.startswith('H')]:
        for d in houses[k].get('drishti_incoming', []) + houses[k].get('drishti_outgoing', []):
            assert isinstance(d.get('aspect_angle'), (int, float)) and d['aspect_angle'] <= 12, \
                f"House drishti aspect_angle should be a house number (≤12), got {d['aspect_angle']} in {k}"

    print('\nSample house output (H1):', h1)
