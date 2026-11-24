"""A small mutation-testing tool for the Personal Finance Manager (stdlib only).

Mutation testing (Ammann & Offutt, chapter 9): make many copies of the program
(mutants), each with ONE small change, and run the test suite on every copy.
If a test fails, the mutant is KILLED (good: the tests noticed the change).
If every test passes, the mutant SURVIVED (the tests cannot tell it from the
original): either it is an equivalent mutant, or a test is missing.

    mutation score = killed / (generated - equivalent)

Operators (course names, adapted to Python):
    ROR  relational operator replacement   < <= > >= == != (and in/not in, is/is not)
    AOR  arithmetic operator replacement   + - * / // %
    COR  conditional operator replacement  and <-> or
    LOR  logical (bitwise) operator repl.  & | ^
    UOI  unary operator insertion          x -> not x (conditions), a -> -a (numbers)
    UOD  unary operator deletion           not x -> x, -a -> a
    CRP  constant replacement              0->1, 1->0, n->n+1, ""->"x", True<->False
    SDL  statement deletion                call/assignment/raise/break/continue -> pass
    IMCD integration method call deletion  f(a, ...) -> a  (call to a project function)
    IREM integration return expr. modif.   return e -> return None / return 0

Mutants only live in temporary copies of the project: the real source is never
touched. Every worker process owns one copy; for each mutant it overwrites one
module in that copy, runs pytest, and restores the original.

Examples
    python tools/mutate.py                       # BEFORE run (all tests except the killers file)
    python tools/mutate.py --phase after         # AFTER run (survivors again, all tests)
    python tools/mutate.py --rerun-survivors     # retest only the mutants that survived
    python tools/mutate.py --modules account,manager --phase before
    python tools/mutate.py --summary             # only rewrite docs/mutation/summary.json
    python tools/mutate.py --regenerate          # draw a new sample (clears old results)

Results are cached in docs/mutation/results.json.
"""
import argparse
import ast
import atexit
import hashlib
import json
import multiprocessing
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter, OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "mutation"
RESULTS = OUT / "results.json"
SUMMARY = OUT / "summary.json"
ANALYSIS = OUT / "survivor_analysis.json"   # id -> {"class": ..., "reason": ...}
KILLERS_FILE = "tests/design/test_design_mutation_killers.py"

MODULES = ["models", "account", "manager", "formatting", "exporter",
           "storage", "controller", "currency", "paths"]
OPERATORS = ["ROR", "AOR", "COR", "LOR", "UOI", "UOD", "CRP", "SDL", "IMCD", "IREM"]
TECHNIQUES = ["graph", "integration", "logic", "isp", "dataflow"]

COMPARE = {ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Eq: "==", ast.NotEq: "!="}
COMPARE_PAIRS = {ast.In: ast.NotIn, ast.NotIn: ast.In, ast.Is: ast.IsNot, ast.IsNot: ast.Is}
ARITH = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.FloorDiv: "//", ast.Mod: "%"}
BITWISE = {ast.BitAnd: "&", ast.BitOr: "|", ast.BitXor: "^"}
NUMERIC_CALLS = {"round", "sum", "len", "float", "int", "abs"}


# --------------------------------------------------------------------------
# 1. Generating mutants
# --------------------------------------------------------------------------
class Site:
    """One possible change: where it is, what it looks like and how to apply it."""

    def __init__(self, op, node, before, after, edit):
        self.op, self.line = op, node.lineno
        self.before, self.after, self.edit = before, after, edit   # edit = (start, end, new bytes)


def short(text, limit=28):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1] + "~"


