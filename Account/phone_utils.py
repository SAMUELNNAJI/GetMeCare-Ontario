import re
from django.core.exceptions import ValidationError


PHONE_ERROR = (
    'Enter a valid Canadian phone number (10 digits or +1 followed by 10 digits), '
    'or an international number beginning with +.'
)


def normalize_phone(raw):
    """Validate and normalize a supported phone number."""
    if raw is None:
        raise ValueError(PHONE_ERROR)

    value = str(raw).strip()
    if not re.fullmatch(r'\+?[0-9\s().-]+', value):
        raise ValueError(PHONE_ERROR)

    has_plus = value.startswith('+')
    digits = re.sub(r'\D', '', value)

    if has_plus:
        if digits.startswith('1'):
            if len(digits) != 11:
                raise ValueError(PHONE_ERROR)
            national = digits[1:]
            _validate_canadian_national(national)
            return '+' + digits
        if 8 <= len(digits) <= 15:
            if len(set(digits)) == 1 or digits in ('123456789', '1234567890', '1234567890123'):
                raise ValueError(PHONE_ERROR)
            return '+' + digits
        raise ValueError(PHONE_ERROR)

    if len(digits) == 10:
        _validate_canadian_national(digits)
        return digits
    if len(digits) == 11 and digits.startswith('1'):
        national = digits[1:]
        _validate_canadian_national(national)
        return '+' + digits

    raise ValueError(PHONE_ERROR)


def _validate_canadian_national(national):
    # Canadian/US-style NANP: area code and exchange cannot begin with 0 or 1.
    if national[0] in '01' or national[3] in '01':
        raise ValueError(PHONE_ERROR)
    if len(set(national)) == 1:
        raise ValueError(PHONE_ERROR)


def validate_phone(value):
    if not value:
        return
    try:
        normalize_phone(value)
    except ValueError as exc:
        raise ValidationError(str(exc))
