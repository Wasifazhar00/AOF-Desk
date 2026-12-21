from aofdesk.services.applicants import applicant_role_for_field, review_applicant_structure


def test_applicant_roles_are_inferred_from_explicit_schema_labels():
    assert applicant_role_for_field("Applicant 1 CNIC") == "Primary Applicant"
    assert applicant_role_for_field("Joint Applicant 2 Name") == "Joint Applicant 2"
    assert applicant_role_for_field("Legal Guardian Name") == "Guardian / Parent"


def test_joint_account_requires_separate_applicant_destinations():
    result = review_applicant_structure(
        [{"field": "Account Holder Name"}],
        form_scope="Joint Savings",
    )
    assert result["blocked"]
    assert "separate joint applicant destination" in result["issues"][0]


def test_minor_account_requires_guardian_fields():
    result = review_applicant_structure(
        [{"field": "Minor Applicant Name"}],
        form_scope="Minor Savings",
    )
    assert result["blocked"]
    assert "guardian/parent fields" in result["issues"][0]


def test_minor_account_accepts_explicit_guardian_fields():
    result = review_applicant_structure(
        [{"field": "Minor Applicant Name"}, {"field": "Guardian Father Name"}],
        form_scope="Minor Savings",
    )
    assert not result["blocked"]
    assert "Guardian / Parent" in result["roles"]


def test_joint_account_accepts_primary_and_separate_joint_fields():
    result = review_applicant_structure(
        [{"field": "Account Holder Name"}, {"field": "Joint Applicant 2 Name"}],
        form_scope="Joint Savings",
    )
    assert not result["blocked"]
    assert "Primary Applicant" in result["roles"]
    assert "Joint Applicant 2" in result["roles"]


def test_minor_account_applicant_one_is_classified_as_minor():
    result = review_applicant_structure(
        [{"field": "Applicant 1 CNIC"}, {"field": "Guardian Name"}],
        form_scope="Minor Savings",
    )
    assert not result["blocked"]
    assert "Minor Applicant" in result["roles"]


def test_minor_account_recognizes_father_husband_field_as_guardian():
    result = review_applicant_structure(
        [{"field": "Applicant 1 CNIC"}, {"field": "Father / Husband Name"}],
        form_scope="Minor Savings",
    )
    assert not result["blocked"]
    assert "Guardian / Parent" in result["roles"]

def test_numbered_joint_applicants_keep_their_distinct_roles():
    assert applicant_role_for_field("Joint Applicant 2 Name") == "Joint Applicant 2"
    assert applicant_role_for_field("Joint Applicant 3 CNIC") == "Joint Applicant 3"
    result = review_applicant_structure(
        [
            {"field": "Account Holder Name"},
            {"field": "Joint Applicant 2 Name"},
            {"field": "Joint Applicant 3 CNIC"},
        ],
        form_scope="Joint Savings",
    )
    assert not result["blocked"]
    assert "Joint Applicant 2" in result["roles"]
    assert "Joint Applicant 3" in result["roles"]