def project_function_names():
    """Names of every function/method defined in the logic modules (targets of IMCD)."""
    names = set()
    for module in MODULES:
        tree = ast.parse((ROOT / "finance_app" / f"{module}.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("__"):
                names.add(node.name)
    return names


def collect_sites(tree, function_names, src):
    """Find every place where an operator can be applied.

    ``src`` is the original source as bytes. A mutant is made by editing the
    original text (not by re-printing the whole tree), so the line numbers of
    the mutated module are identical to the real one.
    """
    parent, slot = {}, {}
    for p in ast.walk(tree):
        for name, value in ast.iter_fields(p):
            children = value if isinstance(value, list) else [value]
            for child in children:
                if isinstance(child, ast.AST):
                    parent[child] = p
                    slot[child] = name

    lines = src.splitlines(keepends=True)
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))

    def span(n):
        return starts[n.lineno - 1] + n.col_offset, starts[n.end_lineno - 1] + n.end_col_offset

    def text(n):
        a, b = span(n)
        return src[a:b]

    def in_function(node):
        while node in parent:
            node = parent[node]
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                return True
        return False

    def skipped(node):
        """True for docstrings, annotations, f-strings and error messages (raise ...)."""
        child = node
        while child in parent:
            p = parent[child]
            if isinstance(p, (ast.JoinedStr, ast.Raise)):
                return True
            if slot[child] in ("annotation", "returns", "decorator_list"):
                return True
            child = p
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return isinstance(parent.get(node), ast.Expr)  # docstring
        return False

    def replace(node, new):
        """Edit that puts ``new`` (bytes) in place of ``node``, keeping the same number of lines."""
        a, b = span(node)
        extra = src[a:b].count(b"\n") - new.count(b"\n")
        if extra > 0:
            new = b"(" + new + b"\n" * extra + b")"
        return a, b, new

    def token(first, last, pattern, new):
        """Edit that replaces the operator written between two operands."""
        a, b = span(first)[1], span(last)[0]
        match = re.search(pattern, src[a:b])
        return (a + match.start(), a + match.end(), new) if match else None

    sites = []

    def add(op, node, before, after, edit):
        if edit is not None:
            sites.append(Site(op, node, short(before), short(after), edit))

    def str_context_ok(const):
        p = parent.get(const)
        if isinstance(p, (ast.Compare, ast.Dict, ast.Subscript, ast.List, ast.Tuple, ast.Set)):
            return True
        if isinstance(p, ast.Call) and isinstance(p.func, ast.Attribute) and p.func.attr == "get":
            return True
        if isinstance(p, ast.keyword):
            return p.arg not in ("encoding", "newline", "mode")
        return isinstance(p, (ast.Assign, ast.AnnAssign)) and not in_function(const)

    def is_stringy(expr):
        return isinstance(expr, ast.JoinedStr) or (isinstance(expr, ast.Constant) and isinstance(expr.value, str))

    CMP_TOKEN = rb"not\s+in|is\s+not|\bin\b|\bis\b|<=|>=|==|!=|<|>"
    CMP_NAMES = {ast.In: "in", ast.NotIn: "not in", ast.Is: "is", ast.IsNot: "is not"}
    CMP_NAMES.update(COMPARE)

    for node in ast.walk(tree):
        # ---- statements: SDL ------------------------------------------------
        if isinstance(node, ast.stmt) and in_function(node):
            deletable = (
                (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call))
                or isinstance(node, (ast.Assign, ast.AugAssign, ast.Delete, ast.Raise, ast.Break, ast.Continue))
                or (isinstance(node, ast.AnnAssign) and node.value is not None)
            )
            if deletable:
                a, b = span(node)
                add("SDL", node, ast.unparse(node).splitlines()[0], "pass",
                    (a, b, b"pass" + b"\n" * src[a:b].count(b"\n")))
        if skipped(node):
            continue

        # ---- ROR ------------------------------------------------------------
        if isinstance(node, ast.Compare):
            operands = [node.left] + node.comparators
            for i, old in enumerate(node.ops):
                if type(old) not in CMP_NAMES:
                    continue
                a, b = span(operands[i])[1], span(operands[i + 1])[0]
                match = re.search(CMP_TOKEN, src[a:b])
                if not match or " ".join(match.group().decode().split()) != CMP_NAMES[type(old)]:
                    continue
                if type(old) in COMPARE:
                    new_ops = [COMPARE[n] for n in COMPARE if n is not type(old)]
                else:
                    new_ops = [CMP_NAMES[COMPARE_PAIRS[type(old)]]]
                for new in new_ops:
                    add("ROR", node, CMP_NAMES[type(old)], new, (a + match.start(), a + match.end(), new.encode()))
        # ---- AOR / LOR / UOI(minus) ------------------------------------------
        elif isinstance(node, (ast.BinOp, ast.AugAssign)):
            first, last = (node.left, node.right) if isinstance(node, ast.BinOp) else (node.target, node.value)
            if is_stringy(first) or is_stringy(last):
                continue  # string formatting/concatenation: not arithmetic
            old = type(node.op)
            table = ARITH if old in ARITH else BITWISE if old in BITWISE else {}
            pattern = rb"//|\*\*|[-+*/%&|^]" if isinstance(node, ast.BinOp) else rb"(?:\*\*|//|[-+*/%&|^@])(?==)"
            for new in table:
                if new is not old:
                    edit = token(first, last, pattern, table[new].encode())
                    if edit and src[edit[0]:edit[1]].decode() == table[old]:
                        add("AOR" if table is ARITH else "LOR", node, table[old], table[new], edit)
            if isinstance(node, ast.BinOp) and old in ARITH:
                for operand in (first, last):
                    if isinstance(operand, (ast.Name, ast.Attribute, ast.Subscript, ast.Call)) and not skipped(operand):
                        add("UOI", operand, ast.unparse(operand), "-" + ast.unparse(operand),
                            replace(operand, b"(-(" + text(operand) + b"))"))
        # ---- COR ------------------------------------------------------------
        elif isinstance(node, ast.BoolOp):
            old, new = ("and", "or") if isinstance(node.op, ast.And) else ("or", "and")
            edits = [token(node.values[i], node.values[i + 1], rb"\b" + old.encode() + rb"\b", new.encode())
                     for i in range(len(node.values) - 1)]
            if all(edits):
                # every operator of a chain (a and b and c) changes at once
                lo, hi = edits[0][0], edits[-1][1]
                middle = bytearray(src[lo:hi])
                for a, b, n in reversed(edits):
                    middle[a - lo:b - lo] = n
                add("COR", node, old, new, (lo, hi, bytes(middle)))
        # ---- UOD ------------------------------------------------------------
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.Not, ast.USub)):
            sign = "not " if isinstance(node.op, ast.Not) else "-"
            add("UOD", node, sign + ast.unparse(node.operand), ast.unparse(node.operand),
                replace(node, b"(" + text(node.operand) + b")"))
        # ---- CRP ------------------------------------------------------------
        elif isinstance(node, ast.Constant):
            v, new = node.value, None
            if isinstance(v, bool):
                new = not v
            elif isinstance(v, int):
                new = 1 if v == 0 else 0 if v == 1 else v + 1
            elif isinstance(v, float):
                new = 1.0 if v == 0 else v + 1.0
            elif isinstance(v, str) and v == "":
                new = "x"
            elif isinstance(v, str) and str_context_ok(node):
                new = v + "x"
            if new is not None:
                add("CRP", node, repr(v), repr(new), replace(node, repr(new).encode("utf-8")))
        # ---- IREM -----------------------------------------------------------
        elif isinstance(node, ast.Return) and node.value is not None and in_function(node):
            value = node.value
            if not (isinstance(value, ast.Constant) and value.value is None):
                add("IREM", node, "return " + ast.unparse(value), "return None", replace(value, b"None"))
                numeric = (
                    isinstance(value, (ast.BinOp, ast.UnaryOp))
                    or (isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id in NUMERIC_CALLS)
                    or (isinstance(value, ast.Constant) and isinstance(value.value, (int, float)) and not isinstance(value.value, bool))
                )
                if numeric:
                    add("IREM", node, "return " + ast.unparse(value), "return 0", replace(value, b"0"))
        # ---- IMCD (a call whose result is used; a bare call statement is SDL) ----
        elif isinstance(node, ast.Call):
            name = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", None)
            if name in function_names and not isinstance(parent.get(node), ast.Expr) and in_function(node):
                if node.args and not isinstance(node.args[0], ast.Starred):
                    replacement = node.args[0]
                elif node.keywords and node.keywords[0].arg:
                    replacement = node.keywords[0].value
                else:
                    replacement = None
                new = b"None" if replacement is None else b"(" + text(replacement) + b")"
                add("IMCD", node, ast.unparse(node), "None" if replacement is None else ast.unparse(replacement),
                    replace(node, new))

        # ---- UOI on conditions: if c -> if not c -------------------------------
        conditions = []
        if isinstance(node, (ast.If, ast.While, ast.IfExp, ast.Assert)):
            conditions.append(node.test)
        if isinstance(node, ast.BoolOp):
            conditions.extend(node.values)
        if isinstance(node, ast.comprehension):
            conditions.extend(node.ifs)
        for cond in conditions:
            if isinstance(cond, ast.UnaryOp) and isinstance(cond.op, ast.Not):
                continue  # already negated: that is UOD
            add("UOI", cond, ast.unparse(cond), "not " + ast.unparse(cond),
                replace(cond, b"(not (" + text(cond) + b"))"))
    return sites


