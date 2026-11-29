#!/usr/bin/env python3
"""Converte rascunhos Markdown do blog T4U4T em PDF editorial com marca d'água.

Uso:
  python3 render_pdf.py <arquivo1.md> [<arquivo2.md> ...] [-o saida.pdf]
"""

from __future__ import annotations

import argparse
import html
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
PREVIEWS_DIR = ROOT_DIR / ".previews"

CATEGORY_LABELS = {
    "opinioes": "Opiniões",
    "hipoteses": "Hipóteses & Artigos",
    "tutoriais": "Tutoriais",
    "recomendacoes": "Recomendações",
}


def find_chromium() -> str:
    candidates: list[Path] = []
    hermes_tools = Path.home() / ".hermes" / "tools"
    if hermes_tools.exists():
        for d in sorted(hermes_tools.glob("chromium-*"), reverse=True):
            candidates.append(d / "chrome-linux64" / "chrome")

    for bin_name in ("google-chrome", "chromium", "chromium-browser"):
        found = shutil.which(bin_name)
        if found:
            candidates.append(Path(found))

    for c in candidates:
        if c.exists() and c.is_file():
            return str(c)

    sys.exit("Erro: nenhum binário do Chromium/Chrome encontrado para gerar PDF.")


def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.DOTALL)
    if not match:
        return {}, text
    raw_fm, body = match.group(1), match.group(2)
    meta: dict[str, str] = {}
    for line in raw_fm.splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        meta[k.strip()] = v.strip().strip('"').strip("'")
    return meta, body


def format_inline(text: str) -> str:
    # Preserva trechos de código inline antes de escapar HTML
    code_tokens: list[str] = []

    def _save_code(m: re.Match[str]) -> str:
        code_tokens.append(f"<code>{html.escape(m.group(1))}</code>")
        return f"\x00CODE{len(code_tokens) - 1}\x00"

    text = re.sub(r"`([^`]+)`", _save_code, text)

    # Links Markdown [texto](url)
    link_tokens: list[str] = []

    def _save_link(m: re.Match[str]) -> str:
        label = format_inline_basic(html.escape(m.group(1)))
        url = html.escape(m.group(2), quote=True)
        link_tokens.append(f'<a href="{url}">{label}</a>')
        return f"\x00LINK{len(link_tokens) - 1}\x00"

    text = re.sub(r"\[([^\]]+)\]\((https?://[^\s\)]+)\)", _save_link, text)
    text = format_inline_basic(html.escape(text))

    for idx, tok in enumerate(link_tokens):
        text = text.replace(f"\x00LINK{idx}\x00", tok)
    for idx, tok in enumerate(code_tokens):
        text = text.replace(f"\x00CODE{idx}\x00", tok)
    return text


def format_inline_basic(escaped: str) -> str:
    # ==destaque== (Goldmark mark)
    escaped = re.sub(r"==(.+?)==", r"<mark>\1</mark>", escaped)
    # **negrito**
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    # *itálico*
    escaped = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<em>\1</em>", escaped)
    return escaped


