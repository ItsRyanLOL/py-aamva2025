"""Unit tests for DoD CAC PDF417 decoding.

Every CAC payload in this file is synthetic: the names, identifiers and
dates are made up and do not come from any real card.
"""

import datetime
import unittest

import aamva2025
from aamva2025 import (
    AAMVA2025,
    CACReadError,
    ReadError,
    decode_cac_barcode,
    is_cac_barcode,
)

B32 = "0123456789ABCDEFGHIJKLMNOPQRSTUV"
EPOCH = datetime.date(1000, 1, 1)
SCANNER_END = "$" + "$" + "\r"


def b32(number, width):
    out = ""
    for _ in range(width):
        out = B32[number % 32] + out
        number //= 32
    assert number == 0
    return out


def b32_date(value, width=4):
    return b32((value - EPOCH).days, width)


def pad(text, width):
    assert len(text) <= width
    return text.ljust(width)


PDI = 123456789
EDIPI = 1234509876
DOB = datetime.date(1990, 5, 17)
ISSUED = datetime.date(2024, 3, 1)
EXPIRES = datetime.date(2028, 3, 1)


def make_v1(first="JANE", last="DOE", dob=None, category="A", branch="A",
            pay_plan="ME", grade="05"):
    dob = b32_date(DOB) if dob is None else dob
    return (
        "1" + b32(PDI, 6) + "S" + b32(EDIPI, 7)
        + pad(first, 20) + pad(last, 26)
        + dob + category + branch + "01"
        + pad("SGT", 6) + pay_plan + grade
        + b32_date(ISSUED) + b32_date(EXPIRES) + "7"
    )


def make_vn(middle="Q", **kwargs):
    return "N" + make_v1(**kwargs)[1:] + middle


def make_vm(first="JOHN", middle="A", last="SAMPLE", dob=None,
            issued=None, expires=None, category="A", branch="C",
            pay_plan="ME", grade=None):
    dob = b32_date(DOB) if dob is None else dob
    issued = b32_date(ISSUED) if issued is None else issued
    expires = b32_date(EXPIRES) if expires is None else expires
    return (
        "M" + b32(PDI, 6) + "S" + b32(EDIPI, 7) + "0"
        + pad(first, 20) + middle + pad(last, 26)
        + dob + pad("US", 3) + category + branch + "00"
        + pad("PO3", 6) + pay_plan + (pad("4", 2) if grade is None else grade) + "0"
        + issued + expires + "AB12CD"
    )


class CACTestMixin:
    def assert_common(self, data):
        self.assertEqual(data["card_type"], "CAC")
        self.assertEqual(data["dob"], DOB)
        self.assertEqual(data["issued"], ISSUED)
        self.assertEqual(data["expiry"], EXPIRES)
        self.assertEqual(data["expires"], EXPIRES)
        self.assertEqual(data["edipi"], EDIPI)
        self.assertEqual(data["pdi"], PDI)
        self.assertIsInstance(data["dob"], datetime.date)


class Version1Tests(CACTestMixin, unittest.TestCase):
    def test_length(self):
        self.assertEqual(len(make_v1()), 88)

    def test_decode(self):
        data = decode_cac_barcode(make_v1())
        self.assert_common(data)
        self.assertEqual(data["barcode_version"], "1")
        self.assertEqual(data["first"], "JANE")
        self.assertEqual(data["middle"], "")
        self.assertEqual(data["last"], "DOE")
        self.assertEqual(data["rank"], "SGT")
        self.assertEqual(data["pay_plan"], "ME")
        self.assertEqual(data["pay_grade"], "E5")
        self.assertEqual(data["category_code"], "A")
        self.assertEqual(data["branch_code"], "A")
        self.assertEqual(data["branch"], "USA")
        self.assertEqual(data["entitlement_code"], "01")
        self.assertEqual(data["card_instance"], "7")

    def test_through_decode_barcode(self):
        data = AAMVA2025().decode_barcode(make_v1() + SCANNER_END)
        self.assertEqual(data["first"], "JANE")
        self.assertEqual(data["last"], "DOE")


