"""
One-shot patch for yoga_detector.py:
Replace the v1 Neechabhanga section (lines 1403-1509, 0-indexed) with clean code.
"""
path = r'd:\astro_app\app\core\analysis\yoga_detector.py'

with open(path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

# ---- Locate boundaries ----
# Start: the line containing "4️⃣ Neech Banga & Neech Banga Raj Yoga"
# End (inclusive): last line before "# Return all found yogas"
start_line = None
end_line = None
for i, l in enumerate(lines):
    if 'Neech Banga & Neech Banga Raj Yoga' in l:
        start_line = i
    if start_line and '# Return all found yogas' in l:
        end_line = i - 1  # keep the comment + return; replace everything before it
        break

if start_line is None or end_line is None:
    raise RuntimeError(f"Could not locate section: start={start_line} end={end_line}")

print(f"Replacing lines {start_line}..{end_line} (0-indexed)")

new_block = """\
    # ----------------
    # 4️⃣ Neech Banga & Neech Banga Raj Yoga
    # ----------------
    # Condition: debilitated planet conjoined an actually-exalted planet (same house).
    # If the combination falls in a Kendra → Rāj grade.
    # Full five-condition BPHS Neechabhanga (including kendra lords / dispositors)
    # is evaluated by check_neechabhanga(); v1 covers only the conjunction case.

    for p_deb, deb_sign in _DEBIL_SIGNS.items():
        if p_deb not in planets:
            continue
        p_info = planets[p_deb]
        deb_sign_idx = _SIGN_NAMES.index(deb_sign)
        if not (p_info.get('is_debilitated') or
                sign_from_long(p_info.get('longitude', 0)) == deb_sign_idx):
            continue
        deb_house = planet_house.get(p_deb)
        if deb_house is None:
            continue  # House not resolvable from pre-built map; skip

        exalted_found = None
        for p_exc in _EXALT_SIGNS:
            if p_exc == p_deb or p_exc not in planets:
                continue
            if planet_house.get(p_exc) == deb_house and planets[p_exc].get('is_exalted'):
                exalted_found = p_exc
                break

        if exalted_found:
            if deb_house in KENDRA_HOUSES:
                yogas.append(
                    f"Neech Banga Rāj Yoga ({p_deb} with exalted {exalted_found} "
                    f"in Kendra H{deb_house})"
                )
            else:
                yogas.append(
                    f"Neech Banga Yoga ({p_deb} with exalted {exalted_found} "
                    f"in H{deb_house})"
                )

"""

new_lines = lines[:start_line] + [new_block] + lines[end_line + 1:]

with open(path, 'w', encoding='utf-8') as f:
    f.writelines(new_lines)

print("Patch applied successfully.")
print(f"File now has {len(new_lines)} lines (was {len(lines)}).")
