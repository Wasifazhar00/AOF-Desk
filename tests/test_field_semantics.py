from aofdesk.services.field_semantics import (
    enrich_business_nature,
    infer_business_nature,
    review_group_for_field,
    semantic_aliases_for_field,
)


def test_karyana_store_suffix_infers_business_nature_but_not_owner_name():
    assert infer_business_nature("Asif Karyana Store") == (
        "Karyana Store",
        'Matched explicit business-name suffix "karyana store".',
    )
    assert infer_business_nature("Asif") is None
    assert infer_business_nature("  Asif   Karyana   Store  ") == (
        "Karyana Store", 'Matched explicit business-name suffix "karyana store".',
    )


def test_business_nature_is_added_as_review_only_semantic_candidate():
    candidates = [
        {"field": "Business Name", "value": "Asif Karyana Store", "source_label": "Business Name"},
        {"field": "Nature of Business", "value": "", "not_found": True,
         "confidence_threshold": 90},
    ]
    assert enrich_business_nature(candidates) == 1
    nature = candidates[1]
    assert nature["value"] == "Karyana Store"
    assert nature["not_found"] is False
    assert nature["semantic_inference"] is True
    assert nature["needs_review"] is True
    assert nature["confidence"] < nature["confidence_threshold"]


def test_existing_business_nature_is_never_overwritten():
    candidates = [
        {"field": "Business Name", "value": "Asif Karyana Store"},
        {"field": "Nature of Business", "value": "Retail Grocery"},
    ]
    assert enrich_business_nature(candidates) == 0
    assert candidates[1]["value"] == "Retail Grocery"


def test_account_type_synonyms_are_available_for_pdf_label_matching():
    aliases = {value.casefold() for value in semantic_aliases_for_field("Account Type")}
    assert {"type of account", "account category", "nature of account"} <= aliases


def test_review_groups_cover_personal_business_nok_and_funds():
    assert review_group_for_field("CNIC Number") == "Personal details"
    assert review_group_for_field("Nature of Business") == "Business / Employment"
    assert review_group_for_field("Next of Kin Contact Number") == "Emergency contact / Next of Kin"
    assert review_group_for_field("Source of Funds") == "Fund provider / Source of funds"
    assert review_group_for_field("Account Type") == "Account details"


def test_business_trade_name_label_is_supported():
    candidates = [
        {"field": "Business / Trade Name", "value": "Asif Karyana Store"},
        {"field": "Nature of Business", "value": "", "not_found": True},
    ]
    assert enrich_business_nature(candidates) == 1
    assert candidates[1]["value"] == "Karyana Store"