class VersionNTests(CACTestMixin, unittest.TestCase):
    def test_length(self):
        self.assertEqual(len(make_vn()), 89)

    def test_decode_middle_initial_at_end(self):
        data = decode_cac_barcode(make_vn())
        self.assert_common(data)
        self.assertEqual(data["barcode_version"], "N")
        self.assertEqual(data["first"], "JANE")
        self.assertEqual(data["middle"], "Q")
        self.assertEqual(data["last"], "DOE")

    def test_blank_middle_initial(self):
        data = AAMVA2025().decode(make_vn(middle=" ") + "\r\n")
        self.assertEqual(data["middle"], "")
        self.assertEqual(data["first"], "JANE")


class VersionMTests(CACTestMixin, unittest.TestCase):
    def test_length(self):
        self.assertEqual(len(make_vm()), 99)

    def test_decode(self):
        data = decode_cac_barcode(make_vm())
        self.assert_common(data)
        self.assertEqual(data["barcode_version"], "M")
        self.assertEqual(data["first"], "JOHN")
        self.assertEqual(data["middle"], "A")
        self.assertEqual(data["last"], "SAMPLE")
        self.assertEqual(data["country_code"], "US")
        self.assertEqual(data["category_code"], "A")
        self.assertEqual(data["branch_code"], "C")
        self.assertEqual(data["branch"], "USCG")
        self.assertEqual(data["entitlement_code"], "00")
        self.assertEqual(data["rank"], "PO3")
        self.assertEqual(data["pay_plan"], "ME")
        self.assertEqual(data["pay_grade"], "E4")
        self.assertEqual(data["person_type"], "0")
        self.assertEqual(data["card_instance"], "AB12CD")

    def test_scanner_terminators(self):
        raw = make_vm()
        for suffix in ("", "\r", "\n", "\r\n", "$" + "$", SCANNER_END,
                       "$" + "$" + "\r\n"):
            data = AAMVA2025().decode_barcode(raw + suffix)
            self.assertEqual(data["first"], "JOHN", repr(suffix))
            self.assertEqual(data["middle"], "A", repr(suffix))
            self.assertEqual(data["last"], "SAMPLE", repr(suffix))
            self.assertEqual(data["dob"], DOB, repr(suffix))

    def test_decode_entry_point(self):
        data = AAMVA2025().decode(make_vm() + SCANNER_END)
        self.assertEqual(data["last"], "SAMPLE")
        data = AAMVA2025(make_vm()).decode()
        self.assertEqual(data["first"], "JOHN")

    def test_hyphenated_name(self):
        data = decode_cac_barcode(make_vm(first="MARY-ANN", last="O'NEIL"))
        self.assertEqual(data["first"], "MARY-ANN")
        self.assertEqual(data["last"], "O'NEIL")

    def test_blank_optional_dates(self):
        data = decode_cac_barcode(make_vm(issued="    ", expires="    "))
        self.assertIsNone(data["issued"])
        self.assertIsNone(data["expiry"])
        self.assertEqual(data["dob"], DOB)

    def test_invalid_base32_dob(self):
        bad = make_vm(dob="WXYZ")
        with self.assertRaises(CACReadError):
            decode_cac_barcode(bad)
        with self.assertRaises(ReadError):
            AAMVA2025().decode_barcode(bad)
        with self.assertRaises(ReadError):
            AAMVA2025().decode(bad)

    def test_invalid_base32_edipi(self):
        raw = make_vm()
        bad = raw[:8] + "!!!!!!!" + raw[15:]
        with self.assertRaises(CACReadError):
            decode_cac_barcode(bad)


