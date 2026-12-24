"""AI layer tests: privacy shield, language, safety net, classifier quality on held-out history, offline gateway."""

import pytest

from app import refs
from app.ai import gateway
from app.ai.embed import cosine, embed
from app.ai.language import detect
from app.ai.privacy import mask
from app.ai.understand import safety_flags, understand

MR_LEAK = "अर्धापूर मुख्य रस्त्यावर पाण्याची पाइपलाइन फुटली आहे. तीन दिवसांपासून पाणी वाया जात आहे."
HI_HARASS = "बस स्टॉप के पास रोज़ शाम को कुछ लोग महिलाओं को परेशान करते हैं।"


def test_privacy_shield_masks_identifiers():
    m = mask("Call me on +91 98765 43210 or ram.patil@example.com, Aadhaar 2345 6789 0123, PAN ABCDE1234F")
    assert m.counts == {"EMAIL": 1, "AADHAAR": 1, "PHONE": 1, "PAN": 1}
    assert "98765" not in m.text and "example.com" not in m.text and "[PHONE_1]" in m.text


def test_privacy_shield_leaves_normal_text():
    m = mask("Water pipeline burst near ward 4 for 3 days")
    assert m.text == "Water pipeline burst near ward 4 for 3 days" and not m.found


def test_language_detection():
    assert detect(MR_LEAK) == "mr"
    assert detect(HI_HARASS) == "hi"
    assert detect("Streetlight not working near the bus stand") == "en"


def test_safety_net():
    assert "child" in safety_flags("A child is made to work at the brick kiln")
    assert "self_harm" in safety_flags("मी आत्महत्या करेन")
    assert safety_flags("Pothole on the main road") == []


def test_embedding_is_deterministic_and_normalised():
    a, b = embed("pipeline leak"), embed("pipeline leak")
    assert a == b and abs(cosine(a, a) - 1) < 1e-6
    assert cosine(embed("pipeline leak near Ardhapur"), embed("pipeline leakage near Ardhapur")) > cosine(
        embed("pipeline leak near Ardhapur"), embed("pothole on the road in Kinwat"))


@pytest.fixture(scope="module")
def ctx(client):
    from app.db import connection
    with connection() as conn:
        yield conn, refs.categories(conn, "nanded"), refs.localities(conn, "nanded")


def test_marathi_leak_is_classified(ctx):
    conn, cats, locs = ctx
    u = understand(MR_LEAK, language="mr", categories=cats, localities=locs, neighbours=[])
    assert u.category_id == "C003" and u.confidence >= 0.85
    assert u.taluka == "Ardhapur" and u.since_days == 3


def test_hindi_harassment_never_gets_confident_wrong_route(ctx):
    conn, cats, locs = ctx
    u = understand(HI_HARASS, language="hi", categories=cats, localities=locs, neighbours=[])
    # either classified as the sensitive category, or not confident enough to skip a human
    assert u.category_id == "C017" or u.confidence < 0.85


def test_follow_up_asks_for_missing_place_in_citizen_language(ctx):
    conn, cats, locs = ctx
    u = understand("पाण्याची पाइपलाइन फुटली आहे", language="mr", categories=cats, localities=locs, neighbours=[])
    assert u.missing[0] == "taluka" and "तालुक" in u.follow_up


def test_held_out_accuracy_meets_prd_targets(ctx):
    """PRD metrics: category accuracy >= 85% and routing accuracy >= 90% on a held-out 20% of the history."""
    conn, cats, locs = ctx
    rows = conn.execute(
        "SELECT grievance_id, complaint_text, category_id, department_id FROM grievance_history"
        " WHERE tenant_id = 'nanded' ORDER BY grievance_id").fetchall()
    held = rows[::5]
    held_ids = [r["grievance_id"] for r in held]
    cat_ok = dept_ok = 0
    for r in held:
        near = refs.similar_history(conn, "nanded", embed(r["complaint_text"]), k=5, exclude=held_ids)
        u = understand(r["complaint_text"], language="en", categories=cats, localities=locs,
                       neighbours=[(n["category_id"], n["similarity"]) for n in near])
        cat_ok += u.category_id == r["category_id"]
        dept_ok += u.category_id is not None and cats[u.category_id]["responsible_department_id"] == r["department_id"]
    assert cat_ok / len(held) >= 0.85, f"category accuracy {cat_ok}/{len(held)}"
    assert dept_ok / len(held) >= 0.90, f"routing accuracy {dept_ok}/{len(held)}"


def test_gateway_offline_raises_so_callers_fall_back():
    assert gateway.configured() == []
    with pytest.raises(gateway.ProviderError):
        gateway.complete_json("x", "y")


def test_landmark_phrase_is_extracted():
    from app.ai.understand import landmark_phrase
    assert landmark_phrase("अर्धापूर, बस स्थानकाजवळ पाणी नाही") == "बस स्थानकाजवळ"
    assert landmark_phrase("Garbage near the bus stand since 3 days") == "bus stand"
    assert landmark_phrase("मंदिर के पास कचरा") == "मंदिर के पास"
    assert landmark_phrase("no place named") is None
