"""Turn docs/EXPLANATION.md into a styled PDF (Finance_Manager_Explanation.pdf).

Usage:  python tools/build_explanation_pdf.py
Needs: markdown-it-py, pygments, and Chrome or Edge for the PDF step.
"""
import html
import json
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

from markdown_it import MarkdownIt
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import TextLexer, get_lexer_by_name
from pygments.util import ClassNotFound

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
SOURCE = DOCS / "EXPLANATION.md"
OUT = ROOT / "Finance_Manager_Explanation.pdf"
BROWSERS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]
FORMATTER = HtmlFormatter(nowrap=True, style="monokai")


def highlight_code(code, lang, _attrs):
    try:
        lexer = get_lexer_by_name(lang) if lang else TextLexer()
    except ClassNotFound:
        lexer = TextLexer()
    body = highlight(code, lexer, FORMATTER)
    return f'<pre class="code"><code>{body}</code></pre>'


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"<[^>]+>", "", text).lower()).strip("-")


def add_anchors(page_html):
    """Give every h2/h3 an id and return (html, toc entries)."""
    toc = []
    seen = set()

    def repl(match):
        level, inner = match.group(1), match.group(2)
        plain = html.unescape(re.sub(r"<[^>]+>", "", inner))
        anchor = slug(plain) or "section"
        while anchor in seen:
            anchor += "-x"
        seen.add(anchor)
        if level == "2":
            toc.append((anchor, plain))
        return f'<h{level} id="{anchor}">{inner}</h{level}>'

    return re.sub(r"<h([23])>(.*?)</h\1>", repl, page_html, flags=re.S), toc


