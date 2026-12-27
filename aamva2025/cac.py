# cac.py
#
# DoD Common Access Card (CAC) PDF417 barcode decoding.
#
# Field layouts for barcode versions "1" (88 characters) and "N" (89
# characters) follow the DoD ID Card Bar Code Software Development Kit,
# Volume I, Data Formats and Content, v7.5.0 (September 2012), Tables 3
# and 4.  Barcode version "M" (99 characters) is a newer layout; the
# country, personnel category, branch, rank and pay plan / grade fields
# use the same codes as versions "1" and "N" (Appendix C).

import datetime

CAC_CARD = "CAC"

# DoD barcodes compress numbers with "base 32 hex": digits 0-9 then A-V.
CAC_BASE32_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUV"

# Dates are stored as the number of days since 1 January 1000.
CAC_DATE_EPOCH = datetime.date(1000, 1, 1)

# Barcode version -> expected payload length (characters).
CAC_PDF417_LENGTHS = {"1": 88, "N": 89, "M": 99}

# Characters a barcode scanner may append after the payload.
CAC_TERMINATORS = chr(36) + chr(13) + chr(10) + chr(9) + chr(0)


class CACReadError(ValueError):
    """Raised when data looks like a CAC barcode but cannot be decoded."""


def _strip_terminators(data):
    if isinstance(data, bytes):
        data = data.decode("latin-1")
    if not isinstance(data, str):
        raise CACReadError("CAC barcode data must be a string")
    # Only the end is trimmed: every CAC field is fixed width and
    # space-padded, so leading spaces are never scanner noise, and the
    # payload itself may end in a space (a blank Version N middle initial).
    return data.rstrip(CAC_TERMINATORS)


def _looks_like_aamva(data):
    # AAMVA PDF417 barcodes carry the compliance indicator "@" followed by
    # LF, RS, CR and the "ANSI " (or "AAMVA") file type.
    head = data[:64]
    return "@" in head or "ANSI " in head or "AAMVA" in head


def is_cac_barcode(data):
    """
    Return True if *data* looks like a DoD CAC PDF417 barcode.

    Detection uses the barcode version character together with the exact
    payload length (after removing scanner terminators such as "$$\r"),
    and never matches an AAMVA driver's license / ID barcode.
    """
    try:
        payload = _strip_terminators(data)
    except CACReadError:
        return False
    if not payload or _looks_like_aamva(payload):
        return False
    return CAC_PDF417_LENGTHS.get(payload[0]) == len(payload)


def _base32_to_int(value, field):
    value = value.strip().upper()
    if not value:
        raise CACReadError("Empty CAC %s field" % field)
    result = 0
    for char in value:
        digit = CAC_BASE32_ALPHABET.find(char)
        if digit < 0:
            raise CACReadError(
                "Invalid base 32 character %r in CAC %s field" % (char, field)
            )
        result = result * 32 + digit
    return result


def _base32_to_date(value, field):
    value = value.strip()
    if not value:
        return None
    days = _base32_to_int(value, field)
    try:
        return CAC_DATE_EPOCH + datetime.timedelta(days=days)
    except OverflowError:
        raise CACReadError("CAC %s field is out of range" % field)


# DoD Bar Code SDK Appendix C, Table 26: branch of service codes.
CAC_BRANCH_NAMES = {
    "A": "USA",
    "C": "USCG",
    "D": "DoD",
    "F": "USAF",
    "H": "USPHS",
    "M": "USMC",
    "N": "USN",
    "O": "NOAA",
    "S": "USSF",
    "1": "Foreign Army",
    "2": "Foreign Navy",
    "3": "Foreign Marine Corps",
    "4": "Foreign Air Force",
    "X": "Other",
}

# Military pay plans: enlisted, officer and warrant officer.
CAC_MILITARY_PAY_PLANS = ("ME", "MO", "MW")


def branch_name(branch_code):
    """Human-readable branch for a DoD branch code (the code itself if unknown)."""
    code = (branch_code or "").strip().upper()
    return CAC_BRANCH_NAMES.get(code, code)


def format_pay_grade(pay_plan, grade):
    """
    Combine a pay plan and grade into a readable pay grade.

    Military plans give "E4", "O3", "W2"; other plans give "GS-12".
    Without a pay plan the raw grade is returned.
    """
    plan = (pay_plan or "").strip().upper()
    grade = (grade or "").strip().upper()
    if plan in CAC_MILITARY_PAY_PLANS and grade:
        return plan[1] + (grade.lstrip("0") or grade)
    if plan and grade:
        return "%s-%s" % (plan, grade)
    return grade


