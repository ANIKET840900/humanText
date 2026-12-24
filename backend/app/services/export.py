"""Export documents and analysis reports as TXT, Markdown, DOCX, PDF, JSON."""
from __future__ import annotations

import io
import json
import re
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from ..config import settings
from ..engines.text_utils import word_count

MEDIA_TYPES = {
    "txt": "text/plain; charset=utf-8",
    "md": "text/markdown; charset=utf-8",
    "json": "application/json; charset=utf-8",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
}


def slugify(value: str, fallback: str = "humantext") -> str:
    value = re.sub(r"[^\w\s\-]+", "", value or "", flags=re.UNICODE).strip()
    value = re.sub(r"\s+", "-", value)
    return (value[:80] or fallback).strip("-")


def _docx_bytes(text: str, title: str, meta: str | None = None) -> bytes:
    try:
        import docx
        from docx.shared import Pt
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"DOCX export is unavailable: {exc}") from exc
    document = docx.Document()
    document.add_heading(title, level=0)
    if meta:
        p = document.add_paragraph(meta)
        p.runs[0].italic = True
    for block in re.split(r"\n\s*\n", text):
        block = block.strip()
        if not block:
            continue
        if block.startswith("### "):
            document.add_heading(block[4:].strip(), level=3)
        elif block.startswith("## "):
            document.add_heading(block[3:].strip(), level=2)
        elif block.startswith("# "):
            document.add_heading(block[2:].strip(), level=1)
        elif all(line.strip().startswith(("- ", "* ")) for line in block.splitlines() if line.strip()):
            for line in block.splitlines():
                if line.strip():
                    document.add_paragraph(line.strip()[2:], style="List Bullet")
        else:
            p = document.add_paragraph(block)
            for run in p.runs:
                run.font.size = Pt(11)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _register_fonts() -> tuple[str, str]:
    try:
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
    except Exception:
        return "Helvetica", "Helvetica-Bold"
    candidates = [
        ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ("/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf"),
    ]
    for regular, bold in candidates:
        if Path(regular).exists():
            try:
                pdfmetrics.registerFont(TTFont("HTFont", regular))
                if Path(bold).exists():
                    pdfmetrics.registerFont(TTFont("HTFont-Bold", bold))
                    return "HTFont", "HTFont-Bold"
                return "HTFont", "HTFont"
            except Exception:
                continue
    return "Helvetica", "Helvetica-Bold"


