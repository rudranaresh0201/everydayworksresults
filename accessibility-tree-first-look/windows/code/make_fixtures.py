"""Make the standard app set's input files, identically on every OS.

    python make_fixtures.py <out_dir>

Writes, into <out_dir>:
  sheet-1000x10.ods   the "sheet" state: 1,000 rows x 10 columns of numbers
  editor-lines.txt    the "editor" state: three short lines, pasted into a new document
  Documents/          the "files" state: 15 items (12 files, 3 folders), copied into
                      the habit-test account's Documents folder
  SHA256SUMS          checksums, so the Windows run can prove it used the same files

Standard library only, fixed seed, fixed timestamps: running it twice, or on
another OS, gives byte-identical files.
"""

import hashlib
import random
import sys
import zipfile
from pathlib import Path

ROWS, COLS = 1000, 10
FIXED_TIME = (2026, 1, 1, 0, 0, 0)  # zip entry timestamps, so the .ods is reproducible

MANIFEST = """<?xml version="1.0" encoding="UTF-8"?>
<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.2">
 <manifest:file-entry manifest:full-path="/" manifest:media-type="application/vnd.oasis.opendocument.spreadsheet"/>
 <manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>
</manifest:manifest>
"""

CONTENT_HEAD = """<?xml version="1.0" encoding="UTF-8"?>
<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
 xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"
 xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" office:version="1.2">
<office:body><office:spreadsheet><table:table table:name="Sheet1">
"""
CONTENT_TAIL = "</table:table></office:spreadsheet></office:body></office:document-content>\n"

EDITOR_LINES = "First line of the test document.\nSecond line, a little longer than the first.\nThird and last line.\n"

FOLDERS = ["Invoices", "Photos", "Projects"]
FILES = [f"report-{n:02d}.txt" for n in range(1, 13)]


def write_entry(z: zipfile.ZipFile, name: str, data: str, compress: bool) -> None:
    info = zipfile.ZipInfo(name, date_time=FIXED_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED
    z.writestr(info, data)


def make_sheet(path: Path) -> None:
    rng = random.Random(42)
    rows = []
    for _ in range(ROWS):
        cells = "".join(
            f'<table:table-cell office:value-type="float" office:value="{v}"><text:p>{v}</text:p></table:table-cell>'
            for v in (rng.randint(0, 9999) for _ in range(COLS))
        )
        rows.append(f"<table:table-row>{cells}</table:table-row>\n")
    with zipfile.ZipFile(path, "w") as z:
        # ODF rule: "mimetype" must be the first entry and stored uncompressed.
        write_entry(z, "mimetype", "application/vnd.oasis.opendocument.spreadsheet", compress=False)
        write_entry(z, "META-INF/manifest.xml", MANIFEST, compress=True)
        write_entry(z, "content.xml", CONTENT_HEAD + "".join(rows) + CONTENT_TAIL, compress=True)


def main() -> None:
    out = Path(sys.argv[1])
    docs = out / "Documents"
    docs.mkdir(parents=True, exist_ok=True)

    make_sheet(out / "sheet-1000x10.ods")
    (out / "editor-lines.txt").write_bytes(EDITOR_LINES.encode())
    for name in FOLDERS:
        (docs / name).mkdir(exist_ok=True)
    for i, name in enumerate(FILES, 1):
        (docs / name).write_bytes(f"Test file {i} of {len(FILES)}.\n".encode())

    files = sorted(p for p in out.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    lines = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(out).as_posix()}" for p in files]
    (out / "SHA256SUMS").write_text("\n".join(lines) + "\n")
    print(f"{len(files)} files written to {out}; Documents has {len(FOLDERS) + len(FILES)} items")


if __name__ == "__main__":
    main()
