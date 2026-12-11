"""
validation.py - Input checking functions.

Each function takes raw text (what the user typed, or a cell from a CSV file),
checks it, and returns a cleaned value of the right data type.
If the input is wrong, it raises ValueError with a message that tells the
user exactly what is wrong. The caller catches the error and asks again.
"""

import re
from datetime import datetime, date

from ersms import config

# Date formats we accept from users and CSV files (all stored as YYYY-MM-DD)
ACCEPTED_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y")

NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z .']*$")
EMAIL_PATTERN = re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")


def validate_name(text):
    """Person name: 2-50 characters, letters, spaces, dot and apostrophe."""
    name = " ".join(str(text).split())          # remove extra spaces
    if len(name) < 2 or len(name) > 50:
        raise ValueError("Name must be 2 to 50 characters long.")
    if not NAME_PATTERN.match(name):
        raise ValueError("Name may contain only letters, spaces, '.' and \"'\".")
    return name.title()


def validate_phone(text):
    """Indian mobile number. Accepts '+91 98300 12345', '09830012345', etc.
    Returns the plain 10-digit number."""
    digits = re.sub(r"[\s\-()]", "", str(text))  # drop spaces, dashes, brackets
    if digits.startswith("+91"):
        digits = digits[3:]
    elif digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    if not digits.isdigit():
        raise ValueError("Phone number must contain only digits.")
    if len(digits) != 10:
        raise ValueError(f"Phone number must have 10 digits (got {len(digits)}).")
    if digits[0] not in "6789":
        raise ValueError("Indian mobile numbers start with 6, 7, 8 or 9.")
    return digits


def validate_email(text):
    """E-mail is optional: empty input returns None."""
    email = str(text).strip().lower()
    if email == "":
        return None
    if not EMAIL_PATTERN.match(email):
        raise ValueError("E-mail address is not valid (example: name@mail.com).")
    return email


def validate_choice(text, options, aliases=None):
    """Match text to one of the allowed options, ignoring upper/lower case.
    The user may also type the option number (1, 2, 3 ...)."""
    value = " ".join(str(text).split()).lower()
    if value.isdigit() and 1 <= int(value) <= len(options):
        return options[int(value) - 1]
    for option in options:
        if option.lower() == value:
            return option
    if aliases and value in aliases:
        return aliases[value]
    raise ValueError("Choose one of: " + ", ".join(options))


def validate_device_type(text):
    """Device type, including common spellings such as 'TV' or 'phone'."""
    return validate_choice(text, config.DEVICE_TYPES, config.DEVICE_ALIASES)


def validate_number(text, low, high, field="Value"):
    """Real number in the closed range [low, high]."""
    try:
        number = float(str(text).strip())
    except ValueError:
        raise ValueError(f"{field} must be a number.") from None
    if number != number:                       # NaN is not equal to itself
        raise ValueError(f"{field} must be a number.")
    if number < low or number > high:
        raise ValueError(f"{field} must be between {low:g} and {high:g}.")
    return number


def validate_int(text, low, high, field="Value"):
    """Whole number in the closed range [low, high]."""
    raw = str(text).strip()
    if not re.fullmatch(r"[+-]?\d+", raw):
        raise ValueError(f"{field} must be a whole number.")
    number = int(raw)
    if number < low or number > high:
        raise ValueError(f"{field} must be between {low} and {high}.")
    return number


def validate_text(text, min_len, max_len, field="Text"):
    """Free text such as a fault description."""
    value = " ".join(str(text).split())
    if len(value) < min_len:
        raise ValueError(f"{field} must have at least {min_len} characters.")
    if len(value) > max_len:
        raise ValueError(f"{field} must have at most {max_len} characters.")
    return value


def parse_date(text):
    """Convert a date written in any accepted format to a date object."""
    raw = str(text).strip()
    for fmt in ACCEPTED_DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue                              # try the next format
    raise ValueError("Date must look like 2026-12-11 or 11/12/2026.")


def validate_date(text, allow_future=False, today=None):
    """Date as YYYY-MM-DD text. Future dates are refused unless allowed."""
    today = today or date.today()
    day = parse_date(text)
    if not allow_future and day > today:
        raise ValueError("Date cannot be in the future.")
    return day.strftime(config.DATE_FORMAT)


def validate_yes_no(text):
    """y / yes / n / no -> True / False."""
    value = str(text).strip().lower()
    if value in ("y", "yes", "1", "true"):
        return True
    if value in ("n", "no", "0", "false", ""):
        return False
    raise ValueError("Please answer y or n.")
