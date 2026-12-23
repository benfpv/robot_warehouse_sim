"""What packages can hold and where they can go, read from two CSV files."""

import csv
from dataclasses import dataclass, fields
from pathlib import Path


class CatalogueError(ValueError):
    """A list of items or addresses that cannot be used."""


@dataclass(frozen=True)
class Item:
    name: str
    labels: str
    description: str
    date: str
    dimensions: str
    weight: str


@dataclass(frozen=True)
class Address:
    street_address: str
    city: str
    province: str
    zipcode: str


@dataclass(frozen=True)
class Catalogue:
    items: tuple[Item, ...]
    addresses: tuple[Address, ...]


def load(items: Path, addresses: Path) -> Catalogue:
    return Catalogue(_rows(items, Item), _rows(addresses, Address))


def _rows(path: Path, kind) -> tuple:
    """Every row of *path*, below the header, as a *kind*."""
    columns = len(fields(kind))
    try:
        with open(path, newline="", encoding="utf-8-sig") as file:
            rows = [row for row in csv.reader(file) if row][1:]
    except OSError as error:
        raise CatalogueError(f"cannot read {path}: {error.strerror}") from error
    except (UnicodeDecodeError, csv.Error) as error:
        raise CatalogueError(f"{path} is not a CSV file in UTF-8: {error}") from error
    if not rows:
        raise CatalogueError(f"{path} has no rows below its header")
    for number, row in enumerate(rows, start=2):
        if len(row) != columns:
            raise CatalogueError(f"{path}, row {number}: {len(row)} columns instead of {columns}")
    return tuple(kind(*row) for row in rows)
