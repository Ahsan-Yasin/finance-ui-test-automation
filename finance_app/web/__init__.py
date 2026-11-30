"""Local browser interface for the Finance Manager demo."""

import re
from pathlib import Path
from secrets import token_bytes
from threading import Lock

from flask import Flask, flash, redirect, render_template, request, session, url_for

from finance_app.controller import AppController
from finance_app.demo_data import build_demo_manager
from finance_app.formatting import format_money, parse_amount
from finance_app.models import FinanceError, StorageError

DEMO_USERNAME = "demo"
DEMO_PASSWORD = "123"
PRACTICE_PROFILES = (DEMO_USERNAME, "hareem", "ahsan")
PROFILE_NAME = re.compile(r"[a-z][a-z0-9_-]{2,31}")


def create_app(data_file: Path) -> Flask:
    app = Flask(__name__)
    app.config.update(SECRET_KEY=token_bytes(32), SESSION_COOKIE_SAMESITE="Lax")
    app.add_template_filter(format_money, "money")
    write_lock = Lock()
    profiles_dir = data_file.with_name(f"{data_file.stem}-profiles")
    profiles_dir.mkdir(parents=True, exist_ok=True)

    def profile_path(username):
        if username == DEMO_USERNAME:
            return data_file
        return profiles_dir / f"profile-{username}.json"

    def ledger_path():
        return profile_path(session["username"])

    def profile_exists(username):
        return username in PRACTICE_PROFILES or profile_path(username).is_file()

    @app.before_request
    def require_sign_in():
        if request.endpoint not in (None, "login", "register", "static") and "username" not in session:
            return redirect(url_for("login"), code=303)

    @app.after_request
    def prevent_ledger_caching(response):
        if request.endpoint in ("accounts", "transactions"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if "username" in session:
            return redirect(url_for("transactions"), code=303)
        if request.method == "GET":
            return render_access()
        username = request.form.get("username", "").strip().lower()
        if (request.form.get("password") != DEMO_PASSWORD or not PROFILE_NAME.fullmatch(username)
                or not profile_exists(username)):
            return render_access(username, "Username or password is incorrect.", 401)

        session.clear()
        session["username"] = username
        return redirect(url_for("transactions"), code=303)

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if "username" in session:
            return redirect(url_for("transactions"), code=303)
        if request.method == "GET":
            return render_access()
        username = request.form.get("username", "").strip().lower()
        if not PROFILE_NAME.fullmatch(username):
            return render_access(username, "Use 3 to 32 letters, numbers, hyphens or underscores, starting with a letter.", 400)
        if request.form.get("password") != DEMO_PASSWORD:
            return render_access(username, "Enter the practice password shown on this page.", 400)

        with write_lock:
            if profile_exists(username):
                return render_access(username, "That username already has a profile. Sign in to use it.", 409)
            try:
                AppController(profile_path(username)).save()
            except StorageError:
                return render_access(username, "Profile could not be saved. Try again.", 500)
        flash("Profile created. Sign in to open your ledger.")
        return redirect(url_for("login"), code=303)

    def render_access(username="", error=None, status=200):
        return render_template(
            "login.html", username=username, error=error,
            profiles=PRACTICE_PROFILES, demo_password=DEMO_PASSWORD,
        ), status

    @app.post("/logout")
    def logout():
        session.clear()
        flash("Signed out.")
        return redirect(url_for("login"), code=303)

    @app.get("/")
    def index():
        return redirect(url_for("transactions"))

    @app.route("/accounts", methods=["GET", "POST"])
    def accounts():
        path = ledger_path()
        if request.method != "POST":
            return render_accounts(AppController(path))
        with write_lock:
            controller = AppController(path)
            try:
                controller.create_account(
                    request.form.get("name", ""),
                    parse_amount(request.form.get("balance", ""), allow_zero=True),
                    request.form.get("currency", ""),
                )
            except StorageError:
                return render_accounts(AppController(path), "Account could not be saved. Try again.", 500)
            except (FinanceError, ValueError) as exc:
                return render_accounts(controller, str(exc), 400)
            flash("Account added.")
            return redirect(url_for("accounts"), code=303)

    @app.route("/transactions", methods=["GET", "POST"])
    def transactions():
        path = ledger_path()
        if request.method != "POST":
            return render_transactions(AppController(path))
        with write_lock:
            controller = AppController(path)
            try:
                controller.add_transaction(
                    request.form.get("account", ""),
                    request.form.get("kind", ""),
                    parse_amount(request.form.get("amount", "")),
                    request.form.get("category", ""),
                    request.form.get("description", "").strip(),
                )
            except StorageError:
                return render_transactions(
                    AppController(path), "Transaction could not be saved. Try again.", 500
                )
            except (FinanceError, ValueError) as exc:
                return render_transactions(controller, str(exc), 400)
            flash("Transaction saved.")
            return redirect(url_for("transactions"), code=303)

    @app.post("/transactions/sample")
    def load_sample():
        path = ledger_path()
        with write_lock:
            current = AppController(path)
            if current.manager.accounts:
                flash("Sample data is available for an empty ledger.")
            else:
                try:
                    AppController(path, manager=build_demo_manager()).save()
                except StorageError:
                    flash("Sample data could not be saved. Try again.")
                else:
                    flash("Sample ledger loaded.")
        return redirect(url_for("transactions"), code=303)

    def render_accounts(controller, error=None, status=200):
        return render_template(
            "accounts.html", accounts=controller.manager.accounts, error=error, form=request.form
        ), status

    def render_transactions(controller, error=None, status=200):
        query = request.args.get("q", "").strip()
        manager = controller.manager
        return render_template(
            "transactions.html",
            accounts=manager.accounts,
            balances=sorted(manager.totals_by_currency().items()),
            entry_count=sum(len(account.transactions) for account in manager.accounts.values()),
            rows=manager.all_transactions(text=query),
            query=query,
            form=request.form,
            error=error,
        ), status

    return app
