import base64
import csv
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

from scripts import import_brand_workbook as importer


def identity(number):
    gid = f"gid://dovetale-api/Agency/{number}"
    token = base64.b64encode(gid.encode()).decode()
    return gid, token, "https://collabs.shopify.com/application/" + token


def make_workbook(path, rows):
    workbook = ET.Element(importer.S + "workbook")
    sheets = ET.SubElement(workbook, importer.S + "sheets")
    ET.SubElement(sheets, importer.S + "sheet", {importer.R + "id": "rId1"})
    sheet = ET.Element(importer.S + "worksheet")
    data = ET.SubElement(sheet, importer.S + "sheetData")
    header = ["AgentId", "StoreName", "GID", "GID_Base64", "CollabsApplicationLink"]
    for i, values in enumerate([header, *rows], 1):
        row = ET.SubElement(data, importer.S + "row", r=str(i))
        for col, value in zip("ABCDE", values):
            if value:
                cell = ET.SubElement(row, importer.S + "c", r=col + str(i), t="inlineStr")
                ET.SubElement(ET.SubElement(cell, importer.S + "is"), importer.S + "t").text = value
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("xl/workbook.xml", ET.tostring(workbook))
        archive.writestr("xl/_rels/workbook.xml.rels",
                         '<Relationships><Relationship Id="rId1" Target="worksheets/sheet7.xml"/></Relationships>')
        archive.writestr("xl/worksheets/sheet7.xml", ET.tostring(sheet))


class ImportBrandWorkbookTests(unittest.TestCase):
    def test_crossed_ids_link_only_duplicates_and_unknown_names(self):
        gid1, token1, url1 = identity(1)
        gid2, token2, url2 = identity(2)
        _, _, url3 = identity(3)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "brands.xlsx")
            output = Path(directory, "catalog.csv")
            make_workbook(path, [
                ["1", "Một", gid1, token1, url2],
                ["2", "Hai", gid2, token2, url1],
                ["", "", "", "", url1],
                ["", "", "", "", url3],
                ["", "", "", "", url2 + "?source=two"],
                ["", "", "", "", "http://example.org/"],
                [],
            ])
            records, summary = importer.read_catalog(path)
            self.assertEqual([r[0] for r in records], ["Hai", "Một", "Collabs Agency 3 (unverified)", "Hai"])
            self.assertEqual(summary["duplicate_url_rows"], 1)
            self.assertEqual(summary["url_gid_mismatch_rows"], 2)
            self.assertEqual(summary["names_recovered_by_gid"], 3)
            self.assertEqual(summary["missing_or_invalid_url_rows"], 1)
            self.assertEqual(summary["blank_rows"], 1)
            importer.save_catalog(output, records)
            with output.open(encoding="utf-8", newline="") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(rows[1]["brand_name"], "Một")
            self.assertEqual(len({r["external_id"] for r in rows}), 4)
            output.unlink()
            with patch("sys.argv", ["script", str(path), "--output", str(output), "--dry-run"]), \
                    patch("sys.stdout", new_callable=io.StringIO):
                importer.main()
            self.assertFalse(output.exists())

    def test_conflicting_names_do_not_silently_win(self):
        gid, token, url = identity(1)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "brands.xlsx")
            make_workbook(path, [
                ["1", "A", gid, token, url], ["1", "B", gid, token, url],
                ["9", "Wrong ID", gid, token, url],
            ])
            rows, stats = importer.read_catalog(path)
            self.assertEqual(rows[0][0], "Collabs Agency 1 (unverified)")
            self.assertEqual(stats["conflicting_names"], 1)
            self.assertEqual(stats["invalid_identity_rows"], 1)