def md_to_html(md_body: str) -> str:
    lines = md_body.splitlines()
    out: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # Bloco de código ```
        if stripped.startswith("```"):
            lang = html.escape(stripped[3:].strip())
            code_lines: list[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(html.escape(lines[i]))
                i += 1
            i += 1
            cls = f' class="language-{lang}"' if lang else ""
            out.append(f"<pre><code{cls}>" + "\n".join(code_lines) + "</code></pre>")
            continue

        # Linha horizontal
        if re.match(r"^[-*_]{3,}$", stripped):
            out.append("<hr>")
            i += 1
            continue

        # Cabeçalhos
        h_match = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if h_match:
            level = len(h_match.group(1))
            content = format_inline(h_match.group(2).strip())
            out.append(f"<h{level}>{content}</h{level}>")
            i += 1
            continue

        # Blockquote
        if stripped.startswith(">"):
            bq_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                bq_lines.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append(f"<blockquote><p>{format_inline(' '.join(bq_lines))}</p></blockquote>")
            continue

        # Lista não ordenada
        if re.match(r"^[-*]\s+", stripped):
            items: list[str] = []
            while i < n and re.match(r"^[-*]\s+", lines[i].strip()):
                item_txt = re.sub(r"^[-*]\s+", "", lines[i].strip())
                items.append(f"<li>{format_inline(item_txt)}</li>")
                i += 1
            out.append("<ul>\n" + "\n".join(items) + "\n</ul>")
            continue

        # Lista ordenada
        if re.match(r"^\d+\.\s+", stripped):
            items = []
            while i < n and re.match(r"^\d+\.\s+", lines[i].strip()):
                item_txt = re.sub(r"^\d+\.\s+", "", lines[i].strip())
                items.append(f"<li>{format_inline(item_txt)}</li>")
                i += 1
            out.append("<ol>\n" + "\n".join(items) + "\n</ol>")
            continue

        # Parágrafo
        para_lines: list[str] = [stripped]
        i += 1
        while i < n:
            nxt = lines[i].strip()
            if (
                not nxt
                or nxt.startswith("#")
                or nxt.startswith(">")
                or nxt.startswith("```")
                or re.match(r"^[-*_]{3,}$", nxt)
                or re.match(r"^[-*]\s+", nxt)
                or re.match(r"^\d+\.\s+", nxt)
            ):
                break
            para_lines.append(nxt)
            i += 1
        out.append(f"<p>{format_inline(' '.join(para_lines))}</p>")

    return "\n".join(out)


def format_date_pt(raw_date: str) -> str:
    if not raw_date:
        return datetime.now().strftime("%d/%m/%Y")
    try:
        dt = datetime.fromisoformat(raw_date)
        return dt.strftime("%d/%m/%Y · %H:%M")
    except ValueError:
        return raw_date


def render_article_section(md_path: Path, is_first: bool) -> str:
    raw = md_path.read_text(encoding="utf-8")
    meta, body = parse_frontmatter(raw)
    category_key = md_path.parent.name
    category_label = CATEGORY_LABELS.get(category_key, category_key.capitalize())

    title = html.escape(meta.get("title", md_path.stem))
    desc = html.escape(meta.get("description", ""))
    date_str = html.escape(format_date_pt(meta.get("date", "")))
    is_draft = meta.get("draft", "true").lower() == "true"
    status_badge = "RASCUNHO · AGUARDANDO APROVAÇÃO" if is_draft else "PUBLICADO"

    body_html = md_to_html(body)
    page_break = "" if is_first else ' style="page-break-before: always;"'

    desc_html = f'<p class="article-desc">{desc}</p>' if desc else ""
    return f"""
    <article class="article"{page_break}>
      <header class="brand-bar">
        <div class="brand-logo">T4U4T<span class="dot">.</span></div>
        <div class="brand-meta">blog.t4u4t.site &nbsp;·&nbsp; {status_badge}</div>
      </header>

      <div class="article-head">
        <div class="pill-row">
          <span class="cat-pill">{html.escape(category_label.upper())}</span>
          <span class="date-meta">{date_str}</span>
        </div>
        <h1>{title}</h1>
        {desc_html}
      </div>

      <div class="prose">
        {body_html}
      </div>

      <div class="end-mark" aria-hidden="true">T4U4T</div>
    </article>
    """


def build_html_document(md_files: list[Path]) -> str:
    sections = "\n".join(render_article_section(p, idx == 0) for idx, p in enumerate(md_files))
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <title>Prévia T4U4T</title>
  <style>
    @page {{
      size: A4;
      margin: 20mm 18mm 20mm 18mm;
    }}
    * {{
      box-sizing: border-box;
      margin: 0;
    }}
    :root {{
      --bg: #ffffff;
      --fg: #111113;
      --body-fg: #1e1f24;
      --mut: #52545e;
      --line: #dedcd3;
      --accent: #8839ef;
      --accent-soft: rgba(136, 57, 239, 0.07);
      --accent-border: rgba(136, 57, 239, 0.28);
      --mark-bg: rgba(136, 57, 239, 0.14);
      --mark-fg: #2b0d57;
      --mark-line: rgba(136, 57, 239, 0.36);
      --display: "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      --body: "Source Serif 4", Georgia, "Times New Roman", serif;
    }}
    body {{
      background: var(--bg);
      color: var(--body-fg);
      font-family: var(--body);
      font-size: 10.6pt;
      line-height: 1.68;
      -webkit-print-color-adjust: exact;
      print-color-adjust: exact;
    }}
    /* Marca d'água fixa em todas as folhas */
    .watermark {{
      position: fixed;
      inset: 0;
      display: flex;
      align-items: center;
      justify-content: center;
      pointer-events: none;
      z-index: 0;
    }}
    .watermark span {{
      font-family: var(--display);
      font-weight: 800;
      font-size: 86pt;
      letter-spacing: 0.08em;
      color: rgba(136, 57, 239, 0.035);
      -webkit-text-stroke: 1.4px rgba(136, 57, 239, 0.085);
      transform: rotate(-32deg);
      user-select: none;
      white-space: nowrap;
    }}
    .article {{
      position: relative;
      z-index: 1;
    }}
    .brand-bar {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding-bottom: 8pt;
      margin-bottom: 18pt;
      border-bottom: 1px solid var(--line);
    }}
    .brand-logo {{
      font-family: var(--display);
      font-weight: 800;
      font-size: 15pt;
      letter-spacing: -0.04em;
      color: var(--fg);
    }}
    .brand-logo .dot {{
      color: var(--accent);
    }}
    .brand-meta {{
      font-family: var(--display);
      font-size: 7.4pt;
      letter-spacing: 0.06em;
      color: var(--mut);
    }}
    .article-head {{
      padding-bottom: 14pt;
      margin-bottom: 16pt;
      border-bottom: 1.5px solid var(--line);
    }}
    .pill-row {{
      display: flex;
      align-items: center;
      gap: 10pt;
      margin-bottom: 8pt;
      font-family: var(--display);
      font-size: 7.5pt;
    }}
    .cat-pill {{
      background: var(--accent-soft);
      color: var(--accent);
      border: 1px solid var(--accent-border);
      padding: 2pt 7pt;
      border-radius: 999px;
      font-weight: 700;
      letter-spacing: 0.06em;
    }}
    .date-meta {{
      color: var(--mut);
    }}
    h1 {{
      font-family: var(--display);
      font-weight: 800;
      font-size: 20pt;
      line-height: 1.15;
      letter-spacing: -0.04em;
      color: var(--fg);
      margin-bottom: 8pt;
    }}
    .article-desc {{
      font-family: var(--body);
      font-style: italic;
      font-size: 10.5pt;
      line-height: 1.5;
      color: var(--mut);
    }}
    .prose > * + * {{
      margin-top: 9pt;
    }}
    .prose h2 {{
      font-family: var(--display);
      font-weight: 700;
      font-size: 13.5pt;
      letter-spacing: -0.03em;
      color: var(--fg);
      margin-top: 18pt;
      margin-bottom: 6pt;
      padding-bottom: 3pt;
      border-bottom: 1px solid var(--line);
      break-after: avoid;
      page-break-after: avoid;
    }}
    .prose h3 {{
      font-family: var(--display);
      font-weight: 700;
      font-size: 11pt;
      letter-spacing: -0.02em;
      color: var(--fg);
      margin-top: 14pt;
      margin-bottom: 4pt;
      break-after: avoid;
      page-break-after: avoid;
    }}
    .prose h4 {{
      font-family: var(--display);
      font-weight: 700;
      font-size: 10pt;
      color: var(--accent);
      margin-top: 12pt;
      margin-bottom: 3pt;
      break-after: avoid;
      page-break-after: avoid;
    }}
    .prose p {{
      text-align: justify;
      hyphens: auto;
    }}
    .prose strong {{
      color: var(--fg);
      font-weight: 700;
    }}
    .prose mark {{
      background: var(--mark-bg);
      color: var(--mark-fg);
      border-bottom: 1px solid var(--mark-line);
      padding: 0.5pt 2.5pt;
      border-radius: 2pt;
      -webkit-box-decoration-break: clone;
      box-decoration-break: clone;
    }}
    .prose ul, .prose ol {{
      padding-left: 16pt;
    }}
    .prose li + li {{
      margin-top: 4pt;
    }}
    .prose li::marker {{
      color: var(--accent);
      font-weight: 700;
    }}
    .prose a {{
      color: var(--fg);
      text-decoration: none;
      border-bottom: 1px solid var(--accent);
    }}
    .prose blockquote {{
      border-left: 2.5pt solid var(--accent);
      background: var(--accent-soft);
      padding: 7pt 11pt;
      border-radius: 0 4pt 4pt 0;
      font-style: italic;
      break-inside: avoid;
    }}
    .prose code {{
      font-family: var(--display);
      font-size: 8.8pt;
      background: rgba(17, 17, 19, 0.06);
      padding: 1pt 3.5pt;
      border-radius: 2.5pt;
    }}
    .prose pre {{
      background: #f3f2ec;
      border: 1px solid var(--line);
      padding: 8pt 10pt;
      border-radius: 4pt;
      font-size: 8.5pt;
      line-height: 1.45;
      white-space: pre-wrap;
      break-inside: avoid;
    }}
    .prose pre code {{
      background: none;
      padding: 0;
    }}
    .prose hr {{
      border: 0;
      border-top: 1px solid var(--line);
      margin: 14pt 0;
    }}
    .end-mark {{
      margin-top: 26pt;
      padding-top: 8pt;
      font-family: var(--display);
      font-weight: 800;
      font-size: 28pt;
      letter-spacing: 0.08em;
      text-align: center;
      color: transparent;
      -webkit-text-stroke: 1px #c8c5ba;
    }}
  </style>
