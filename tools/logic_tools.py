"""Logic coverage helper (Ammann & Offutt, chapter 8.1), standard library only.

A predicate is written as a Python expression over named boolean clauses,
for example ``"a or (b and not c)"``.  A test is a row of clause values such
as ``"TFT"`` (a=True, b=False, c=True).  For a predicate this module can

* list the truth table (and which clauses Python really evaluates, i.e. short-circuit),
* mark infeasible rows (clause dependence) with a reason,
* compute determination:  p_c = p[c=true] XOR p[c=false]
  (the minor-clause values for which clause c decides p),
* check a list of tests against PC, CC, CoC, GACC, CACC and RACC and list what is missing,
* find the smallest test sets that satisfy a criterion.

Command line examples (run from the project root)::

    python tools/logic_tools.py "a or (b and not c)" -c a b c -i "a and b" -t TFF FFF FTF FTT
    python tools/logic_tools.py --module tests/design/test_design_logic.py --json docs/design/logic.json
"""
import argparse
import functools
import importlib.util
import itertools
import json
import sys
from pathlib import Path

CRITERIA = ("PC", "CC", "CoC", "GACC", "CACC", "RACC")


def bits(text):
    """'TFT' -> (True, False, True)."""
    return tuple(ch == "T" for ch in text)


def text(row):
    """(True, False, True) -> 'TFT'."""
    return "".join("T" if value else "F" for value in row)


class _Trace(dict):
    """Namespace that records which clause names Python actually looks up."""

    def __init__(self, values):
        super().__init__(values)
        self.used = []

    def __getitem__(self, name):
        self.used.append(name)
        return super().__getitem__(name)


class Predicate:
    """A predicate ``expr`` over ``clauses``; ``infeasible`` is a list of (expr, reason)."""

    def __init__(self, expr, clauses, infeasible=()):
        self.expr = expr
        self.clauses = tuple(clauses)
        self.infeasible = list(infeasible)

    # ----- evaluation -----------------------------------------------------
    def _eval(self, expr, row):
        names = _Trace(zip(self.clauses, row))
        value = bool(eval(expr, {"__builtins__": {}}, names))
        return value, names.used

    @functools.lru_cache(maxsize=None)
    def p(self, row):
        return self._eval(self.expr, row)[0]

    def evaluated(self, row):
        """Clauses Python evaluates for this row (the others are skipped by short-circuit)."""
        used = self._eval(self.expr, row)[1]
        return [c for c in self.clauses if c in used]

    @functools.lru_cache(maxsize=None)
    def _reasons(self, row):
        return tuple(why for expr, why in self.infeasible if self._eval(expr, row)[0])

    def reasons(self, row):
        return list(self._reasons(tuple(row)))

    def all_rows(self):
        return list(itertools.product((True, False), repeat=len(self.clauses)))

    @functools.lru_cache(maxsize=None)
    def _feasible(self):
        return tuple(r for r in self.all_rows() if not self.reasons(r))

    def feasible_rows(self):
        return list(self._feasible())

    def _unused_feasible_rows(self):
        return [r for r in self.all_rows() if not self.reasons(r)]

    # ----- determination --------------------------------------------------
    def _set(self, row, i, value):
        return row[:i] + (value,) + row[i + 1:]

    @functools.lru_cache(maxsize=None)
    def active(self, i, row):
        """True when clause i determines p in this row: p[c=true] XOR p[c=false]."""
        return self.p(self._set(row, i, True)) != self.p(self._set(row, i, False))

    def determination_rows(self, i):
        """Minor-clause rows (clause i shown as '-') for which clause i determines p."""
        seen = {}
        for row in self.all_rows():
            if row[i] and self.active(i, row):
                seen["".join("-" if k == i else ("T" if v else "F") for k, v in enumerate(row))] = 1
        return list(seen)

    def formula_matches(self, i, formula):
        """Check a hand-derived determination formula against p[c=true] XOR p[c=false]."""
        return all(self._eval(formula, row)[0] == self.active(i, row) for row in self.all_rows())

    # ----- pairs of rows for the active clause criteria -------------------
    @functools.lru_cache(maxsize=None)
    def _side(self, i, value):
        return tuple(r for r in self.feasible_rows() if r[i] == value and self.active(i, r))

    def side_rows(self, i, value):
        return list(self._side(i, value))

    def _unused_side_rows(self, i, value):
        """Feasible rows with clause i = value in which clause i determines p."""
        return [r for r in self.feasible_rows() if r[i] == value and self.active(i, r)]

    @functools.lru_cache(maxsize=None)
    def _pairs(self, i, kind):
        return tuple(self._pairs_uncached(i, kind))

    def pairs(self, i, kind):
        return list(self._pairs(i, kind))

    def _pairs_uncached(self, i, kind):
        """Feasible (clause true, clause false) row pairs allowed by CACC or RACC."""
        out = []
        for t, f in itertools.product(self.side_rows(i, True), self.side_rows(i, False)):
            if kind == "RACC" and t[:i] + t[i + 1:] != f[:i] + f[i + 1:]:
                continue
            if kind == "CACC" and self.p(t) == self.p(f):
                continue
            out.append((t, f))
        return out

    # ----- checking a test set -------------------------------------------
    def check(self, tests):
        """Return {criterion: {"ok": bool, "missing": [...]}, "infeasible_tests": [...]}."""
        rows = [bits(t) if isinstance(t, str) else tuple(t) for t in tests]
        bad = [text(r) for r in rows if self.reasons(r)]
        rows = [r for r in rows if not self.reasons(r)]
        feasible = self.feasible_rows()
        report = {"infeasible_tests": bad}

        def put(name, missing):
            report[name] = {"ok": not missing, "missing": missing}

        put("PC", [f"p={v}" for v in (True, False)
                   if any(self.p(r) == v for r in feasible) and not any(self.p(r) == v for r in rows)])
        put("CC", [f"{c}={'T' if v else 'F'}" for k, c in enumerate(self.clauses) for v in (True, False)
                   if any(r[k] == v for r in feasible) and not any(r[k] == v for r in rows)])
        put("CoC", [text(r) for r in feasible if r not in rows])
        for kind in ("GACC", "CACC", "RACC"):
            missing = []
            for i, c in enumerate(self.clauses):
                sides = [v for v in (True, False) if self.side_rows(i, v)]  # infeasible sides are ignored
                paired = kind != "GACC" and len(sides) == 2 and self.pairs(i, kind)
                if paired:
                    if not any(t in rows and f in rows for t, f in self.pairs(i, kind)):
                        missing.append(f"{c}: pair e.g. {text(self.pairs(i, kind)[0][0])}/{text(self.pairs(i, kind)[0][1])}")
                else:
                    for v in sides:
                        if not any(r[i] == v and self.active(i, r) for r in rows):
                            missing.append(f"{c}={'T' if v else 'F'} while determining p")
            put(kind, missing)
        return report

    def minimal_sets(self, criterion):
        """(size, [all smallest sets of feasible rows satisfying the criterion])."""
        feasible = self.feasible_rows()
        for size in range(1, len(feasible) + 1):
            found = [c for c in itertools.combinations(feasible, size) if self.check(c)[criterion]["ok"]]
            if found:
                return size, [[text(r) for r in c] for c in found]
        return None, []

    def pair_members(self, i, tests, kinds=("RACC",)):
        """Rows of ``tests`` that take part in some RACC (or CACC) pair of clause i inside ``tests``."""
        rows = {bits(t) for t in tests}
        members = set()
        for kind in kinds:
            for t, f in self.pairs(i, kind):
                if t in rows and f in rows:
                    members |= {text(t), text(f)}
        return members


