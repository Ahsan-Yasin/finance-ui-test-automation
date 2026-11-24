"""Where the application keeps its data file."""
import os

from finance_app.models import StorageError


def default_data_path():
    """Return the data file location, creating its folder if needed.

    ``FINANCE_DATA_FILE`` wins; otherwise ``%APPDATA%\\FinanceManager\\data.json``
    on Windows and ``~/.finance_manager/data.json`` elsewhere.
    """
    override = os.environ.get("FINANCE_DATA_FILE")
    if override:
        path = override
    elif os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
        path = os.path.join(base, "FinanceManager", "data.json")
    else:
        path = os.path.join(os.path.expanduser("~"), ".finance_manager", "data.json")
    folder = os.path.dirname(os.path.abspath(path))
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError as exc:
        raise StorageError(f"Could not create data folder: {exc}") from exc
    return path
