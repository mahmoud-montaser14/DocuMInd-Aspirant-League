"""Pydantic invoice schema for Problem 5.

A missing value a user can see is safe; an invented value a user trusts
is dangerous — so every field is Optional, and `missing_fields` records
what was not found, with a reason.
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class LineItem(BaseModel):
    description: str | None = None
    quantity: float | None = None
    unit_price: float | None = None


class Invoice(BaseModel):
    invoice_number: str | None = None
    invoice_date: str | None = None  # ISO date, validated by the caller
    seller_name: str | None = None
    buyer_name: str | None = None
    total_amount: float | None = None
    currency: str | None = None  # e.g. "EGP"
    line_items: list[LineItem] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)

    def with_missing(self) -> "Invoice":
        """Fill missing_fields from the fields that are None/empty."""
        missing = []
        for field in ("invoice_number", "invoice_date", "seller_name",
                      "buyer_name", "total_amount", "currency"):
            if getattr(self, field) is None:
                missing.append(f"{field}: not_found")
        if not self.line_items:
            missing.append("line_items: not_found")
        self.missing_fields = missing
        return self
