from services.extraction.column_table import read_table


def block(text, x, y, width=120, height=30):
    return {"text": text, "bbox": [x, y, x + width, y + height], "confidence": 0.95}


def read(*blocks):
    return {field: pair[1].text for field, pair in read_table(list(blocks)).items()}


def test_values_shifted_down_by_a_row_keep_their_own_labels():
    labels = [block("Mfg. Date/", 100, 100), block("Use Before:", 100, 130), block("M.R.P..", 100, 160)]
    values = [block(text, 300, y) for text, y in (("04/2031", 162), ("04/2034", 192), ("72.00", 222), ("1.20", 252))]
    assert read(*labels, *values) == {"MANUFACTURING_DATE": "04/2031", "EXPIRY_DATE": "04/2034", "MRP": "72.00"}


def test_values_shifted_up_and_read_twice():
    labels = [block("DATE OF PACKAGING:", 40, 400, 300, 60), block("DATE OF EXPIRY:", 40, 490, 300, 60)]
    values = [block("03/05/31", 500, 260, 160, 60), block("02/05/32", 500, 340, 160, 60)]
    assert read(*labels, *values, *values) == {"MANUFACTURING_DATE": "03/05/31", "EXPIRY_DATE": "02/05/32"}


def test_a_value_outside_the_value_column_is_not_part_of_the_table():
    labels = [block("Net Weight:", 100, 70, 200, 60), block("MFD.:", 100, 200, 100, 60),
              block("MRP ():", 100, 270, 100, 60)]
    values = [block("250g", 420, 74), block("01/07/31", 300, 185), block("85.00", 298, 220)]
    assert read(*labels, *values) == {"MANUFACTURING_DATE": "01/07/31", "MRP": "85.00"}


def test_nothing_is_returned_when_unsure():
    # One label only, a tie between two shifts, and an expiry earlier than manufacture.
    assert read(block("MRP", 100, 100), block("72.00", 300, 100)) == {}
    assert read(block("Mfg Date", 100, 100), block("Use By", 100, 140),
                block("01/2031", 300, 60), block("02/2031", 300, 100), block("03/2031", 300, 140)) == {}
    assert read(block("Mfg Date", 100, 100), block("Use By", 100, 140),
                block("05/2031", 300, 100), block("05/2030", 300, 140)) == {}
    # Decimal figures are not dates.
    assert read(block("Mfg Date", 100, 100), block("Use By", 100, 140),
                block("2.06", 300, 100), block("5.31", 300, 140)) == {}
    # Text in a sentence is not a label.
    assert read(block("see MRP and use by date below", 100, 100), block("Use By", 100, 140),
                block("05/2031", 300, 140)) == {}


def test_a_weak_recovered_date_in_a_table_stays_with_the_officer():
    from services.extraction.extractor import DeclarationExtractor
    weak = {"confidence": 0.6, "is_dot_matrix_recovery": True, "variant_agreement": 1}
    blocks = [block("Mfg Date", 100, 100), block("Use By", 100, 140),
              {**block("04/2031", 300, 100), **weak}, {**block("04/2033", 300, 140), **weak}]
    found = {d.field_name: d for d in DeclarationExtractor().extract(blocks)}
    for field in ("MANUFACTURING_DATE", "EXPIRY_DATE"):
        assert found[field].extraction_status != "FOUND" or found[field].selection_reason != "label_and_value_columns"


def test_a_price_the_table_cannot_see_is_not_replaced_by_the_unit_price():
    from services.extraction.extractor import DeclarationExtractor

    def mrp(price, shift):
        blocks = [block("Mfg. Date", 100, 100), block("Use By", 100, 140), block("USP", 100, 180),
                  block("M.R.P.", 100, 220), block("01/06/31", 420, 100 + shift), block("09/e?", 420, 140 + shift),
                  block("1.50", 420, 180 + shift), block(price, 420, 220 + shift)]
        found = {d.field_name: d for d in DeclarationExtractor().extract(blocks)}["MRP"]
        return float(found.normalized_value)

    for price in ("150/-", "150"):  # "150" alone is in a form the table does not read
        assert mrp(price, -25) == 150
