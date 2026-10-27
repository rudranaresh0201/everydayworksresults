"""PR 4 follow-up fixture: an Excel workbook of the reviewer's size.

    python make_bigsheet.py OUT.xlsx [ROWS] [COLS]     (default 100,000 data rows x 52 columns)

Row 1 is a header (Col01..Col52); every other cell is a deterministic number
(no randomness), so the file can be rebuilt byte for byte. Written by hand as
SpreadsheetML in a zip (no openpyxl needed), streamed so memory stays small.
"""
import sys
import zipfile


def col_name(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def main():
    out = sys.argv[1]
    rows = int(sys.argv[2]) if len(sys.argv) > 2 else 100_000
    cols = int(sys.argv[3]) if len(sys.argv) > 3 else 52
    names = [col_name(c) for c in range(cols)]
    def zinfo(n):
        zi = zipfile.ZipInfo(n, date_time=(2026, 10, 27, 0, 0, 0))
        zi.compress_type = zipfile.ZIP_DEFLATED  # a bare ZipInfo would be stored uncompressed
        return zi
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.writestr(zinfo("[Content_Types].xml"),
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                   '</Types>')
        z.writestr(zinfo("_rels/.rels"),
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                   '</Relationships>')
        z.writestr(zinfo("xl/workbook.xml"),
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                   '<sheets><sheet name="Data" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr(zinfo("xl/_rels/workbook.xml.rels"),
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
                   '</Relationships>')
        with z.open(zinfo("xl/worksheets/sheet1.xml"), "w", force_zip64=True) as f:
            w = lambda s: f.write(s.encode())
            w('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
              f'<dimension ref="A1:{names[-1]}{rows + 1}"/><sheetData>')
            w('<row r="1">' + "".join(f'<c r="{names[c]}1" t="inlineStr"><is><t>Col{c + 1:02d}</t></is></c>' for c in range(cols)) + "</row>")
            buf = []
            for r in range(2, rows + 2):
                # deterministic numbers: row*7 + col*13 mod 10007, two decimals
                cells = "".join(f'<c r="{names[c]}{r}"><v>{((r * 7 + c * 13) % 10007) / 100:.2f}</v></c>' for c in range(cols))
                buf.append(f'<row r="{r}">{cells}</row>')
                if len(buf) == 2000:
                    w("".join(buf))
                    buf = []
            w("".join(buf))
            w("</sheetData></worksheet>")
    print(f"{out}: {rows:,} data rows + header x {cols} columns = {(rows + 1) * cols:,} cells")


if __name__ == "__main__":
    main()
