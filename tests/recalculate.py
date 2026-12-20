"""Exercise the workbook in LibreOffice with disposable, uncached scenarios."""

import re, subprocess, tempfile, math
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET


def check():
    cases = {
        "base": ("B4", "100000"),
        "volume": ("B4", "200000"),
        "badmix": ("B15", "0"),
        "zero": ("B4", "0"),
        "fraction": ("B4", "1.5"),
        "penalty": ("B5", "-1"),
        "cap": ("B6", "1.01"),
        "blank": ("B5", ""),
        "loose": ("B6", "0.5"),
    }
    xml = "xl/worksheets/sheet1.xml"
    Path(".cache").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=".cache") as folder:
        work = Path(folder).resolve()
        dest = work / "engine"
        dest.mkdir()
        with ZipFile("reports/scenario.xlsx") as book:
            for label, (cell, x) in cases.items():
                with ZipFile(work / (label + ".xlsx"), "w", 8) as out:
                    for k in book.namelist():
                        v = book.read(k)
                        if k == xml:
                            # A zip edit does not mark dependent cells dirty. Force a full calculation.
                            s = re.sub(
                                r"(<x:f>[^<]+</x:f>)<x:v>[^<]*</x:v>", r"\1", v.decode()
                            )
                            v, n = re.subn(
                                f'(r="{cell}"[^>]*><x:v>)[^<]+', r"\g<1>" + x, s
                            )
                            assert n == 1
                        out.writestr(k, v)
        subprocess.run(
            [
                "soffice",
                "-env:UserInstallation=" + work.as_uri() + "/lo",
                "--headless",
                "--convert-to",
                "xlsx",
                "--outdir",
                dest,
                *work.glob("*.xlsx"),
            ],
            check=True,
        )
        for label in cases:
            with ZipFile(dest / (label + ".xlsx")) as z:
                root = ET.fromstring(z.read(xml))
                vals = {c.get("r"): c.findtext("{*}v") for c in root.findall(".//{*}c")}
                print(label, [vals[k] for k in ["B8", "B12", "F12", "H13"]])
                if label in ("volume", "base", "loose"):
                    assert math.isclose(
                        float(vals["B12"]),
                        3.03697114029 * (2 if label == "volume" else 1),
                    )
                    assert vals["H13"] == ("Within" if label == "loose" else "Above")
                else:
                    assert vals["B8"] == "INVALID" and all(
                        vals[k] == "—" for k in ["F12", "B12", "H13", "B30"]
                    )


if __name__ == "__main__":
    check()
