"""Finance Manager desktop app.

    python app.py                 open your own data
    python app.py --data FILE     use another JSON file
    python app.py --demo          explore with sample data (nothing is saved to your file)
    python app.py --smoke         headless-style self test (exit code 0 = OK)
    python app.py --screenshots D save PNGs of every page into folder D
"""
import sys

from finance_app.gui.launcher import main

if __name__ == "__main__":
    sys.exit(main())
