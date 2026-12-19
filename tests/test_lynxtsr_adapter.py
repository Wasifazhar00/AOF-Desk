import pytest

from aofdesk.services.lynxtsr_adapter import (
    GridCell, GridValidationError, adapt_structure_grid, to_aof_rows,
)


def test_grid_assigns_native_words_and_maps_crop_pixels_to_pdf_points():
    result = adapt_structure_grid(
        [[GridCell((0, 0, 100, 40)), GridCell((100, 0, 200, 40))]],
        [
            (110, 220, 130, 240, "Account"),
            (310, 220, 350, 240, "12345"),
        ],
        crop_size=(200, 40),
        pdf_crop_bbox=(100, 200, 500, 280),
        engine_version="test",
        model_sha256="abc",
    )
    cells = result.rows[0]
    assert [cell.text for cell in cells] == ["Account", "12345"]
    assert cells[0].bbox == (100, 200, 300, 280)
    assert (cells[0].row_index, cells[0].col_index) == (0, 0)
    assert (cells[1].row_index, cells[1].col_index) == (0, 1)
    assert cells[1].bbox == (300, 200, 500, 280)
    assert result.engine == "lynxtsr"
    assert result.engine_version == "test"
    assert result.model_sha256 == "abc"
    assert to_aof_rows(result)[0][0][0] == "Account"


def test_grid_preserves_merged_cell_spans_and_blank_value_cells():
    result = adapt_structure_grid(
        [[
            {"bbox": (0, 0, 40, 20)},
            {"bbox": (40, 0, 200, 20), "col_span": 3},
        ]],
        [(5, 5, 30, 15, "Account")],
        crop_size=(200, 20),
        pdf_crop_bbox=(0, 0, 200, 20),
    )
    assert result.rows[0][1].text == ""
    assert result.rows[0][1].col_span == 3


@pytest.mark.parametrize("bad_box", [
    (-1, 0, 20, 20), (0, 0, 201, 20), (10, 10, 10, 20),
    (0, 0, float("nan"), 20),
])
def test_grid_rejects_invalid_or_out_of_crop_cells(bad_box):
    with pytest.raises(GridValidationError):
        adapt_structure_grid(
            [[GridCell(bad_box)]], [],
            crop_size=(200, 100), pdf_crop_bbox=(0, 0, 200, 100),
        )


def test_grid_rejects_empty_rows_and_invalid_crop_dimensions():
    with pytest.raises(GridValidationError):
        adapt_structure_grid([[]], [], crop_size=(200, 100),
                              pdf_crop_bbox=(0, 0, 200, 100))
    with pytest.raises(GridValidationError):
        adapt_structure_grid([[GridCell((0, 0, 20, 20))]], [],
                              crop_size=(0, 100), pdf_crop_bbox=(0, 0, 200, 100))


def test_word_is_assigned_once_even_when_predicted_cells_touch():
    result = adapt_structure_grid(
        [[GridCell((0, 0, 110, 40)), GridCell((90, 0, 200, 40))]],
        [(80, 10, 120, 30, "Boundary")],
        crop_size=(200, 40), pdf_crop_bbox=(0, 0, 200, 40),
    )
    assert sum(cell.word_count for cell in result.rows[0]) == 1