def generate_universe(function_names):
    """Every valid first-order mutant of every logic module, in a stable order."""
    universe = []
    for module in MODULES:
        src = (ROOT / "finance_app" / f"{module}.py").read_bytes()
        tree = ast.parse(src)
        seen, used_ids = {src}, Counter()
        for site in collect_sites(tree, function_names, src):
            a, b, new = site.edit
            mutated = src[:a] + new + src[b:]
            try:
                compile(mutated, f"{module}.py", "exec")
            except (SyntaxError, ValueError, RecursionError):
                continue                      # ERROR: syntactically invalid, discarded
            if mutated in seen or mutated.count(b"\n") != src.count(b"\n"):
                continue                      # no behaviour change, or line numbers would move
            seen.add(mutated)
            mid = f"{module}.py:{site.line}:{site.op}:{site.before}-to-{site.after}"
            used_ids[mid] += 1
            if used_ids[mid] > 1:
                mid += f"#{used_ids[mid]}"
            universe.append({"id": mid, "module": module, "line": site.line, "operator": site.op,
                             "before": site.before, "after": site.after,
                             "_source": mutated.decode("utf-8")})
    return universe


def take_sample(universe, total, seed):
    """Deterministic stratified sample: equal share per module, every operator represented."""
    by_module = OrderedDict((m, [u for u in universe if u["module"] == m]) for m in MODULES)
    caps, remaining = {}, total
    for i, (module, items) in enumerate(sorted(by_module.items(), key=lambda kv: len(kv[1]))):
        caps[module] = min(len(items), remaining // (len(by_module) - i))
        remaining -= caps[module]
    chosen = []
    for module, items in by_module.items():
        buckets = {}
        for u in items:
            buckets.setdefault(u["operator"], []).append(u)
        rng = random.Random(f"{seed}:{module}")
        for op in buckets:
            buckets[op].sort(key=lambda u: u["id"])
            rng.shuffle(buckets[op])
        picked = []
        while len(picked) < caps[module]:
            for op in sorted(buckets):
                if buckets[op] and len(picked) < caps[module]:
                    picked.append(buckets[op].pop())
        chosen.extend(picked)
    order = {u["id"]: i for i, u in enumerate(universe)}
    return sorted(chosen, key=lambda u: order[u["id"]])


# --------------------------------------------------------------------------
# 2. Running pytest on one mutant (inside a worker process)
# --------------------------------------------------------------------------
_worker = {}


def source_hash():
    digest = hashlib.sha256()
    for module in MODULES:
        digest.update((ROOT / "finance_app" / f"{module}.py").read_bytes())
    return digest.hexdigest()


def real_source_hash():
    """Hash of the whole finance_app/ tree (used to prove we never modified it)."""
    digest = hashlib.sha256()
    for path in sorted((ROOT / "finance_app").rglob("*.py")):
        digest.update(path.relative_to(ROOT).as_posix().encode() + path.read_bytes())
    return digest.hexdigest()


def init_worker(snapshot, base):
    work = Path(base) / f"w{os.getpid()}"
    shutil.copytree(snapshot, work)
    for name in ("home", "tmp"):
        (work / name).mkdir(exist_ok=True)
    _worker["dir"] = work


def kill_tree(proc):
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    else:
        proc.kill()


def run_pytest(work, ignore, fast, timeout):
    """Run the suite in ``work``. Returns (status, failing test ids, seconds)."""
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=no", "-rfE"]
    if fast:
        cmd.append("-x")
    cmd += [f"--ignore={p}" for p in ignore]
    # APPDATA/HOME point to an empty folder so no test can touch the user's real data file;
    # PYTHONPATH keeps pytest importable (it may live in the real user's site-packages).
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8",
               PYTHONPATH=os.pathsep.join(p for p in sys.path if p and os.path.isabs(p)),
               APPDATA=str(work / "home"), USERPROFILE=str(work / "home"), HOME=str(work / "home"),
               TEMP=str(work / "tmp"), TMP=str(work / "tmp"), TMPDIR=str(work / "tmp"))
    env.pop("FINANCE_DATA_FILE", None)
    env.pop("FINANCE_RATE_URL", None)
    start = time.time()
    proc = subprocess.Popen(cmd, cwd=work, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        out, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_tree(proc)
        proc.communicate()
        return "TIMEOUT", [], time.time() - start
    seconds = time.time() - start
    text = out.decode("utf-8", errors="replace")
    failing = []
    for line in text.splitlines():
        match = re.match(r"(FAILED|ERROR) (\S+)", line)
        if match and match.group(2) not in failing:
            failing.append(match.group(2).replace("\\", "/"))
    if proc.returncode == 0:
        return "SURVIVED", [], seconds
    if proc.returncode in (1, 2):
        return "KILLED", failing or ["(collection error)"], seconds
    return "ERROR", [text[-300:]], seconds


def run_mutant(task):
    """task = (id, module, mutated source or None for control, ignore list, fast, timeout)"""
    mid, module, source, ignore, fast, timeout = task
    work = _worker["dir"]
    target = work / "finance_app" / f"{module}.py"
    original = target.read_bytes()
    try:
        if source is not None:
            target.write_bytes(source.encode("utf-8"))
        shutil.rmtree(work / "finance_app" / "__pycache__", ignore_errors=True)
        status, failing, seconds = run_pytest(work, ignore, fast, timeout)
    finally:
        target.write_bytes(original)
    return mid, {"status": status, "killers": failing, "killer": failing[0] if failing else None,
                 "seconds": round(seconds, 2)}


# --------------------------------------------------------------------------
# 3. Orchestration, results file, summary
# --------------------------------------------------------------------------
def load_results():
    if RESULTS.exists():
        return json.loads(RESULTS.read_text(encoding="utf-8"))
    return None


def save_results(data):
    OUT.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def make_snapshot(base):
    snapshot = Path(base) / "snapshot"
    snapshot.mkdir()
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache", "htmlcov")
    shutil.copytree(ROOT / "finance_app", snapshot / "finance_app", ignore=ignore)
    shutil.copytree(ROOT / "tests", snapshot / "tests", ignore=ignore)
    # design tests import the helper modules in tools/ and may read docs/design/*.json
    shutil.copytree(ROOT / "tools", snapshot / "tools", ignore=ignore)
    if (ROOT / "docs" / "design").exists():
        shutil.copytree(ROOT / "docs" / "design", snapshot / "docs" / "design", ignore=ignore)
    for name in ("pytest.ini", ".coveragerc"):
        if (ROOT / name).exists():
            shutil.copy(ROOT / name, snapshot / name)
    return snapshot


def run_tasks(tasks, snapshot, base, workers):
    results, started = {}, time.time()
    with multiprocessing.Pool(workers, init_worker, (str(snapshot), str(base))) as pool:
        for n, (mid, result) in enumerate(pool.imap_unordered(run_mutant, tasks), 1):
            results[mid] = result
            if n % 20 == 0 or n == len(tasks):
                print(f"  {n}/{len(tasks)} done ({time.time() - started:.0f}s)", flush=True)
    return results


def is_dead(result):
    return result is not None and result["status"] in ("KILLED", "TIMEOUT")


def current_status(mutant, phase):
    """Status of a mutant in a phase; 'after' inherits kills from 'before'."""
    result = mutant.get("run_" + phase)
    if phase == "after" and (result is None or result["status"] == "SURVIVED"):
        before = mutant.get("run_before")
        if is_dead(before):
            return before["status"]
    return result["status"] if result else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--phase", choices=["before", "after"], default="before",
                    help="before: all tests except the killers file; after: all tests (survivors only)")
    ap.add_argument("--include-design", action="store_true", help="same as --phase after")
    ap.add_argument("--modules", help="comma separated, e.g. account,manager")
    ap.add_argument("--only", help="only mutants whose id contains this text")
    ap.add_argument("--rerun-survivors", action="store_true", help="retest mutants that survived in this phase")
    ap.add_argument("--rerun-all", action="store_true", help="retest every mutant of the phase")
    ap.add_argument("--sample", type=int, default=250, help="size of the deterministic sample (0 = all mutants)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--regenerate", action="store_true", help="draw a new sample and clear results")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--timeout", type=float, help="seconds per mutant before it counts as TIMEOUT (default 30)")
    ap.add_argument("--fast", action="store_true", help="stop at the first failing test (-x); records only one killer")
    ap.add_argument("--summary", action="store_true", help="only rebuild summary.json")
    args = ap.parse_args()
    phase = "after" if args.include_design else args.phase

    if args.summary:
        write_summary(load_results())
        return

    data = load_results()
    stale = data is not None and data.get("source_hash") != source_hash()
    if stale and not args.regenerate:
        sys.exit("finance_app changed since results.json was made: run with --regenerate")
    if data is None or args.regenerate:
        print("Generating mutants ...", flush=True)
        universe = generate_universe(project_function_names())
        sample = universe if args.sample == 0 else take_sample(universe, args.sample, args.seed)
        data = {"source_hash": source_hash(), "seed": args.seed, "universe": len(universe),
                "sampled": len(sample) < len(universe), "seconds": {"before": 0, "after": 0},
                "mutants": [{k: v for k, v in u.items() if k != "_source"} for u in sample]}
        print(f"  universe {len(universe)} valid mutants, sample {len(sample)}")
        save_results(data)

    mutants = data["mutants"]
    wanted = [m for m in mutants
              if (not args.modules or m["module"] in args.modules.split(","))
              and (not args.only or args.only in m["id"])]
    if phase == "before":
        todo = [m for m in wanted if args.rerun_all or m.get("run_before") is None
                or (args.rerun_survivors and m["run_before"]["status"] == "SURVIVED")]
    else:  # after: only what the BEFORE run could not kill
        todo = [m for m in wanted if not is_dead(m.get("run_before")) and m.get("run_before") is not None
                and (args.rerun_all or m.get("run_after") is None
                     or (args.rerun_survivors and m["run_after"]["status"] == "SURVIVED"))]
    if not todo:
        print("Nothing to run.")
        write_summary(data)
        return

    killers_present = (ROOT / KILLERS_FILE).exists()
    ignore = [KILLERS_FILE] if phase == "before" else []
    needed = sorted({m["module"] for m in todo})
    wanted_ids = {m["id"] for m in todo}
    sources = {u["id"]: u["_source"] for u in generate_universe(project_function_names())
               if u["id"] in wanted_ids}
    missing = wanted_ids - set(sources)
    if missing:
        sys.exit(f"{len(missing)} mutants cannot be regenerated; use --regenerate")

    base = tempfile.mkdtemp(prefix="mutate_")
    atexit.register(shutil.rmtree, base, ignore_errors=True)
    started = time.time()
    try:
        snapshot = make_snapshot(base)
        print(f"Phase {phase}: {len(todo)} mutants, {args.workers} workers, "
              f"killers file {'ignored' if ignore else ('included' if killers_present else 'absent')}")
        timeout = args.timeout or 30.0
        # control runs: the unmutated (but ast.unparse'd) modules must pass every test
        controls = [(f"control:{m}", m, None, ignore, False, timeout) for m in needed]
        tasks = controls + [(m["id"], m["module"], sources[m["id"]], ignore, args.fast, timeout) for m in todo]
        results = run_tasks(tasks, snapshot, base, args.workers)
        bad = {k: v for k, v in results.items() if k.startswith("control:") and v["status"] != "SURVIVED"}
        if bad:
            sys.exit(f"Control run failed (tests do not pass on the unmutated code): {bad}")
        results = {k: v for k, v in results.items() if not k.startswith("control:")}
        print(f"  control runs passed; mean seconds per mutant {sum(r['seconds'] for r in results.values()) / len(results):.1f}")
    finally:
        shutil.rmtree(base, ignore_errors=True)

    by_id = {m["id"]: m for m in mutants}
    for mid, result in results.items():
        by_id[mid]["run_" + phase] = result
    data["seconds"][phase] = round(data["seconds"].get(phase, 0) + time.time() - started, 1)
    data["workers"] = args.workers
    save_results(data)
    write_summary(data)