def _pdf_bytes(markdown: str, title: str, meta: str | None = None) -> bytes:
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"PDF export is unavailable: {exc}") from exc
    font, font_bold = _register_fonts()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
        title=title, author="HumanText",
    )
    styles = getSampleStyleSheet()
    base = ParagraphStyle("HTBody", parent=styles["BodyText"], fontName=font, fontSize=10, leading=14, spaceAfter=5)
    h1 = ParagraphStyle("HTH1", parent=styles["Heading1"], fontName=font_bold, fontSize=19, leading=23, spaceAfter=8, textColor=colors.HexColor("#111827"))
    h2 = ParagraphStyle("HTH2", parent=styles["Heading2"], fontName=font_bold, fontSize=14, leading=18, spaceBefore=12, spaceAfter=5, textColor=colors.HexColor("#1f2937"))
    h3 = ParagraphStyle("HTH3", parent=styles["Heading3"], fontName=font_bold, fontSize=11.5, leading=15, spaceBefore=8, spaceAfter=3, textColor=colors.HexColor("#374151"))
    small = ParagraphStyle("HTSmall", parent=base, fontSize=8.5, leading=11, textColor=colors.HexColor("#6b7280"))
    bullet = ParagraphStyle("HTBullet", parent=base, leftIndent=12, bulletIndent=2, spaceAfter=3)

    story = [Paragraph(escape(title), h1)]
    if meta:
        story.append(Paragraph(escape(meta), small))
    story.append(Spacer(1, 6))

    in_code = False
    for raw in markdown.splitlines():
        line = raw.rstrip()
        if line.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            story.append(Paragraph(escape(line).replace(" ", "&nbsp;"), ParagraphStyle("HTCode", parent=base, fontName="Courier", fontSize=8.5, leading=11, backColor=colors.HexColor("#f3f4f6"))))
            continue
        if not line.strip():
            story.append(Spacer(1, 4))
        elif line.startswith("### "):
            story.append(Paragraph(escape(line[4:]), h3))
        elif line.startswith("## "):
            story.append(Paragraph(escape(line[3:]), h2))
        elif line.startswith("# "):
            story.append(Paragraph(escape(line[2:]), h1))
        elif re.match(r"^\s*[-*] ", line):
            story.append(Paragraph(escape(re.sub(r"^\s*[-*] ", "", line)), bullet, bulletText="•"))
        elif re.match(r"^\s*\d+[.)] ", line):
            story.append(Paragraph(escape(line), bullet))
        else:
            # Minimal inline emphasis/backtick conversion.
            safe = escape(line)
            safe = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", safe)
            safe = re.sub(r"`(.+?)`", r"<font name='Courier'>\1</font>", safe)
            story.append(Paragraph(safe, base))

    def footer(canvas, docobj):
        canvas.saveState()
        canvas.setFont(font, 8)
        canvas.setFillColor(colors.HexColor("#9ca3af"))
        canvas.drawString(20 * mm, 10 * mm, "HumanText · estimate, not verdict · verify important findings")
        canvas.drawRightString(A4[0] - 20 * mm, 10 * mm, f"Page {docobj.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


def _safe_text_result(result: dict[str, Any]) -> str:
    return json.dumps(result, ensure_ascii=False, indent=2, default=str)


def report_markdown(kind: str, result: dict[str, Any], title: str = "HumanText report") -> str:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [f"# {title}", "", f"Generated {ts} · HumanText {settings.version}", ""]
    if kind in {"ai", "deep"}:
        o = result.get("overall", {})
        lines += [
            "## AI-signal analysis", "",
            f"- **AI-likelihood estimate:** {o.get('ai_percent', 0)}%",
            f"- **Human-like writing signal:** {o.get('human_percent', 0)}%",
            f"- **Classification:** {o.get('label', '')}",
            f"- **Confidence:** {round(float(o.get('confidence', 0)) * 100)}% ({o.get('confidence_band', '')})",
            f"- **Engine:** {result.get('engine', '')}",
            f"- **Words / sentences / paragraphs:** {o.get('words', 0)} / {o.get('sentences', 0)} / {o.get('paragraphs', 0)}",
            f"- **AI-associated sentences:** {o.get('ai_sentences', 0)}",
            f"- **Human-like sentences:** {o.get('human_sentences', 0)}",
            f"- **Uncertain sentences:** {o.get('uncertain_sentences', 0)}",
            "", "### Sentence-level findings", "",
        ]
        for s in result.get("sentences", []):
            lines.append(
                f"- **{s.get('label', '').upper()}** ({round(float(s.get('ai_probability', 0)) * 100)}% AI estimate, {round(float(s.get('confidence', 0)) * 100)}% confidence): {s.get('text', '')}"
            )
            for reason in s.get("reasons", [])[:2]:
                lines.append(f"  - {reason}")
        lines += ["", "### Warnings", ""]
        for w in result.get("warnings", []):
            lines.append(f"- {w}")
        lines += ["", "### Methodology", ""]
        for m in result.get("methodology", []):
            lines.append(f"- {m}")
        if kind == "deep" and result.get("report"):
            report = result["report"]
            lines += ["", "## Deep scan", "", f"Flagged passages: {report.get('summary', {}).get('flagged_count', 0)}", ""]
            for p in report.get("paragraphs", []):
                lines.append(
                    f"- Paragraph {p.get('index', 0) + 1}: {p.get('label', '')} ({round(float(p.get('ai_probability') or 0) * 100)}% AI estimate), {p.get('words', 0)} words, coherence {p.get('coherence', 0)}"
                )
            lines += ["", "### Repetition", ""]
            for phrase, count in (report.get("repetition", {}).get("top_content_words") or [])[:8]:
                lines.append(f"- `{phrase}` × {count}")
    elif kind == "humanize":
        preservation = result.get("preservation", {})
        stats = result.get("stats", {})
        lines += [
            "## Humanization report", "",
            f"- **Mode:** {result.get('mode_label', result.get('mode', ''))}",
            f"- **Engine:** {result.get('engine', '')}",
            f"- **Changes:** {stats.get('change_count', 0)}",
            f"- **Meaning-preservation similarity:** {round(float(preservation.get('similarity', 0)) * 100)}%",
            f"- **Verdict:** {preservation.get('verdict', '')}",
            f"- **Numbers preserved:** {preservation.get('numbers_preserved')}",
            f"- **Citations preserved:** {preservation.get('citations_preserved')}",
            f"- **Entities preserved:** {preservation.get('entities_preserved')}",
            "", "### Revised text", "", result.get("revised", ""), "",
            "### Changes", "",
        ]
        for c in result.get("changes", []):
            lines.append(f"- **{c.get('type', 'edit')}**: {c.get('original', '')} → {c.get('revised', '')}")
            for reason in c.get("reasons", []):
                lines.append(f"  - {reason}")
        if preservation.get("contradictions"):
            lines += ["", "### Preservation warnings", ""]
            for w in preservation["contradictions"]:
                lines.append(f"- {w}")
        lines += ["", "### Warnings", ""]
        for w in result.get("warnings", []):
            lines.append(f"- {w}")
    elif kind == "grammar":
        stats = result.get("stats", {})
        lines += [
            "## Grammar report", "",
            f"- **Provider:** {result.get('provider', {}).get('name', '')} ({result.get('provider', {}).get('status', '')})",
            f"- **Engine:** {result.get('engine', '')}",
            f"- **Total suggestions:** {stats.get('total', 0)}",
            f"- **Critical:** {stats.get('critical', 0)}",
            f"- **Warnings:** {stats.get('warnings', 0)}",
            f"- **Style:** {stats.get('style', 0)}",
            f"- **Readability:** {result.get('readability', {}).get('label', '')} (Flesch {result.get('readability', {}).get('flesch', 0)})",
            "", "### Issues", "",
        ]
        for issue in result.get("issues", []):
            repl = f" → **{issue.get('replacement')}**" if issue.get("replacement") else ""
            lines.append(
                f"- [{issue.get('severity', '')}/{issue.get('category', '')}] `{issue.get('original', '')}`{repl}: {issue.get('message', '')}"
            )
        lines += ["", "### Corrected text", "", result.get("corrected_text", ""), ""]
        for w in result.get("warnings", []):
            lines.append(f"- {w}")
    elif kind == "plagiarism":
        o = result.get("overall", {})
        sc = result.get("sources_checked", {})
        lines += [
            "## Originality report", "",
            f"- **Similarity (matched words):** {o.get('similarity', 0)}%",
            f"- **Risk band:** {o.get('risk', '')}",
            f"- **Matched passages:** {o.get('matched_passage_count', 0)} of {o.get('total_sentences', 0)} sentences",
            f"- **Local references checked:** {sc.get('local', 0)}",
            f"- **Wikipedia articles checked:** {sc.get('wikipedia_articles', 0)}",
            f"- **Web results checked:** {sc.get('web_results', 0)}",
            f"- **Note:** {sc.get('note', '')}",
            "", "### Matches", "",
        ]
        for m in result.get("matches", []):
            lines += [
                f"- **{round(float(m.get('similarity', 0)) * 100)}% · {m.get('match_type', '')} · {m.get('source', {}).get('title', '')}**",
                f"  - Passage: {m.get('text', '')}",
                f"  - Source snippet: {m.get('source', {}).get('snippet', '')}",
                f"  - URL: {m.get('source', {}).get('url') or 'n/a'}",
                f"  - Cited: {m.get('cited')} — {m.get('citation_recommendation', '')}",
            ]
        lines += ["", "### Warnings", ""]
        for w in result.get("warnings", []):
            lines.append(f"- {w}")
    else:
        lines += ["```json", _safe_text_result(result), "```"]
    lines += ["", "---", "", "HumanText reports are estimates and signals, not verdicts. Always review findings with a human and respect privacy, consent, and applicable policy."]
    return "\n".join(lines)


def export_document(text: str, fmt: str, title: str = "document") -> tuple[bytes, str, str]:
    fmt = fmt.lower().strip()
    if fmt not in {"txt", "md", "docx", "pdf"}:
        raise HTTPException(status_code=400, detail="Unsupported export format. Use txt, md, docx, or pdf.")
    base = slugify(title, "document")
    if fmt == "txt":
        return text.encode("utf-8"), MEDIA_TYPES["txt"], f"{base}.txt"
    if fmt == "md":
        content = f"# {title}\n\n{text}\n"
        return content.encode("utf-8"), MEDIA_TYPES["md"], f"{base}.md"
    if fmt == "docx":
        return _docx_bytes(text, title, f"Exported from HumanText · {word_count(text)} words"), MEDIA_TYPES["docx"], f"{base}.docx"
    return _pdf_bytes(text, title, f"Exported from HumanText · {word_count(text)} words"), MEDIA_TYPES["pdf"], f"{base}.pdf"


def export_report(kind: str, result: dict[str, Any], fmt: str, title: str = "HumanText report") -> tuple[bytes, str, str]:
    fmt = fmt.lower().strip()
    if fmt not in {"json", "md", "pdf"}:
        raise HTTPException(status_code=400, detail="Unsupported report format. Use json, md, or pdf.")
    base = slugify(title, f"humantext-{kind}-report")
    if fmt == "json":
        return _safe_text_result(result).encode("utf-8"), MEDIA_TYPES["json"], f"{base}.json"
    markdown = report_markdown(kind, result, title)
    if fmt == "md":
        return markdown.encode("utf-8"), MEDIA_TYPES["md"], f"{base}.md"
    return _pdf_bytes(markdown, title, f"Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} · HumanText {settings.version}"), MEDIA_TYPES["pdf"], f"{base}.pdf"
