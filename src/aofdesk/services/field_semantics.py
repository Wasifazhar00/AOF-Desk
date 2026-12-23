"""Offline semantic helpers for bilingual AOF field matching and review grouping.

These are deterministic, explainable rules. They never call a cloud model and
never silently convert a weak inference into an approved workbook value.
"""
from __future__ import annotations

import re

from aofdesk.services.learning import normalize_label


_FIELD_ALIASES = {
    "accounttype": (
        "Account Type", "Type of Account", "Account Category",
        "Nature of Account", "Product Type", "A/C Type", "Account Product",
    ),
    "businessnature": (
        "Nature of Business", "Business Nature", "Business Activity",
        "Type of Business", "Trade / Business", "Business Category",
    ),
    "businessname": (
        "Business Name", "Name of Business", "Trade Name", "Shop Name",
        "Name of Shop", "Business / Trade Name",
    ),
    "sourceoffunds": (
        "Source of Funds", "Source of Income", "Source of Wealth",
        "Fund Provider", "Remitter", "Provider of Funds",
    ),
    # Explicit labels used by the supplied bilingual NBP AOF and the user's
    # Data master sheet. These are label-only aliases; values still pass
    # through the normal semantic and confidence checks.
    "accounttitle": ("Title of Account", "Account Title", "Title"),
    "accountnumber": ("Account Number", "Account No", "Account No."),
    "customername": ("Name as per CNIC", "Name as per NIC", "Customer Name"),
    "fathername": ("Father/ Husband Name", "Father/Husband Name", "Father Name"),
    "cnic": ("Identity No", "Identity Number", "CNIC Number", "CNIC No"),
    "cif": ("CIF No", "CIF Number", "Customer Information File Number"),
    "mobile": ("Mobile No", "Mobile Number", "Cell No"),
    "occupation": ("Occupation", "Profession", "Profession / Occupation"),
    "accountmandate": ("Account Operation Mode", "Mode of Account Operation"),
    "city": ("City", "City / Tehsil", "Tehsil"),
}


_BUSINESS_SUFFIXES = (
    "general store", "karyana store", "grocery store", "medical store",
    "mobile store", "mobile shop", "hardware store", "shoe store",
    "clothing store", "book shop", "stationery shop", "super store",
    "supermarket", "auto workshop", "repair workshop", "dairy farm",
    "cattle farm", "beauty salon", "barber shop", "tailoring shop",
    "electrical store", "electronics store", "departmental store",
    "restaurant", "bakery", "pharmacy", "wholesale", "retail",
    "traders", "trading", "transport", "construction", "agriculture",
    "real estate", "school", "academy", "clinic", "laboratory",
)


def semantic_aliases_for_field(field: str, value_type: str = "") -> list[str]:
    """Return conservative synonyms for a known destination field."""
    key = normalize_label(field).replace(" ", "")
    kind = normalize_label(value_type).replace(" ", "")
    if key in {"accounttype", "typeofaccount", "accountcategory", "natureofaccount"} or kind == "accounttype":
        return list(_FIELD_ALIASES["accounttype"])
    if key in {"natureofbusiness", "businessnature", "businesstype"} or kind == "businessnature":
        return list(_FIELD_ALIASES["businessnature"])
    if key in {"businessname", "nameofbusiness", "tradename", "shopname"} or kind == "businessname":
        return list(_FIELD_ALIASES["businessname"])
    if key in {"sourceoffunds", "sourceofincome", "fundprovider", "remitter", "sourceoffund"} or kind == "sourceoffunds":
        return list(_FIELD_ALIASES["sourceoffunds"])
    aliases_by_key = {
        "title": "accounttitle", "accounttitle": "accounttitle",
        "accountnumber": "accountnumber", "accountno": "accountnumber",
        "accountholdername": "customername", "customername": "customername",
        "nameaspercnic": "customername", "fathername": "fathername",
        "fatherhusbandname": "fathername", "cnic": "cnic",
        "cnicnumber": "cnic", "identitynumber": "cnic",
        "cif": "cif", "cifnumber": "cif",
        "contactnopakistan": "mobile", "mobileno": "mobile",
        "mobilenumber": "mobile", "professionoccupation": "occupation",
        "profession": "occupation", "occupation": "occupation",
        "mandateofaccount": "accountmandate", "citystate": "city",
        "city": "city",
    }
    if key in {"accounttypeproductchoosen", "accounttypeproductchosen", "accountproduct"} or kind in {"product", "accounttype"}:
        return list(_FIELD_ALIASES["accounttype"])
    alias_key = aliases_by_key.get(key)
    if alias_key:
        return list(_FIELD_ALIASES[alias_key])
    return []


