"""Local browser interface for the Finance Manager demo."""

from pathlib import Path
from secrets import token_bytes
from threading import Lock

from flask import Flask, flash, redirect, render_template, request, url_for

from finance_app.controller import AppController
from finance_app.formatting import format_money, parse_amount
from finance_app.models import FinanceError, StorageError


def create_app(data_file: Path) -> Flask:
    app = Flask(__name__)
    app.config["SECRET_KEY"] = token_bytes(32)
    app.add_template_filter(format_money, "money")
    write_lock = Lock()

    @app.get("/")
    def index():
        return redirect(url_for("transactions"))

    @app.route("/accounts", methods=["GET", "POST"])
    def accounts():
        if request.method != "POST":
            return render_accounts(AppController(data_file))
        with write_lock:
            controller = AppController(data_file)
            try:
                controller.create_account(
                    request.form.get("name", ""),
                    parse_amount(request.form.get("balance", ""), allow_zero=True),
                    request.form.get("currency", ""),
                )
            except StorageError:
                return render_accounts(AppController(data_file), "Account could not be saved. Try again.", 500)
            except (FinanceError, ValueError) as exc:
                return render_accounts(controller, str(exc), 400)
            flash("Account added.")
            return redirect(url_for("accounts"), code=303)

    @app.route("/transactions", methods=["GET", "POST"])
    def transactions():
        if request.method != "POST":
            return render_transactions(AppController(data_file))
        with write_lock:
            controller = AppController(data_file)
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
                    AppController(data_file), "Transaction could not be saved. Try again.", 500
                )
            except (FinanceError, ValueError) as exc:
                return render_transactions(controller, str(exc), 400)
            flash("Transaction saved.")
            return redirect(url_for("transactions"), code=303)

    def render_accounts(controller, error=None, status=200):
        return render_template(
            "accounts.html", accounts=controller.manager.accounts, error=error, form=request.form
        ), status

    def render_transactions(controller, error=None, status=200):
        query = request.args.get("q", "").strip()
        return render_template(
            "transactions.html",
            accounts=controller.manager.accounts,
            rows=controller.manager.all_transactions(text=query),
            query=query,
            form=request.form,
            error=error,
        ), status

    return app
