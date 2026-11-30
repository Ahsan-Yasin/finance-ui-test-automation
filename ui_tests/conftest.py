"""Run each scenario with an isolated browser context and temporary ledger."""

import json
import logging
import os
import sqlite3
from collections import deque
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from threading import Thread
from uuid import uuid4

import allure
import pytest
from playwright.sync_api import Error as PlaywrightError, Page, expect
from redis import Redis
from werkzeug.serving import make_server

from finance_app.controller import AppController
from finance_app.web import create_app
from ui_automation.data_sources import ExcelSearchCases, RedisSearchCases, SearchCases, SqliteSearchCases
from ui_automation.pages import AccessPage, AccountsPage, TransactionsPage


DATA = Path(__file__).parent / "data"
LOG = logging.getLogger(__name__)


@pytest.fixture
def ledger_file(tmp_path):
    return tmp_path / "ledger.json"


@pytest.fixture
def controller(ledger_file):
    return AppController(ledger_file)


@pytest.fixture
def live_url(ledger_file):
    # Browsers may open idle connections while navigating. Serve those
    # concurrently so they cannot block the actual page request.
    with make_server("127.0.0.1", 0, create_app(ledger_file), threaded=True) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


@dataclass
class BrowserEvidence:
    page: Page
    events: deque[str]
    engine: str


EVIDENCE = pytest.StashKey[BrowserEvidence]()


@pytest.fixture
def browser_evidence(page, browser_name, request):
    events = deque(maxlen=50)
    page.on("console", lambda message: events.append(f"console {message.type}: {message.text}"))
    page.on("pageerror", lambda error: events.append(f"page error: {error}"))
    page.on("requestfailed", lambda request: events.append(f"request failed: {request.failure}"))
    page.set_default_timeout(5_000)
    page.set_default_navigation_timeout(15_000)
    evidence = BrowserEvidence(page, events, browser_name)
    # BDD steps load this fixture dynamically, outside the static fixture map.
    request.node.stash[EVIDENCE] = evidence
    return evidence


@pytest.fixture
def login_page(browser_evidence, live_url):
    return AccessPage(browser_evidence.page, live_url)


@pytest.fixture
def registration_page(browser_evidence, live_url):
    return AccessPage(browser_evidence.page, live_url, registering=True)


@pytest.fixture
def signed_in(login_page, transactions_page):
    login_page.open()
    login_page.enter_credentials("demo", "123")
    expect(login_page.page).to_have_url(transactions_page.url)


@pytest.fixture
def accounts_page(browser_evidence, live_url):
    return AccountsPage(browser_evidence.page, live_url)


@pytest.fixture
def transactions_page(browser_evidence, live_url):
    return TransactionsPage(browser_evidence.page, live_url)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    evidence = item.stash.get(EVIDENCE, None)
    if evidence and report.when == "call":
        status = f"{report.when}: {report.outcome}\nBrowser: {evidence.engine}"
        log = "\n".join((status, report.caplog, *evidence.events)).strip()
        allure.attach(log, "Execution and browser log", allure.attachment_type.TEXT)
        if report.failed or item.get_closest_marker("evidence"):
            try:
                image = evidence.page.screenshot(full_page=True, timeout=3_000)
            except PlaywrightError as exc:
                LOG.warning("Could not capture the browser screenshot: %s", exc)
            else:
                allure.attach(image, "Browser screenshot", allure.attachment_type.PNG)
    return report


@pytest.fixture(scope="session")
def demo_cases():
    return json.loads((DATA / "demo_search_cases.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def excel_cases() -> SearchCases:
    return ExcelSearchCases(Path(os.environ.get("UI_EXCEL_PATH", DATA / "search_cases.xlsx")))


@pytest.fixture(scope="session")
def sqlite_cases(tmp_path_factory, demo_cases) -> SearchCases:
    override = os.environ.get("UI_SQLITE_PATH")
    if override:
        return SqliteSearchCases(Path(override))
    path = tmp_path_factory.mktemp("ui-search-data") / "cases.sqlite3"
    with closing(sqlite3.connect(path)) as database, database:
        database.execute(
            "CREATE TABLE search_cases (case_id TEXT PRIMARY KEY, query TEXT NOT NULL, "
            "expected_description TEXT NOT NULL)"
        )
        database.executemany(
            "INSERT INTO search_cases (case_id, query, expected_description) VALUES (?, ?, ?)",
            [(key, case["query"], case["expected_description"])
             for key, case in demo_cases["sqlite"].items()],
        )
    return SqliteSearchCases(path)


@pytest.fixture(scope="session")
def redis_cases(demo_cases) -> Iterator[SearchCases]:
    url = os.environ.get("UI_REDIS_URL")
    if not url:
        pytest.skip("Set UI_REDIS_URL to enable the Redis scenarios")
    existing_prefix = os.environ.get("UI_REDIS_PREFIX")
    prefix = existing_prefix or f"finance-ui:{uuid4().hex}"
    with Redis.from_url(url, decode_responses=True, socket_timeout=3, socket_connect_timeout=3) as client:
        client.ping()
        if existing_prefix:
            yield RedisSearchCases(client, prefix)
            return

        cases = demo_cases["redis"]
        keys = [f"{prefix}:{case_id}" for case_id in cases]
        with client.pipeline() as pipeline:
            for case_id, case in cases.items():
                key = f"{prefix}:{case_id}"
                pipeline.hset(key, mapping=case)
                pipeline.expire(key, 3600)
            pipeline.execute()
        try:
            yield RedisSearchCases(client, prefix)
        finally:
            client.delete(*keys)
