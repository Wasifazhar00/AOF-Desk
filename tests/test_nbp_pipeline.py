import fitz

from aofdesk.services.nbp_pipeline import is_nbp_aof_pdf


def test_nbp_profile_requires_four_pages_and_nbp_identity(tmp_path):
    path = tmp_path / "nbp.pdf"
    document = fitz.open()
    for index in range(4):
        page = document.new_page()
        if index == 0:
            page.insert_text((40, 40), "National Bank of Pakistan - Account Opening Form")
    document.save(path)
    document.close()
    assert is_nbp_aof_pdf(path)


def test_other_four_page_pdf_does_not_enter_nbp_pipeline(tmp_path):
    path = tmp_path / "other.pdf"
    document = fitz.open()
    for _ in range(4):
        document.new_page()
    document.save(path)
    document.close()
    assert not is_nbp_aof_pdf(path)



def test_pipeline_maps_native_english_into_data_schema(tmp_path):
    from openpyxl import Workbook
    from openpyxl.styles import PatternFill
    from scripts.generate_nbp_fixtures import generate_fixtures
    from aofdesk.services.nbp_pipeline import run_nbp_extraction

    fixture = generate_fixtures(tmp_path / "pdfs")[2]
    workbook_path = tmp_path / "master.xlsx"
    workbook = Workbook()
    data = workbook.active
    data.title = "Data"
    label_fill = PatternFill(fill_type="solid", fgColor="D9EAF7")
    value_fill = PatternFill(fill_type="solid", fgColor="FFFFFF")
    for row, label in enumerate(("Account Type", "Account Number", "Email"), start=1):
        data.cell(row, 4, label).fill = label_fill
        data.cell(row, 5).fill = value_fill
    workbook.save(workbook_path)
    workbook.close()

    result = run_nbp_extraction(fixture, workbook_path)
    account_type = next(item for item in result["candidates"]
                        if item["field"] == "Account Type")
    assert account_type["value"] == "Current"
    assert account_type["source"] == "Native PDF text"
    assert account_type["page"] == 1



def test_pipeline_returns_existing_data_identity_for_pre_save_reconciliation(tmp_path):
    from openpyxl import Workbook
    from openpyxl.styles import PatternFill
    from scripts.generate_nbp_fixtures import generate_fixtures
    from aofdesk.services.nbp_pipeline import run_nbp_extraction

    fixture = generate_fixtures(tmp_path / "pdfs")[2]
    workbook_path = tmp_path / "master.xlsx"
    workbook = Workbook()
    data = workbook.active
    data.title = "Data"
    data["E6"] = "OLD-ACCOUNT"
    data["E7"] = "Previous Customer"
    data["H8"] = "OLD-CIF"
    data["E13"] = "11111-1111111-1"
    for row, label in enumerate(("Account Type", "Account Number", "Email"), start=1):
        data.cell(row, 4, label).fill = PatternFill(fill_type="solid", fgColor="D9EAF7")
        data.cell(row, 5).fill = PatternFill(fill_type="solid", fgColor="FFFFFF")
    workbook.save(workbook_path)
    workbook.close()

    result = run_nbp_extraction(fixture, workbook_path)
    assert result["master_identity"] == {
        "name": "Previous Customer",
        "account_number": "OLD-ACCOUNT",
        "cnic": "11111-1111111-1",
        "cif": "OLD-CIF",
    }