</head>
<body>
  <div class="watermark" aria-hidden="true"><span>T4U4T</span></div>
  {sections}
</body>
</html>
"""


def render_pdf(md_files: list[Path], output_pdf: Path) -> Path:
    chrome = find_chromium()
    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    html_content = build_html_document(md_files)

    with tempfile.NamedTemporaryFile("w", suffix=".html", encoding="utf-8", delete=False) as tmp:
        tmp.write(html_content)
        tmp_html = Path(tmp.name)

    try:
        cmd = [
            chrome,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--no-pdf-header-footer",
            f"--print-to-pdf={output_pdf}",
            tmp_html.as_uri(),
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    finally:
        tmp_html.unlink(missing_ok=True)

    return output_pdf


def main() -> None:
    ap = argparse.ArgumentParser(description="Gera PDF editorial dos rascunhos do blog T4U4T.")
    ap.add_argument("files", nargs="+", help="Arquivos .md a converter em PDF.")
    ap.add_argument("-o", "--output", help="Caminho único de saída (combina os arquivos em um só PDF).")
    args = ap.parse_args()

    md_files = [Path(f).resolve() for f in args.files]
    for p in md_files:
        if not p.exists():
            sys.exit(f"Arquivo não encontrado: {p}")

    if args.output:
        out_pdf = Path(args.output).resolve()
        result = render_pdf(md_files, out_pdf)
        print(str(result))
    else:
        for md in md_files:
            out_pdf = PREVIEWS_DIR / f"{md.stem}.pdf"
            result = render_pdf([md], out_pdf)
            print(str(result))


if __name__ == "__main__":
    main()
