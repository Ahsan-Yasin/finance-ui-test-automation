"""Input Space Partitioning helpers (Ammann & Offutt, chapter 6), standard library only.

A *model* lists characteristics, each with blocks, plus constraints between blocks.
From it this module computes the size of the classic criteria and builds test sets:

    ACoC  all combinations      product of the block counts
    ECC   each choice           every block in at least one test
    PWC   pair-wise             every pair of blocks of two characteristics in a test (greedy)
    BCC   base choice           one base test + one test per non-base block

Constraints make some combinations infeasible.  Following the lecture: ACoC, ECC and PWC
drop the infeasible combinations or pairs; BCC replaces an infeasible variation by the
feasible combination that differs least from the base test.

Usage:  python tools/isp_tools.py [output.json]    (prints a summary, optionally writes JSON)
"""
import json
import sys
from itertools import combinations, product
from math import prod


class Model:
    """characteristics: {name: {"kind": "interface"|"functionality", "blocks": {id: (label, valid)}}}
    constraints: [(text, violated)] where violated(test_dict) is True for an infeasible test.
    base: {characteristic: block id}.  A test is a dict {characteristic: block id}."""

    def __init__(self, name, signature, characteristics, base, constraints=()):
        self.name, self.signature = name, signature
        self.characteristics = characteristics
        self.base = base
        self.constraints = list(constraints)
        self.names = list(characteristics)

    def blocks(self, char):
        return list(self.characteristics[char]["blocks"])

    def is_valid_block(self, char, block):
        return self.characteristics[char]["blocks"][block][1]

    def all_tests(self):
        """ACoC: every combination, feasible or not (as dicts, lecture order)."""
        return [dict(zip(self.names, combo)) for combo in product(*(self.blocks(c) for c in self.names))]

    def feasible(self, test):
        return not any(violated(test) for _, violated in self.constraints)

    def feasible_tests(self):
        return [t for t in self.all_tests() if self.feasible(t)]

    def invalid_count(self, test):
        return sum(not self.is_valid_block(c, b) for c, b in test.items())


def _blocks_of(test):
    return {(c, b) for c, b in test.items()}


def acoc_size(model):
    return prod(len(model.blocks(c)) for c in model.names)


def ecc_lower_bound(model):
    return max(len(model.blocks(c)) for c in model.names)


def ecc(model, single_fault=False):
    """Greedy Each Choice set.  single_fault=True allows at most one invalid block per test,
    so one fault cannot mask another (an invalid block ends the call before the next check)."""
    pool = [t for t in model.feasible_tests() if not single_fault or model.invalid_count(t) <= 1]
    todo = {(c, b) for c in model.names for b in model.blocks(c)}
    tests = []
    while todo:
        best = max(pool, key=lambda t: len(_blocks_of(t) & todo))  # first best wins (stable)
        gained = _blocks_of(best) & todo
        if not gained:
            raise ValueError(f"blocks with no feasible test: {sorted(todo)}")
        tests.append(best)
        todo -= gained
    return tests


def bcc(model):
    """Base choice set: [(label, test)].  Infeasible variations are repaired (see module doc)."""
    feasible = model.feasible_tests()
    tests = [("base", dict(model.base))]
    for char in model.names:
        for block in model.blocks(char):
            if block == model.base[char]:
                continue
            test = dict(model.base, **{char: block})
            label = f"{char}={block}"
            if not model.feasible(test):
                pool = [t for t in feasible if t[char] == block]
                test = min(pool, key=lambda t: sum(t[c] != model.base[c] for c in model.names))
                label += " (repaired: " + ",".join(
                    f"{c}={test[c]}" for c in model.names if c != char and test[c] != model.base[c]) + ")"
            tests.append((label, test))
    return tests


def bcc_distinct(model):
    seen, out = [], []
    for label, test in bcc(model):
        if test not in seen:
            seen.append(test)
            out.append((label, test))
    return out


def required_pairs(model):
    """Pairs of blocks (of two different characteristics) that some feasible test contains."""
    pairs = set()
    for t in model.feasible_tests():
        for (c1, b1), (c2, b2) in combinations(t.items(), 2):
            pairs.add(((c1, b1), (c2, b2)))
    return pairs


def infeasible_pairs(model):
    """Pairs of blocks no feasible test contains, with the constraints that explain them."""
    every = set()
    for t in model.all_tests():
        for (c1, b1), (c2, b2) in combinations(t.items(), 2):
            every.add(((c1, b1), (c2, b2)))
    out = []
    for pair in sorted(every - required_pairs(model)):
        holders = [t for t in model.all_tests() if pair[0] in t.items() and pair[1] in t.items()]
        why = [text for text, violated in model.constraints if all(violated(t) for t in holders)]
        out.append({"pair": [f"{c}={b}" for c, b in pair], "because": why or ["several constraints together"]})
    return out