# --------------------------------------------------------------------------
def load_analysis():
    return json.loads(ANALYSIS.read_text(encoding="utf-8")) if ANALYSIS.exists() else {}


def count_killer_tests():
    path = ROOT / KILLERS_FILE
    if not path.exists():
        return 0
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return sum(isinstance(n, ast.FunctionDef) and n.name.startswith("test_")
               for n in ast.walk(tree))


def technique_of(test_id):
    name = test_id.split("::")[0].split("/")[-1]
    match = re.match(r"test_design_(\w+)\.py", name)
    if match:
        return "killer" if match.group(1) == "mutation_killers" else match.group(1)
    return name.replace("test_", "").replace(".py", "")   # basics, scenarios, ...


def score_block(mutants, phase, analysis):
    total = len(mutants)
    status = [current_status(m, phase) for m in mutants]
    equivalent = sum(1 for m in mutants if analysis.get(m["id"], {}).get("class") == "equivalent"
                     and current_status(m, phase) == "SURVIVED")
    killed = status.count("KILLED")
    timeout = status.count("TIMEOUT")
    survived = status.count("SURVIVED")
    denominator = total - equivalent
    return {"generated": total, "killed": killed, "timeout": timeout, "survived": survived,
            "not_run": status.count(None), "equivalent": equivalent,
            "score": round((killed + timeout) / denominator, 4) if denominator else None}


