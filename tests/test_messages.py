import pytest

from followthrough.messages import TEMPLATES, UnsafeMessage, forbidden_terms_in, render, template_fields

SAFE = {"name": "Asha", "clinic": "City Health Centre", "place": "Room 4", "date": "12 Jan", "phone": "0000"}


@pytest.mark.parametrize("template_id", sorted(TEMPLATES))
def test_every_template_renders_cleanly(template_id):
    fields = {k: v for k, v in SAFE.items() if k in template_fields(template_id)}
    text = render(template_id, **fields)
    assert forbidden_terms_in(text) == []


@pytest.mark.parametrize("template_id", sorted(TEMPLATES))
def test_raw_templates_contain_no_forbidden_terms(template_id):
    assert forbidden_terms_in(TEMPLATES[template_id]) == []


@pytest.mark.parametrize(
    "clinic",
    ["District TB Centre", "Chest Clinic", "X-ray unit", "XRAY Lab", "टीबी केंद्र", "क्षय रोग अस्पताल", "Tuberculosis ward"],
)
def test_filled_fields_are_checked(clinic):
    with pytest.raises(UnsafeMessage):
        render("reminder_en", **{**SAFE, "clinic": clinic})


def test_words_are_matched_whole():
    # "tb" inside another word, or "result" inside "consultation", must not trip the check.
    assert forbidden_terms_in("Stbx consultations at Lungi Road") == []


def test_missing_field_raises():
    with pytest.raises(ValueError):
        render("reminder_en", name="Asha")


def test_unknown_template_raises():
    with pytest.raises(KeyError):
        render("nope")