def _text(value):
    return value.strip()


def decode_cac_barcode(data):
    """
    Decode a DoD CAC PDF417 barcode (versions "1", "N" and "M").

    Returns a dictionary using the same core keys as the AAMVA decoders
    ("first", "middle", "last", "dob", "issued", "expiry", "card_type"),
    plus CAC-specific fields.  Dates are datetime.date objects.
    Trailing scanner terminators ("$$\r", "\r", "\n") are ignored.
    """
    payload = _strip_terminators(data)
    if not payload:
        raise CACReadError("Empty CAC barcode")
    if _looks_like_aamva(payload):
        raise CACReadError("Data is an AAMVA barcode, not a CAC barcode")

    version = payload[0]
    expected = CAC_PDF417_LENGTHS.get(version)
    if expected is None:
        raise CACReadError("Unsupported CAC barcode version %r" % version)
    if len(payload) != expected:
        raise CACReadError(
            "CAC barcode version %r should be %d characters, got %d"
            % (version, expected, len(payload))
        )

    if version == "M":
        return _decode_cac_m(payload)
    return _decode_cac_1_or_n(payload)


def _decode_cac_1_or_n(d):
    """Versions "1" (88 chars) and "N" (89 chars, adds middle initial)."""
    version = d[0]
    middle = _text(d[88:89]) if version == "N" else ""
    expiry = _base32_to_date(d[83:87], "expiration date")
    return {
        "first": _text(d[15:35]),
        "middle": middle,
        "last": _text(d[35:61]),
        "dob": _base32_to_date(d[61:65], "date of birth"),
        "issued": _base32_to_date(d[79:83], "issue date"),
        "expiry": expiry,
        "expires": expiry,
        "card_type": CAC_CARD,
        "barcode_version": version,
        "pdi": _base32_to_int(d[1:7], "person designator identifier"),
        "designator_type": d[7:8],
        "edipi": _base32_to_int(d[8:15], "EDIPI"),
        "category_code": _text(d[65:66]).upper(),
        "branch_code": _text(d[66:67]).upper(),
        "branch": branch_name(d[66:67]),
        "entitlement_code": _text(d[67:69]),
        "rank": _text(d[69:75]),
        "pay_plan": _text(d[75:77]).upper(),
        "pay_grade": format_pay_grade(d[75:77], d[77:79]),
        "card_instance": _text(d[87:88]),
    }


def _decode_cac_m(d):
    """
    Version "M" (99 chars).

    Compared with versions "1"/"N" the middle initial moves between the
    first and last name, one extra character follows the EDIPI, the
    branch / personnel category fields are wider, and the card instance
    identifier is longer::

        [0:1]    barcode version "M"        [63:67]  date of birth
        [1:7]    PDI (base 32)              [67:70]  country code
        [7:8]    person designator type     [70:71]  personnel category code
        [8:15]   EDIPI (base 32)            [71:72]  branch of service code
        [15:16]  additional identifier      [72:74]  entitlement condition
        [16:36]  first name                 [74:80]  rank
        [36:37]  middle initial             [80:82]  pay plan code
        [37:63]  last name                  [82:84]  pay plan grade code
                                            [84:85]  additional code
                                            [85:89]  card issue date
                                            [89:93]  card expiration date
                                            [93:99]  card instance identifier

    The personnel category and branch codes are the same one-character
    codes used by versions "1" and "N".
    """
    expiry = _base32_to_date(d[89:93], "expiration date")
    branch_code = _text(d[71:72]).upper()
    pay_plan = _text(d[80:82]).upper()
    return {
        "first": _text(d[16:36]),
        "middle": _text(d[36:37]),
        "last": _text(d[37:63]),
        "dob": _base32_to_date(d[63:67], "date of birth"),
        "issued": _base32_to_date(d[85:89], "issue date"),
        "expiry": expiry,
        "expires": expiry,
        "card_type": CAC_CARD,
        "barcode_version": "M",
        "pdi": _base32_to_int(d[1:7], "person designator identifier"),
        "designator_type": d[7:8],
        "edipi": _base32_to_int(d[8:15], "EDIPI"),
        "person_type": _text(d[15:16]),
        "country_code": _text(d[67:70]).upper(),
        "category_code": _text(d[70:71]).upper(),
        "branch_code": branch_code,
        "branch": branch_name(branch_code),
        "entitlement_code": _text(d[72:74]),
        "rank": _text(d[74:80]),
        "pay_plan": pay_plan,
        "pay_grade": format_pay_grade(pay_plan, d[82:84]),
        "card_instance": _text(d[93:99]),
    }
