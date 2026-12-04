"""Render a Markdown file to a printable PDF (Markdown -> HTML -> WeasyPrint).

Usage (docs env, separate from the experiment env):
    conda run -n fcr-docs python scripts/build_pdf.py docs/GUIDE.md docs/GUIDE.pdf
"""
import sys
from pathlib import Path

import markdown
from pygments.formatters import HtmlFormatter
from weasyprint import HTML

CSS = """
@page { size: A4; margin: 18mm 16mm 18mm 16mm;
        @bottom-center { content: "AI Evaluation for OSINT in Post-Truth Reality · FCR guide · page " counter(page) " of " counter(pages);
                         font-size: 8pt; color: #777; } }
body { font-family: Charter, "Iowan Old Style", Georgia, serif; font-size: 10.8pt; line-height: 1.55;
       color: #1d1d1f; }
p { margin: 0 0 8pt; text-align: left; hyphens: auto; }
h1, h2, h3 { font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; color: #111; font-weight: 600; }
h1 { font-size: 19pt; margin: 0 0 6pt; line-height: 1.25; }
h2 { font-size: 13.5pt; margin: 20pt 0 6pt; page-break-after: avoid; }
h3 { font-size: 11pt; margin: 14pt 0 4pt; color: #333; page-break-after: avoid; }
h1 + p em { color: #555; }
p, li { orphans: 3; widows: 3; }
hr { border: none; margin: 4pt 0; }
table { border-collapse: collapse; width: 100%; margin: 6pt 0 12pt; font-size: 8.5pt;
        font-family: "Helvetica Neue", Helvetica, Arial, sans-serif;
        page-break-inside: auto; }
th, td { border: 1px solid #d0d0d0; padding: 3pt 5pt; vertical-align: top; text-align: left; }
th { background: #f4f4f6; font-weight: 600; }
tr { page-break-inside: avoid; }
code { font-family: Menlo, "SF Mono", Consolas, monospace; font-size: 8.5pt; background: #f4f4f6;
       padding: 0 2pt; border-radius: 2pt; }
pre { background: #f6f6f8; border: 1px solid #e2e2e6; border-radius: 4pt; padding: 6pt 8pt;
      font-size: 7.8pt; line-height: 1.35; white-space: pre-wrap; word-wrap: break-word;
      page-break-inside: avoid; }
pre code { background: none; padding: 0; font-size: inherit; }
img { max-width: 100%; max-height: 95mm; display: block; margin: 6pt auto; }
.caption, img + em { font-size: 8.5pt; color: #555; }
strong { color: #000; }
"""

HIGHLIGHT_BOX = """
.highlight { background: #f8f8fa; border: 1px solid #e2e2e6; border-radius: 4pt; margin: 6pt 0 10pt;
             page-break-inside: avoid; }
.highlight pre { background: none; border: none; margin: 0; }
img.formula { max-height: 18mm; margin: 4pt 0 4pt 12pt; display: block; }
"""


def build(src: Path, out: Path) -> None:
    text = src.read_text()
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists", "codehilite"],
                             extension_configs={"codehilite": {"guess_lang": False, "css_class": "highlight"}})
    colors = HtmlFormatter(style="friendly").get_style_defs(".highlight")   # Python syntax colors
    html = (f"<!doctype html><html><head><meta charset='utf-8'><style>{CSS}\n{colors}\n{HIGHLIGHT_BOX}</style>"
            f"</head><body>{body}</body></html>")
    HTML(string=html, base_url=str(src.parent)).write_pdf(out)
    print(f"wrote {out} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