def main():
    markdown = SOURCE.read_text(encoding="utf-8")
    title_match = re.match(r"#\s+(.+)", markdown)
    title = title_match.group(1).strip() if title_match else "Project explanation"
    markdown = re.sub(r"\A#\s+.+\n", "", markdown, count=1)  # the cover page carries the title

    parser = MarkdownIt("commonmark", {"highlight": highlight_code}).enable("table")
    body = parser.render(markdown)
    body, toc = add_anchors(body)
    # question / answer paragraphs become callout cards
    body = re.sub(r"<p>(<strong>(?:Likely question|Teacher question|Question|Q)[^<]*</strong>.*?)</p>", r'<p class="qa">\1</p>', body, flags=re.S)
    body = body.replace("<table>", '<div class="tw"><table>').replace("</table>", "</table></div>")

    stats = ""
    results_file = DOCS / "results.json"
    if results_file.exists():
        r = json.loads(results_file.read_text(encoding="utf-8"))
        t, c = r["tests"], r["coverage"]
        stats = "".join(
            f'<div class="stat"><b>{v}</b><span>{k}</span></div>'
            for k, v in [("tests", t["total"]), ("passed", t["passed"]), ("skipped / xfail", t["skipped"] + t["xfailed"]), ("failed", t["failed"]), ("logic coverage", f"{round(c['percent'])}%")]
        )
    toc_html = "".join(f'<li><a href="#{a}">{html.escape(t)}</a></li>' for a, t in toc)

    page = TEMPLATE.format(
        title=html.escape(title), stats=stats, toc=toc_html, body=body,
        pygments=FORMATTER.get_style_defs("pre.code"), today=date.today().strftime("%d %B %Y"),
    )
    source = DOCS / "explanation.html"
    source.write_text(page, encoding="utf-8")
    browser = next((b for b in BROWSERS if os.path.exists(b)), None)
    if not browser:
        sys.exit("No Chrome/Edge found: open docs/explanation.html and print it to PDF.")
    subprocess.run(
        [browser, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={OUT}", source.as_uri()],
        check=True, capture_output=True, timeout=180,
    )
    print("written", OUT)


TEMPLATE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{title}</title>
<style>
  @page {{ size: A4; margin: 17mm 15mm 18mm; @bottom-center {{ content: counter(page); font: 9pt "Segoe UI", Arial; color: #8E8E93; }} }}
  @page :first {{ margin: 0; @bottom-center {{ content: none; }} }}
  :root {{ --ink:#1D1D1F; --blue:#007AFF; --blued:#0058B8; --tint:#E3F0FF; --muted:#6E6E73; --line:#E5E5EA; --bg:#F5F5F7; --green:#248A3D; --orange:#C25700; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: "Segoe UI", Arial, sans-serif; color: var(--ink); font-size: 10.3pt; line-height: 1.5; margin: 0; }}
  .cover {{ height: 297mm; background: var(--ink); color: #fff; padding: 38mm 22mm; page-break-after: always; position: relative; }}
  .cover .kicker {{ color: #0A84FF; font-weight: 600; letter-spacing: 1px; text-transform: uppercase; font-size: 10pt; }}
  .cover h1 {{ font-size: 40pt; line-height: 1.08; margin: 10px 0 16px; letter-spacing: -1px; max-width: 150mm; }}
  .cover p {{ color: #A1A1A6; font-size: 13pt; margin: 4px 0; max-width: 140mm; }}
  .cover .names {{ color: #fff; font-size: 17pt; font-weight: 600; margin-top: 22px; }}
  .cover .stats {{ position: absolute; left: 22mm; right: 22mm; bottom: 26mm; display: flex; gap: 10px; }}
  .stat {{ flex: 1; background: #2C2C2E; border-radius: 14px; padding: 12px 8px; text-align: center; }}
  .stat b {{ display: block; font-size: 22pt; color: #fff; }} .stat span {{ font-size: 8.5pt; color: #A1A1A6; }}
  .toc {{ page-break-after: always; }}
  .toc h2 {{ break-before: auto; border: 0; font-size: 24pt; }}
  .toc ol {{ list-style: none; margin: 14px 0; padding: 0; counter-reset: t; }}
  .toc li {{ counter-increment: t; padding: 9px 0; border-bottom: 1px solid var(--line); font-size: 12pt; }}
  .toc li::before {{ content: counter(t); display: inline-block; width: 28px; height: 28px; line-height: 28px; text-align: center; border-radius: 50%; background: var(--tint); color: var(--blued); font-weight: 600; font-size: 10pt; margin-right: 12px; }}
  .toc a {{ color: var(--ink); text-decoration: none; }}
  h2 {{ break-after: avoid; font-size: 20pt; margin: 30px 0 10px; padding-bottom: 6px; border-bottom: 2px solid var(--blue); letter-spacing: -0.3px; }}
  h3 {{ font-size: 13pt; margin: 18px 0 5px; color: var(--blued); break-after: avoid; }}
  h4 {{ font-size: 11pt; margin: 12px 0 3px; break-after: avoid; }}
  p {{ margin: 5px 0 8px; orphans: 3; widows: 3; }}
  a {{ color: var(--blued); }}
  ul, ol {{ margin: 4px 0 9px 20px; padding: 0; }} li {{ margin: 2px 0; }}
  code {{ font-family: Consolas, "Courier New", monospace; font-size: 9pt; background: var(--bg); border: 1px solid var(--line); padding: 0 4px; border-radius: 4px; color: #3A3A3C; }}
  pre.code {{ background: var(--ink); color: #F8F8F2; padding: 10px 13px; border-radius: 10px; margin: 6px 0 12px; white-space: pre-wrap; word-break: break-word; break-inside: avoid; line-height: 1.38; }}
  pre.code code {{ background: none; border: 0; color: inherit; padding: 0; font-size: 8.6pt; }}
  .tw {{ margin: 6px 0 12px; border: 1px solid var(--line); border-radius: 10px; overflow: hidden; }}
  table {{ border-collapse: collapse; width: 100%; font-size: 9.2pt; }}
  th {{ background: var(--bg); color: var(--muted); text-align: left; padding: 6px 8px; font-weight: 600; border-bottom: 1px solid var(--line); }}
  td {{ padding: 5px 8px; border-bottom: 1px solid var(--line); vertical-align: top; }}
  tr {{ break-inside: avoid; }} tr:last-child td {{ border-bottom: 0; }}
  blockquote {{ margin: 8px 0; padding: 8px 14px; background: var(--tint); border-radius: 10px; color: #1D3557; break-inside: avoid; }}
  blockquote p {{ margin: 2px 0; }}
  p.qa {{ background: #FFF6E5; border-radius: 10px; padding: 8px 14px; margin: 8px 0; break-inside: avoid; }}
  hr {{ display: none; }}
  strong {{ font-weight: 600; }}
  {pygments}
</style></head><body>
<section class="cover">
  <div class="kicker">Software Testing &middot; Presentation 1</div>
  <h1>{title}</h1>
  <p>Explanation of the application, the Pytest features we used, and our 15-minute presentation script.</p>
  <p class="names">Ahsan &amp; Hareem</p>
  <p>{today}</p>
  <div class="stats">{stats}</div>
</section>
<section class="toc"><h2>Contents</h2><ol>{toc}</ol></section>
{body}
</body></html>
"""

if __name__ == "__main__":
    main()
