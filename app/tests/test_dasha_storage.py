import sys
import os
import asyncio
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app.models.input_models import KundaliInput
from app.core.services.kundali_service import generate_kundali
from app.core.services._base import fetch_d1, fetch_dashas
from app.api.routes_predictive import yogini_dasha, chara_dasha
from app.core.services import db_client

def test_dasha_storage_and_remedies_removal():
    # 1. Prepare birth details
    data = KundaliInput(
        name="Dasha Test User",
        dob="1995-08-15",
        time="08:30",
        place="Delhi, India",
        gender="M"
    )

    # 2. Generate Kundali
    result = generate_kundali(data)

    # 3. Assert remedies and dashas are NOT in the generated D1 result dictionary
    assert "vimshottari" not in result, "Vimshottari dasha should not be embedded in D1 output"
    assert "yogini_dasha" not in result, "Yogini dasha should not be embedded in D1 output"
    assert "chara_dasha" not in result, "Chara dasha should not be embedded in D1 output"
    assert "remedies" not in result, "Remedies should not be embedded in D1 output"

    # 4. Fetch the generated kundali ID
    kundali_id = result.get("meta", {}).get("_id")
    assert kundali_id is not None, "Generated D1 must return a valid _id"

    # 5. Verify the dashas are stored in the dedicated `astro_dashas` collection
    stored_dashas = fetch_dashas(kundali_id)
    assert stored_dashas is not None, "Dashas must be persisted in astro_dashas collection"
    assert stored_dashas["kundali_id"] == kundali_id
    assert "vimshottari" in stored_dashas, "vimshottari must be in stored dashas"
    assert "yogini_dasha" in stored_dashas, "yogini_dasha must be in stored dashas"
    assert "chara_dasha" in stored_dashas, "chara_dasha must be in stored dashas"

    # 6. Verify fetch_d1 enriches the D1 doc with dashas
    natal = fetch_d1(kundali_id)
    assert natal is not None
    assert "vimshottari" in natal, "fetch_d1 must enrich the natal chart with stored vimshottari dasha"
    assert "yogini_dasha" in natal, "fetch_d1 must enrich the natal chart with stored yogini dasha"
    assert "chara_dasha" in natal, "fetch_d1 must enrich the natal chart with stored chara dasha"
    assert "remedies" not in natal, "Remedies must not be in the enriched D1 doc"

    # 7. Call the yogini_dasha and chara_dasha endpoints directly
    # They should fetch from DB using the kundali_id in the input
    req_input = KundaliInput(kundali_id=kundali_id)

    async def call_endpoints():
        yd_res = await yogini_dasha(req_input)
        cd_res = await chara_dasha(req_input)
        return yd_res, cd_res

    yd_res, cd_res = asyncio.run(call_endpoints())

    assert yd_res is not None
    assert cd_res is not None
    assert "yogini_dasha" in yd_res
    assert "chara_dasha" in cd_res
    assert yd_res["system"] == "Yogini"
    assert cd_res["system"] == "Chara"
