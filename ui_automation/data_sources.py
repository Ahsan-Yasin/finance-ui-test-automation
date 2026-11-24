"""Read a search case by ID without exposing source details to BDD steps."""

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from openpyxl import load_workbook
from redis import Redis


@dataclass(frozen=True)
class SearchCase:
    query: str
    expected_description: str

    def __post_init__(self):
        if not all(isinstance(value, str) and value.strip()
                   for value in (self.query, self.expected_description)):
            raise ValueError("Search case requires a query and expected description")


class SearchCases(Protocol):
    def get(self, case_id: str) -> SearchCase: ...


class ExcelSearchCases:
    def __init__(self, path: Path):
        self.path = path

    def get(self, case_id: str) -> SearchCase:
        workbook = load_workbook(self.path, read_only=True, data_only=True)
        try:
            rows = workbook["search_cases"].iter_rows(min_col=1, max_col=3, values_only=True)
            if next(rows, None) != ("case_id", "query", "expected_description"):
                raise ValueError("Excel search_cases requires case_id, query and expected_description columns")
            matches = [(query, description) for key, query, description in rows if key == case_id]
        finally:
            workbook.close()
        if not matches:
            raise KeyError(f"Search case {case_id!r} is missing from Excel")
        if len(matches) != 1:
            raise ValueError(f"Search case {case_id!r} appears more than once in Excel")
        return SearchCase(*matches[0])


class SqliteSearchCases:
    def __init__(self, path: Path):
        self.path = path

    def get(self, case_id: str) -> SearchCase:
        uri = f"{self.path.resolve().as_uri()}?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as database:
            row = database.execute(
                "SELECT query, expected_description FROM search_cases WHERE case_id = ?",
                (case_id,),
            ).fetchone()
        if row is None:
            raise KeyError(f"Search case {case_id!r} is missing from SQLite")
        return SearchCase(*row)


class RedisSearchCases:
    def __init__(self, client: Redis, prefix: str):
        self.client = client
        self.prefix = prefix

    def get(self, case_id: str) -> SearchCase:
        key = f"{self.prefix}:{case_id}"
        query, description = self.client.hmget(key, ("query", "expected_description"))
        if query is None or description is None:
            raise KeyError(f"Search case {case_id!r} is missing or incomplete in Redis")
        return SearchCase(query, description)