def infer_business_nature(business_name: str) -> tuple[str, str] | None:
    """Infer a business activity only from a recognized trailing trade phrase."""
    name = re.sub(r"\s+", " ", str(business_name or "")).strip(" ,.-")
    if not name:
        return None
    normalized = name.casefold()
    for suffix in sorted(_BUSINESS_SUFFIXES, key=len, reverse=True):
        if normalized == suffix or normalized.endswith(" " + suffix):
            return suffix.title(), f'Matched explicit business-name suffix "{suffix}".'
    return None


def enrich_business_nature(candidates: list[dict]) -> int:
    """Fill a blank Nature of Business from an explicit, recognizable name suffix.

    The inferred value is always marked as requiring human review. Existing
    extracted values are never overwritten.
    """
    business_name = next((
        item for item in candidates
        if (
            normalize_label(item.get("field", "")).replace(" ", "")
            in {"businessname", "nameofbusiness", "tradename", "shopname", "businesstradename"}
            or ("business" in normalize_label(item.get("field", ""))
                and "name" in normalize_label(item.get("field", "")))
            or normalize_label(item.get("value_type", "")) == "businessname"
        )
    ), None)
    nature = next((
        item for item in candidates
        if normalize_label(item.get("field", "")).replace(" ", "")
        in {"natureofbusiness", "businessnature", "businesstype"}
        or normalize_label(item.get("value_type", "")) == "businessnature"
    ), None)
    if (not business_name or not nature or nature.get("not_applicable")
            or str(nature.get("value") or "").strip()):
        return 0
    inferred = infer_business_nature(business_name.get("value", ""))
    if not inferred:
        return 0
    value, explanation = inferred
    nature["value"] = value
    nature["not_found"] = False
    nature["not_applicable"] = False
    nature["source"] = "Offline semantic inference · business name"
    nature["source_label"] = business_name.get("source_label") or business_name.get("field", "Business Name")
    nature["source_line"] = f'{business_name.get("field", "Business Name")}: {business_name.get("value", "")}'
    nature["semantic_inference"] = True
    nature["semantic_inference_detail"] = explanation
    nature["needs_review"] = True
    nature["confidence"] = min(float(nature.get("confidence") or 75.0), 75.0)
    nature["confidence_threshold"] = max(float(nature.get("confidence_threshold") or 90.0), 90.0)
    nature["validation_error"] = ""
    return 1


def review_group_for_field(field: str, source_label: str = "") -> str:
    """Put a field into a plain-language group for the review screen."""
    text = normalize_label(f"{field} {source_label}")
    compact = text.replace(" ", "")
    if any(token in compact for token in (
        "nextofkin", "nok", "emergencycontact", "emergencyname",
        "emergencyphone", "emergencyaddress",
    )):
        return "Emergency contact / Next of Kin"
    if any(token in compact for token in (
        "sourceoffunds", "sourceofincome", "sourceofwealth", "fundprovider",
        "remitter", "providerfund", "remittance", "expectedturnover",
    )):
        return "Fund provider / Source of funds"
    if any(token in compact for token in (
        "natureofbusiness", "businessnature", "businessname", "nameofbusiness",
        "employer", "workplace", "businessaddress", "occupation", "profession",
    )):
        return "Business / Employment"
    if any(token in compact for token in (
        "accounttype", "typeofaccount", "accountcategory", "accountnumber",
        "accounttitle", "mandateofaccount", "branchcode", "branchname",
        "currency", "debitcard", "iban", "cif",
    )):
        return "Account details"
    if any(token in compact for token in (
        "name", "cnic", "nationalid", "dateofbirth", "dob", "gender",
        "father", "mother", "marital", "nationality", "address",
        "mobile", "phone", "email", "residence",
    )):
        return "Personal details"
    return "Other details"
