"""Form reading and the three kinds of service error."""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Callable, Iterable, Mapping


class ValidationError(Exception):
    """One or more fields are invalid; `errors` maps field name -> message."""

    def __init__(self, errors: Mapping[str, str]):
        self.errors = dict(errors)
        super().__init__("; ".join(f"{k}: {v}" for k, v in self.errors.items()))


class RuleViolation(Exception):
    """A business rule forbids the action, e.g. deleting a category that holds products."""


class NotFound(Exception):
    """The requested record does not exist."""


EMAIL_PATTERN = r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}"


class FormReader:
    """Reads submitted strings into typed values and collects field errors."""

    def __init__(self, data: Mapping[str, str]):
        self.data = data
        self.errors: dict[str, str] = {}

    def _raw(self, name: str) -> str:
        return (self.data.get(name) or "").strip()

    def text(self, name: str, label: str, *, required: bool = False, max_len: int = 120,
             pattern: str | None = None, pattern_message: str | None = None) -> str | None:
        value = self._raw(name)
        if not value:
            if required:
                self.errors[name] = f"{label} is required."
            return None
        if len(value) > max_len:
            self.errors[name] = f"{label} must be at most {max_len} characters."
            return None
        if pattern and not re.fullmatch(pattern, value):
            self.errors[name] = pattern_message or f"{label} has an invalid format."
            return None
        return value

    def money_kurus(self, name: str, label: str) -> int | None:
        """A price above zero with at most two decimals, returned in kuruş."""
        value = self._raw(name).replace(",", ".")
        if not value:
            self.errors[name] = f"{label} is required."
            return None
        try:
            amount = Decimal(value)
        except InvalidOperation:
            amount = None
        if amount is None or not amount.is_finite():
            self.errors[name] = f"{label} must be a number."
            return None
        if amount <= 0:
            self.errors[name] = f"{label} must be above zero."
            return None
        if amount.as_tuple().exponent < -2:
            self.errors[name] = f"{label} can have at most two decimals."
            return None
        # SQLite stores prices as signed 64-bit integers in kurus.
        if amount > Decimal("92233720368547758.07"):
            self.errors[name] = f"{label} exceeds the supported price range."
            return None
        return int(amount * 100)

    def quantity(self, name: str, label: str, *, minimum: float = 0) -> float | None:
        value = self._raw(name).replace(",", ".")
        if not value:
            self.errors[name] = f"{label} is required."
            return None
        try:
            amount = Decimal(value)
        except InvalidOperation:
            amount = None
        if amount is None or not amount.is_finite():
            self.errors[name] = f"{label} must be a number."
            return None
        if amount < minimum:
            self.errors[name] = f"{label} must be {minimum:g} or more."
            return None
        return float(amount)

    def positive_quantity(self, name: str, label: str, *, whole: bool = False) -> float | None:
        """A quantity above zero with at most three decimals. Pieces are counted whole."""
        value = self.quantity(name, label)
        if value is None:
            return None
        if value <= 0:
            self.errors[name] = f"{label} must be above zero."
        elif value > 1_000_000:
            self.errors[name] = f"{label} must be at most 1,000,000."
        elif whole and value != int(value):
            self.errors[name] = f"{label} must be a whole number of pieces."
        elif round(value, 3) != value:
            self.errors[name] = f"{label} can have at most three decimals."
        else:
            return value
        return None

    def iso_date(self, name: str, label: str, *, required: bool = True) -> str | None:
        """A calendar date as the browser's date field sends it: YYYY-MM-DD."""
        value = self._raw(name)
        if not value:
            if required:
                self.errors[name] = f"{label} is required."
            return None
        try:
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
                raise ValueError
            return date.fromisoformat(value).isoformat()
        except ValueError:
            self.errors[name] = f"{label} must be a valid date."
            return None

    def whole_number(self, name: str, label: str, *, minimum: int) -> int | None:
        value = self._raw(name)
        if not value:
            self.errors[name] = f"{label} is required."
            return None
        if not re.fullmatch(r"-?\d+", value):
            self.errors[name] = f"{label} must be a whole number."
            return None
        number = int(value)
        if number < minimum:
            self.errors[name] = (f"{label} must be above zero." if minimum == 1
                                 else f"{label} must be {minimum} or more.")
            return None
        return number

    def choice(self, name: str, label: str, allowed: Iterable[str]) -> str | None:
        value = self._raw(name)
        allowed = list(allowed)
        if value not in allowed:
            self.errors[name] = f"Choose a {label.lower()}: {', '.join(allowed)}."
            return None
        return value

    def flag(self, name: str) -> bool:
        return self._raw(name) in {"1", "on", "true", "yes"}

    def reference(self, name: str, label: str, exists: Callable[[int], bool], *,
                  required: bool = True) -> int | None:
        value = self._raw(name)
        if not value:
            if required:
                self.errors[name] = f"Choose a {label.lower()}."
            return None
        if not value.isdigit() or not exists(int(value)):
            self.errors[name] = f"The chosen {label.lower()} does not exist."
            return None
        return int(value)

    def add(self, name: str, message: str) -> None:
        self.errors.setdefault(name, message)

    def raise_if_errors(self) -> None:
        if self.errors:
            raise ValidationError(self.errors)