def pairwise(model):
    """Greedy pair-wise set: repeatedly take the feasible test covering most uncovered pairs."""
    todo = required_pairs(model)
    pool = model.feasible_tests()
    tests = []
    while todo:
        def gain(t):
            return sum(((c1, b1), (c2, b2)) in todo for (c1, b1), (c2, b2) in combinations(t.items(), 2))
        best = max(pool, key=gain)
        tests.append(best)
        todo -= {((c1, b1), (c2, b2)) for (c1, b1), (c2, b2) in combinations(best.items(), 2)}
    return tests


def pwc_lower_bound(model):
    sizes = sorted((len(model.blocks(c)) for c in model.names), reverse=True)
    return sizes[0] * sizes[1]


def report(model):
    return {
        "function": model.name,
        "signature": model.signature,
        "characteristics": {
            c: {"kind": spec["kind"],
                "blocks": {b: {"label": lab, "valid": valid} for b, (lab, valid) in spec["blocks"].items()}}
            for c, spec in model.characteristics.items()},
        "constraints": [text for text, _ in model.constraints],
        "infeasible_block_pairs": infeasible_pairs(model),
        "base_choice": dict(model.base),
        "sizes": {
            "ACoC_all_combinations": acoc_size(model),
            "ACoC_feasible": len(model.feasible_tests()),
            "ECC_lower_bound_max_blocks": ecc_lower_bound(model),
            "ECC_generated": len(ecc(model)),
            "ECC_generated_single_fault": len(ecc(model, single_fault=True)),
            "PWC_lower_bound": pwc_lower_bound(model),
            "PWC_required_pairs": len(required_pairs(model)),
            "PWC_generated_greedy": len(pairwise(model)),
            "BCC_formula_1_plus_sum_Bi_minus_1": 1 + sum(len(model.blocks(c)) - 1 for c in model.names),
            "BCC_distinct_after_repair": len(bcc_distinct(model)),
        },
        "bcc_tests": [{"label": lab, "test": t} for lab, t in bcc(model)],
        "ecc_tests": ecc(model, single_fault=True),
    }


# ----------------------------------------------------------------------------------------
# The two models used by tests/design/test_design_isp.py
# ----------------------------------------------------------------------------------------
ADD_EXPENSE = Model(
    name="Account.add_expense",
    signature="add_expense(amount, category, description='', on=None)  [state: balance = 100.00]",
    characteristics={
        "amount": {"kind": "interface+functionality", "blocks": {
            "P1": ("positive, at most 2 decimals (10, 40.0)", True),
            "P2": ("positive, more than 2 decimals, rounds to >= 0.01 (10.006)", True),
            "Z": ("zero after rounding to cents (0, 0.004)", False),
            "N": ("negative after rounding to cents (-5, -0.01)", False),
            "X": ("not a finite number: nan, inf, bool, str, None", False)}},
        "vs_balance": {"kind": "functionality", "blocks": {
            "L": ("rounded amount < balance", True),
            "E": ("rounded amount == balance", True),
            "G": ("rounded amount > balance (insufficient funds)", True),
            "U": ("not comparable: amount is not a finite number", True)}},
        "category": {"kind": "interface", "blocks": {
            "C1": ("non-empty text already clean ('food')", True),
            "C2": ("non-empty text with spaces/capitals ('  Food ')", True),
            "C3": ("blank text or not a string ('', None)", False)}},
    },
    base={"amount": "P1", "vs_balance": "L", "category": "C1"},
    constraints=[
        ("balance is 100.00 and never negative, so a zero or negative amount is always below it",
         lambda t: t["amount"] in ("Z", "N") and t["vs_balance"] in ("E", "G")),
        ("'not comparable' happens exactly when the amount is not a finite number",
         lambda t: (t["vs_balance"] == "U") != (t["amount"] == "X")),
    ],
)

ADD_RECURRING = Model(
    name="FinanceManager.add_recurring",
    signature="add_recurring(name, account_name, kind, amount, category, day, start=None)",
    characteristics={
        "account": {"kind": "functionality", "blocks": {
            "A1": ("account exists", True), "A2": ("account does not exist", False)}},
        "kind": {"kind": "interface", "blocks": {
            "K1": ("'income'", True), "K2": ("'expense'", True), "K3": ("anything else", False)}},
        "amount": {"kind": "interface", "blocks": {
            "M1": ("positive number", True), "M2": ("zero, negative or not a number", False)}},
        "day": {"kind": "functionality", "blocks": {
            "D1": ("integer 1..28", True), "D2": ("integer below 1", False),
            "D3": ("integer above 28", False), "D4": ("not an integer (bool, float, str)", False)}},
    },
    base={"account": "A1", "kind": "K2", "amount": "M1", "day": "D1"},
)

MODELS = [ADD_EXPENSE, ADD_RECURRING]


def main(argv):
    reports = [report(m) for m in MODELS]
    for r in reports:
        print(r["function"], json.dumps(r["sizes"], indent=2))
    if len(argv) > 1:
        with open(argv[1], "w", encoding="utf-8") as handle:
            json.dump(reports, handle, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
