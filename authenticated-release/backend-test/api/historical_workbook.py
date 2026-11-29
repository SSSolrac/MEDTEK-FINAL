"""Project analytics columns while streaming the same source worksheet XML."""
from xml.etree.ElementTree import iterparse

from openpyxl.utils.cell import coordinate_to_tuple
from openpyxl.worksheet._reader import CELL_TAG, ROW_TAG, WorkSheetParser


def projected_rows(workbook, required):
    """Keep openpyxl's cell decoding without decoding every unused column.

    The read-only worksheet and decoder interfaces below belong to the pinned
    openpyxl dependency. Regression tests compare this projection with its
    original iter_rows reader, including date epochs and cached formula values.
    The full header is retained for schema/duplicate checks. An extra boolean
    on data rows preserves nonblank-row detection when only unused cells exist.
    """
    sheet = workbook.worksheets[0]
    with sheet._get_source() as source:
        decoder = WorkSheetParser(
            source, sheet._shared_strings, data_only=True, epoch=workbook.epoch,
            date_formats=workbook._date_formats,
            timedelta_formats=workbook._timedelta_formats,
        )
        selected = None
        previous = 0
        next_row = 1
        column_numbers = {}
        for _, element in iterparse(source):
            if element.tag != ROW_TAG:
                continue
            index = int(element.get("r", previous + 1))
            previous = index
            if sheet.max_row is not None and index > sheet.max_row:
                break
            decoder.row_counter = index
            decoder.col_counter = 0
            values = {}
            occupied = False
            for cell in element:
                if cell.tag != CELL_TAG:
                    continue
                coordinate = cell.get("r")
                if coordinate:
                    label = coordinate.rstrip("0123456789")
                    column = column_numbers.get(label)
                    if column is None:
                        column = column_numbers[label] = coordinate_to_tuple(coordinate)[1]
                else:
                    column = decoder.col_counter + 1
                decoder.col_counter = column - 1
                if sheet.max_column is None or column <= sheet.max_column:
                    if selected is None or column in selected:
                        value = decoder.parse_cell(cell)["value"]
                        values[column] = value
                        occupied = occupied or value not in (None, "")
                    elif not occupied:
                        # Retain evidence of rows containing only unrelated data.
                        value = decoder.parse_cell(cell)["value"]
                        occupied = value not in (None, "")
                decoder.col_counter = column
            width = sheet.max_column or decoder.col_counter
            row = tuple(values.get(n) for n in range(1, width + 1))
            if selected is None:
                if index != 1:
                    yield ()
                    return
                selected = {i + 1 for i, value in enumerate(row) if value in required}
                yield row
                next_row = 2
            elif index >= next_row:
                yield row + (occupied,) if occupied else row
                next_row = index + 1
            element.clear()