def write_summary(data):
    if data is None:
        sys.exit("no results.json yet")
    analysis, mutants = load_analysis(), data["mutants"]
    has_after = any(m.get("run_after") for m in mutants)
    summary = {
        "sampled": data["sampled"], "universe": data["universe"], "sample_size": len(mutants),
        "seed": data["seed"],
        "score_formula": "(killed + timeout) / (generated - equivalent)",
        "before": score_block(mutants, "before", analysis),
        "after": score_block(mutants, "after", analysis) if has_after else None,
        "by_operator": {}, "by_module": {},
    }
    for key, field, names in (("by_operator", "operator", OPERATORS), ("by_module", "module", MODULES)):
        for name in names:
            group = [m for m in mutants if m[field] == name]
            if group:
                summary[key][name] = {"before": score_block(group, "before", analysis),
                                      "after": score_block(group, "after", analysis) if has_after else None}
    # credit: which test files killed mutants in the BEFORE run (the run records every failing test)
    credit_any, credit_only = Counter(), Counter()
    for m in mutants:
        before = m.get("run_before")
        if is_dead(before) and before["killers"]:
            techniques = {technique_of(t) for t in before["killers"]}
            credit_any.update(techniques)
            if len(techniques) == 1:
                credit_only.update(techniques)
    summary["design_credit"] = dict(credit_any)   # mutants each test file kills (a mutant may count for several)
    summary["design_credit_exclusive"] = dict(credit_only)   # killed by that file alone
    newly = [m for m in mutants if m.get("run_after") and m["run_after"]["status"] in ("KILLED", "TIMEOUT")
             and not is_dead(m.get("run_before"))]
    summary["killed_only_by_added_killers"] = len(newly)
    summary["equivalent"] = [{"id": mid, "reason": a["reason"]} for mid, a in analysis.items()
                             if a.get("class") == "equivalent"]
    summary["not_worth_it"] = [{"id": mid, "reason": a["reason"]} for mid, a in analysis.items()
                               if a.get("class") == "not-worth-it"]
    summary["killers_added"] = count_killer_tests()
    summary["seconds"] = data["seconds"]
    summary["source_hash"] = data["source_hash"]
    SUMMARY.write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    for name in ("before", "after"):
        if summary[name]:
            b = summary[name]
            print(f"{name.upper()}: generated {b['generated']} killed {b['killed']} timeout {b['timeout']} "
                  f"survived {b['survived']} equivalent {b['equivalent']} score {b['score']}")


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