def pretty(expr):
    """Python operators -> the course's symbols."""
    return expr.replace(" and ", " ∧ ").replace(" or ", " ∨ ").replace("not ", "¬")


# ----- building the report for the design documents ------------------------
def _find_line(source_file, snippet):
    for number, line in enumerate(Path(source_file).read_text(encoding="utf-8").splitlines(), 1):
        if snippet in line:
            return number
    raise ValueError(f"{snippet!r} not found in {source_file}")


def analyse(spec, root):
    """Turn one predicate spec (see tests/design/test_design_logic.py) into a JSON-ready dict."""
    pred = Predicate(spec["expr"], list(spec["clauses"]), spec["infeasible"])
    names = pred.clauses
    rows = {r["values"]: r for r in spec["rows"]}
    implemented = [r["values"] for r in spec["rows"]]
    line = _find_line(Path(root) / spec["file"], spec["predicate_text"])

    def describe(values):
        r = rows[values]
        return {"values": values, "pytest_id": r["id"], "majors": r["majors"],
                "inputs": {k: repr(v) for k, v in r["inputs"].items()}, "expect": _expect_text(r["expect"])}

    table = []
    for row in pred.all_rows():
        why = pred.reasons(row)
        table.append({"values": text(row), "p": pred.p(row), "feasible": not why,
                      "infeasible_reason": "; ".join(why) or None,
                      "evaluated_clauses": pred.evaluated(row) if not why else None,
                      "determines": [c for i, c in enumerate(names) if pred.active(i, row)]})
    feasible = pred.feasible_rows()
    minimum = {k: pred.minimal_sets(k) for k in CRITERIA}
    return {
        "id": spec["id"], "function": spec["function"], "source": f"{spec['file']}:{line}",
        "predicate_text": spec["predicate_text"], "expr": spec["expr"],
        "clauses": dict(spec["clauses"]),
        "determination": {c: {"formula": spec["determination"][c], "pretty": pretty(spec["determination"][c]),
                              "matches_xor_definition": pred.formula_matches(i, spec["determination"][c]),
                              "minor_rows_where_clause_determines_p": pred.determination_rows(i)}
                          for i, c in enumerate(names)},
        "truth_table": table,
        "cacc_set": [describe(v) for v in spec["cacc_set"]],
        "racc_set": [describe(v) for v in spec["racc_set"]],
        "implemented_rows": [describe(v) for v in implemented],
        "criteria_satisfied_by_implemented_rows": {
            k: v["ok"] for k, v in pred.check(implemented).items() if k in CRITERIA},
        "criteria_missing_for_implemented_rows": {
            k: v["missing"] for k, v in pred.check(implemented).items() if k in CRITERIA and v["missing"]},
        "cacc_set_check": {k: v["ok"] for k, v in pred.check(spec["cacc_set"]).items() if k in CRITERIA},
        "racc_set_check": {k: v["ok"] for k, v in pred.check(spec["racc_set"]).items() if k in CRITERIA},
        "infeasible_rows": [{"values": t["values"], "reason": t["infeasible_reason"]} for t in table if not t["feasible"]],
        "counts": {
            "truth_table": len(table), "feasible_rows": len(feasible), "infeasible_rows": len(table) - len(feasible),
            "requirements": {"PC": 2, "CC": 2 * len(names), "CoC": len(feasible), "ACC_per_variant": 2 * len(names)},
            "smallest_test_set": {k: minimum[k][0] for k in CRITERIA},
            "number_of_smallest_sets": {k: len(minimum[k][1]) for k in CRITERIA},
            "all_smallest_sets": {k: minimum[k][1] for k in ("GACC", "CACC", "RACC")},
            "chosen_cacc_set": len(spec["cacc_set"]), "chosen_racc_set": len(spec["racc_set"]),
            "implemented_rows": len(implemented),
        },
        "subsumption_note": spec.get("subsumption", ""),
    }


