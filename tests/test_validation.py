from aofdesk.services.validation import (
    confidence_requires_review,
    validate_candidate_value,
)


def test_cnic_formats_and_rejects_wrong_length():
    result = validate_candidate_value("CNIC Number", "3520212345671")
    assert result["valid"]
    assert result["normalized"] == "35202-1234567-1"
    assert not validate_candidate_value("CNIC", "12345-123-1")["valid"]


def test_pakistani_mobile_normalization():
    assert validate_candidate_value("Mobile Number", "+92 300 1234567")["normalized"] == "03001234567"
    assert validate_candidate_value("Mobile", "12345")["valid"] is False


def test_dates_are_validated_and_normalized():
    assert validate_candidate_value("Date of Birth", "1990-04-05")["normalized"] == "05/04/1990"
    assert not validate_candidate_value("Date of Birth", "31/02/2000")["valid"]


def test_iban_validation():
    assert validate_candidate_value("IBAN", "PK00 0000 0000 0000 0000 0000")["valid"]


def test_low_ocr_confidence_requires_review():
    assert confidence_requires_review("Tesseract OCR", 61.5)
    assert confidence_requires_review("Tesseract OCR", None)
    assert confidence_requires_review("Tesseract OCR", 90, low_confidence_words=2)
    assert not confidence_requires_review("Native PDF text", None)
    assert not confidence_requires_review("Tesseract OCR", 88)