class BranchAndPayGradeTests(unittest.TestCase):
    """Branch names and pay grade formatting, all synthetic cards."""

    BRANCHES = {
        "A": "USA", "C": "USCG", "D": "DoD", "F": "USAF", "H": "USPHS",
        "M": "USMC", "N": "USN", "O": "NOAA", "S": "USSF",
        "1": "Foreign Army", "2": "Foreign Navy", "3": "Foreign Marine Corps",
        "4": "Foreign Air Force", "X": "Other",
    }

    def test_branch_names_all_versions(self):
        for code, name in self.BRANCHES.items():
            for raw in (make_v1(branch=code), make_vn(branch=code), make_vm(branch=code)):
                data = decode_cac_barcode(raw)
                self.assertEqual(data["branch_code"], code, raw[0])
                self.assertEqual(data["branch"], name, raw[0])

    def test_unknown_branch_falls_back_to_code(self):
        data = decode_cac_barcode(make_vm(branch="Z"))
        self.assertEqual(data["branch_code"], "Z")
        self.assertEqual(data["branch"], "Z")

    def test_military_pay_grades(self):
        cases = (("ME", "04", "E4"), ("ME", "4 ", "E4"), ("MO", "03", "O3"),
                 ("MW", "2 ", "W2"), ("ME", "10", "E10"))
        for plan, grade, expected in cases:
            for raw in (make_v1(pay_plan=plan, grade=grade),
                        make_vn(pay_plan=plan, grade=grade),
                        make_vm(pay_plan=plan, grade=grade)):
                data = decode_cac_barcode(raw)
                self.assertEqual(data["pay_plan"], plan)
                self.assertEqual(data["pay_grade"], expected, (raw[0], plan, grade))

    def test_civilian_pay_grade(self):
        for raw in (make_v1(pay_plan="GS", grade="12"), make_vm(pay_plan="GS", grade="12")):
            data = decode_cac_barcode(raw)
            self.assertEqual(data["pay_plan"], "GS")
            self.assertEqual(data["pay_grade"], "GS-12")

    def test_blank_pay_grade(self):
        data = decode_cac_barcode(make_vm(pay_plan="  ", grade="  "))
        self.assertEqual(data["pay_grade"], "")

    def test_version_m_category_is_one_character(self):
        for category in ("A", "R", "C", "V"):
            data = decode_cac_barcode(make_vm(category=category, branch="N"))
            self.assertEqual(data["category_code"], category)
            self.assertEqual(data["branch_code"], "N")
            self.assertEqual(data["branch"], "USN")
            self.assertEqual(data["country_code"], "US")


class DetectionTests(unittest.TestCase):
    def test_detects_cac_versions(self):
        for raw in (make_v1(), make_vn(), make_vm()):
            self.assertTrue(is_cac_barcode(raw))
            self.assertTrue(is_cac_barcode(raw + SCANNER_END))

    def test_rejects_wrong_length(self):
        self.assertFalse(is_cac_barcode(make_vm()[:-1]))
        self.assertFalse(is_cac_barcode(make_v1() + "X"))
        self.assertFalse(is_cac_barcode(""))
        self.assertFalse(is_cac_barcode(None))

    def test_does_not_match_aamva(self):
        import test as aamva_tests
        samples = [
            value for name, value in vars(aamva_tests.PDF417).items()
            if not name.startswith("_") and isinstance(value, str)
        ]
        self.assertGreater(len(samples), 5)
        for raw in samples:
            self.assertFalse(is_cac_barcode(raw), repr(raw[:10]))
        # Samples the existing AAMVA decoder supports still decode as before.
        for raw in (aamva_tests.PDF417.va, aamva_tests.PDF417.ga,
                    aamva_tests.PDF417.indiana, aamva_tests.PDF417.wa):
            data = AAMVA2025().decode_barcode(raw)
            self.assertNotEqual(data.get("card_type"), "CAC")
            self.assertIn("first", data)
        for raw in (aamva_tests.Magstripe.tx, aamva_tests.Magstripe.fl):
            self.assertFalse(is_cac_barcode(raw))

    def test_module_exports(self):
        self.assertTrue(hasattr(aamva2025, "decode_cac_barcode"))


if __name__ == "__main__":
    unittest.main()