def _expect_text(expect):
    if expect[0] == "returns":
        return f"returns {expect[1]!r}"
    return f"raises {expect[1].__name__} matching {expect[2]!r}"


def markdown_table(entry):
    """Render the truth table of one analysed predicate as a markdown table."""
    names = list(entry["clauses"])
    lines = ["| # | " + " | ".join(names) + " | p | evaluated (short-circuit) | note |",
             "|---|" + "---|" * len(names) + "---|---|---|"]
    for n, row in enumerate(entry["truth_table"], 1):
        cells = " | ".join(row["values"])
        note = f"infeasible: {row['infeasible_reason']}" if not row["feasible"] else \
            ("determines: " + ", ".join(row["determines"]) if row["determines"] else "")
        shown = ",".join(row["evaluated_clauses"]) if row["evaluated_clauses"] is not None else "-"
        lines.append(f"| {n} | {cells} | {'T' if row['p'] else 'F'} | {shown} | {note} |")
    return "\n".join(lines)


def load_specs(path, root):
    """Import a python file (the test module) and return its LOGIC_PREDICATES list."""
    sys.path.insert(0, str(root))
    spec = importlib.util.spec_from_file_location("logic_spec_module", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.LOGIC_PREDICATES


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("expr", nargs="?", help='predicate, e.g. "a or (b and not c)"')
    parser.add_argument("-c", "--clauses", nargs="+", help="clause names in column order")
    parser.add_argument("-i", "--infeasible", action="append", default=[], help="expression over clauses; matching rows are infeasible")
    parser.add_argument("-t", "--tests", nargs="*", help="test rows such as TFT FFT")
    parser.add_argument("--module", help="python file with LOGIC_PREDICATES; writes the design report")
    parser.add_argument("--json", help="output path for --module")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if args.module:
        root = Path(__file__).resolve().parent.parent
        report = [analyse(s, root) for s in load_specs(args.module, root)]
        Path(args.json).write_text(json.dumps({"predicates": report}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"wrote {args.json} ({len(report)} predicates)")
        return 0
    pred = Predicate(args.expr, args.clauses, [(e, "given on the command line") for e in args.infeasible])
    print("row  " + " ".join(pred.clauses) + "  p  evaluated  feasible")
    for row in pred.all_rows():
        why = pred.reasons(row)
        print(f"{text(row)}  p={int(pred.p(row))}  eval={','.join(pred.evaluated(row))}  "
              f"{'infeasible: ' + why[0] if why else ''}  determines={','.join(c for i, c in enumerate(pred.clauses) if pred.active(i, row))}")
    for i, c in enumerate(pred.clauses):
        print(f"p_{c} true for minor rows: {pred.determination_rows(i)}")
    for kind in CRITERIA:
        size, sets = pred.minimal_sets(kind)
        print(f"{kind}: smallest test set = {size} rows ({len(sets)} such sets), e.g. {sets[0] if sets else None}")
    if args.tests:
        for kind, result in pred.check(args.tests).items():
            print(kind, result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
