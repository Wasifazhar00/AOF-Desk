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
