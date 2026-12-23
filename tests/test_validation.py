from datetime import date

from aofdesk.services.validation import (
    confidence_requires_review,
    validate_candidate_value,
    validate_related_values,
)


def test_cnic_formats_and_rejects_wrong_length():
    result = validate_candidate_value("CNIC Number", "3520212345671")
    assert result["valid"]
    assert result["normalized"] == "35202-1234567-1"
    assert not validate_candidate_value("CNIC", "12345-123-1")["valid"]
    assert validate_candidate_value("Identity No", "ID-A7X-2034")["valid"]
    assert validate_candidate_value("Title of Account", "Wasif Azhar")["valid"]


def test_international_phone_normalization():
    assert validate_candidate_value("Mobile Number", "+92 300 1234567")["normalized"] == "+923001234567"
    assert validate_candidate_value("Mobile", "12345")["valid"] is False


def test_structured_numeric_fields_reject_ocr_noise_but_accept_urdu_digits():
    assert validate_candidate_value("CNIC", "۳۵۲۰۲-۱۲۳۴۵۶۷-۱")["valid"]
    assert not validate_candidate_value("CNIC", "CNIC 35202-1234567-1")["valid"]
    assert validate_candidate_value("Account Number", "A1234567890")["valid"]
    assert validate_candidate_value("Mobile Number", "0300-123-4567")["valid"]
    assert not validate_candidate_value("Mobile Number", "0300 123 4567 ext 2")["valid"]
    assert not validate_candidate_value("Mobile Number", "0300+1234567")["valid"]
    assert not validate_candidate_value("Mobile Number", "++923001234567")["valid"]
    assert not validate_candidate_value("Mobile Number", "123-4567-+")["valid"]
    assert not validate_candidate_value("Age", "36 years")["valid"]


def test_dates_are_validated_and_normalized():
    assert validate_candidate_value("Date of Birth", "1990-04-05")["normalized"] == "05/04/1990"
    assert not validate_candidate_value("Date of Birth", "31/02/2000")["valid"]



def test_future_account_opening_date_is_warning_but_future_birth_date_is_invalid():
    opening = validate_candidate_value("Account Opening Date", "31/12/2099")
    assert opening["valid"]
    assert opening["normalized"] == "31/12/2099"
    assert opening["warnings"]
    assert not validate_candidate_value("Date of Birth", "31/12/2099")["valid"]


def test_iban_validation_checks_length_country_and_mod97():
    assert validate_candidate_value("IBAN", "PK36 SCBL 0000 0011 2345 6702")["valid"]
    invalid = validate_candidate_value("IBAN", "PK00 0000 0000 0000 0000 0000")
    assert invalid["valid"] is False
    assert "mod-97" in invalid["issues"][0]


def test_account_number_accepts_document_specific_lengths():
    assert validate_candidate_value("Account Number", "1234567890")["valid"]
    assert validate_candidate_value("Account Number", "123456789")["valid"]
    assert validate_candidate_value("Account Number", "ACCT-2048-A")["valid"]
    assert not validate_candidate_value("Account Number", "12")["valid"]


def test_name_and_amount_sanity_checks():
    assert validate_candidate_value("Customer Name", "Wasif Azhar")["valid"]
    assert not validate_candidate_value("Customer Name", "123456789")["valid"]
    assert validate_candidate_value("Monthly Income", "Rs. 125,000.50")["normalized"] == "125000.50"
    assert not validate_candidate_value("Monthly Income", "unknown")["valid"]


def test_name_as_per_cnic_and_cnic_dates_use_the_correct_validators():
    assert validate_candidate_value("Name as per CNIC", "Wasif Azhar")["valid"]
    assert validate_candidate_value("CNIC Issue Date", "01/01/2020")["valid"]
    assert validate_candidate_value("CNIC Expiry Date", "01/01/2030")["valid"]


def test_related_dob_age_and_cnic_dates():
    issues = validate_related_values(
        {
            "date_of_birth": "05/04/1990",
            "age": "20",
            "cnic_issue_date": "01/01/1980",
            "cnic_expiry_date": "01/01/1979",
        },
        today=date(2026, 12, 18),
    )
    assert len(issues) == 3


def test_zero_amount_is_not_mistaken_for_an_empty_value():
    result = validate_candidate_value("Monthly Income", 0)
    assert result["valid"]
    assert result["normalized"] == "0"


def test_numbered_applicant_date_checks_are_scoped_independently():
    values = {
        "Applicant 1 Date of Birth": "05/04/1990",
        "Applicant 1 Age": "36",
        "Applicant 1 CNIC Issue Date": "01/01/2008",
        "Applicant 1 CNIC Expiry Date": "01/01/2030",
        "Joint Applicant 2 Date of Birth": "05/04/2000",
        "Joint Applicant 2 Age": "26",
        "Joint Applicant 2 CNIC Issue Date": "01/01/2018",
        "Joint Applicant 2 CNIC Expiry Date": "01/01/2035",
    }
    assert validate_related_values(values, today=date(2026, 12, 18)) == []

    values["Joint Applicant 2 Age"] = "16"
    values["Joint Applicant 2 CNIC Issue Date"] = "01/01/1998"
    issues = validate_related_values(values, today=date(2026, 12, 18))
    assert len(issues) == 2
    assert all(issue.startswith("Joint Applicant 2:") for issue in issues)


def test_low_ocr_confidence_requires_review():
    assert confidence_requires_review("Tesseract OCR", 61.5)
    assert confidence_requires_review("Tesseract OCR", None)
    assert confidence_requires_review("Tesseract OCR", 90, low_confidence_words=2)
    assert not confidence_requires_review("Native PDF text", None)
    assert not confidence_requires_review("Tesseract OCR", 88)


def test_indra_and_other_recognition_sources_require_review_when_unscored():
    assert confidence_requires_review("Indra second opinion", None)
    assert confidence_requires_review("Paddle multilingual recognition", None)


def test_non_finite_ocr_confidence_always_requires_review():
    for score in (float("nan"), float("inf"), float("-inf")):
        assert confidence_requires_review("Tesseract OCR", score)


def test_invalid_ocr_confidence_always_requires_review():
    for score in ("not-a-score", object()):
        assert confidence_requires_review("Tesseract OCR", score)


def test_urdu_digits_are_normalized_in_dates_and_amounts():
    date_result = validate_candidate_value("Date of Birth", "۱۲/۰۳/۱۹۹۰")
    amount_result = validate_candidate_value("Monthly Income", "۱۲۳۴۵")
    assert date_result["valid"] is True
    assert date_result["normalized"] == "12/03/1990"
    assert amount_result["valid"] is True
    assert amount_result["normalized"] == "12345"
