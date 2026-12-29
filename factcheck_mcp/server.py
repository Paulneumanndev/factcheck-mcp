"""The MCP server. Every tool is deterministic: matching and arithmetic, no model."""
from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path
from typing import Annotated, Any

import datecheck
import factdiff
import misquote
import numcheck
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from . import __version__, load

INSTRUCTIONS = """\
Check a text against its sources before you hand it over. Prefer `sources` as URLs or file names: the \
server then reads the original itself. If you retype a source from memory, the check is worth nothing. \
Fix every problem reported, or tell the user why it stands. "No problems" means that quotes, figures and \
dates match the sources. It does not mean the text is true or fair."""

Text = Annotated[str, Field(description="The text to check, unchanged")]
Sources = Annotated[list[str], Field(description="URLs, or file names inside the folder the server was started with")]
SourceTexts = Annotated[dict[str, str] | None, Field(
    description="Sources as {name: full original text}, for texts that have no URL. Paste, never summarise")]
Published = Annotated[str | None, Field(description="Publication date YYYY-MM-DD; enables ages and 'ten years ago'")]

READS_WEB = ToolAnnotations(read_only_hint=True, open_world_hint=True)
LOCAL = ToolAnnotations(read_only_hint=True, open_world_hint=False)

mcp = MCPServer("factcheck", title="Fact check", version=__version__, instructions=INSTRUCTIONS,
                website_url="https://github.com/Paulneumanndev/factcheck-mcp")


def _gather(refs: list[str] | None, texts: dict[str, str] | None) -> dict[str, str]:
    docs = dict(texts or {})
    for ref in refs or []:
        try:
            docs[ref] = load.load(ref)
        except (OSError, ValueError) as e:
            raise ToolError(f"could not read source {ref}: {e}") from None
    if not any(d.strip() for d in docs.values()):
        raise ToolError("no source text given: pass sources (URLs or file names) or source_texts")
    return docs


def _result(checked: dict[str, int], problems: list[dict[str, Any]]) -> dict[str, Any]:
    return {"ok": not problems, "checked": checked, "problems": problems}


def _drop_empty(d: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in d.items() if v not in (None, "", [])}


def quotes(text: str, docs: dict[str, str]) -> dict[str, Any]:
    report, out = misquote.check(text, docs), []
    for r in report.results:
        if r.state in ("altered", "missing"):
            out.append(_drop_empty({
                "problem": "quote differs from the source" if r.state == "altered" else "quote is not in the sources",
                "line": r.line, "quote": r.quote, "source": r.source, "source_says": r.closest, "changes": r.changes}))
        if r.attribution == "wrong":
            out.append({"problem": "quote credited to the wrong person", "line": r.line, "quote": r.quote,
                        "text_says": r.credited_to, "source_says": r.said_by})
    for i in misquote.check_names(text, docs).issues:
        if i.error:
            out.append({"problem": "name spelled differently from the source", "line": i.line, "detail": i.describe()})
    return _result({"quotes": report.summary["quotes"]}, out)


def figures(text: str, docs: dict[str, str]) -> dict[str, Any]:
    report = numcheck.check(text, docs)
    return _result({"figures": report.summary["figures"]}, [
        _drop_empty({"problem": "figure is not in the sources", "line": r.line, "figure": r.figure,
                     "context": r.context, "nearest": r.closest})
        for r in report.results if r.state == "missing"])


def _without_dates(text: str) -> str:
    """Blank out dates so the 14 in "June 14" is not reported a second time as a figure."""
    for d in datecheck.extract(text):
        text = text[:d.start] + " " * (d.end - d.start) + text[d.end:]
    return text


def dates(text: str, docs: dict[str, str] | None, published: str | None) -> dict[str, Any]:
    if published:
        try:
            dt.date.fromisoformat(published)
        except ValueError:
            raise ToolError(f"published must be YYYY-MM-DD, got {published!r}") from None
    report = datecheck.check(text, docs, published)
    return _result({"dates": report.dates}, [
        _drop_empty({"problem": f"date: {f.message}", "line": f.line, "date": f.text, "fits": f.suggestion})
        for f in report.findings])


@mcp.tool(annotations=READS_WEB)
def check_text(text: Text, sources: Sources = [], source_texts: SourceTexts = None,
               published: Published = None) -> dict[str, Any]:
    """Check quotes, speakers, names, figures and dates in a text against its sources in one call.

    Use this before delivering any summary, article, report or answer that quotes or cites source material.
    """
    docs = _gather(sources, source_texts)
    parts = [quotes(text, docs), figures(_without_dates(text), docs), dates(text, docs, published)]
    problems = sorted((p for part in parts for p in part["problems"]), key=lambda p: p["line"])
    return _result({k: v for part in parts for k, v in part["checked"].items()}, problems)


@mcp.tool(annotations=READS_WEB)
def check_quotes(text: Text, sources: Sources = [], source_texts: SourceTexts = None) -> dict[str, Any]:
    """Check only the direct quotes: word for word, by the right speaker, names spelled as in the source."""
    return quotes(text, _gather(sources, source_texts))


@mcp.tool(annotations=READS_WEB)
def check_figures(text: Text, sources: Sources = [], source_texts: SourceTexts = None) -> dict[str, Any]:
    """Check only the figures: amounts, percentages, counts and years, allowing for rounding and hedges."""
    return figures(text, _gather(sources, source_texts))


@mcp.tool(annotations=READS_WEB)
def check_dates(text: Text, sources: Sources = [], source_texts: SourceTexts = None,
                published: Published = None) -> dict[str, Any]:
    """Check dates: wrong weekdays, impossible days, ages and intervals that do not add up. Sources are optional."""
    return dates(text, _gather(sources, source_texts) if sources or source_texts else None, published)


@mcp.tool(annotations=LOCAL)
def compare_versions(old: Annotated[str, Field(description="Earlier version")],
                     new: Annotated[str, Field(description="Later version")]) -> dict[str, Any]:
    """List the facts that changed between two versions of a text: figures, quotes, names, negations.

    Use this after rewriting, shortening or translating style, to prove that only the wording changed.
    """
    report = factdiff.diff(old, new)
    return {"facts_unchanged": not report.changes, "sentences_reworded_only": report.reworded,
            "changes": [_drop_empty({"kind": c.kind, "old_line": c.old_line, "new_line": c.new_line,
                                     "old": c.old, "new": c.new, "detail": c.detail}) for c in report.changes]}


@mcp.tool(annotations=READS_WEB)
def check_links(text: Text) -> dict[str, Any]:
    """Open every link in a text and check whether the page contains the quotes, names and figures cited to it."""
    report = misquote.check_links(text, fetch=load.from_url)
    out = []
    for c in report.citations:
        if c.verdict in ("unsupported", "partly", "unreachable"):
            out.append(_drop_empty({
                "problem": f"link: {c.verdict}", "line": c.line, "url": c.url, "claim": c.claim, "error": c.error,
                "not_on_page": [f"{k.kind}: {k.item}" for k in c.checks if not k.ok]}))
    return _result({"links": len(report.citations)}, out)


@mcp.prompt(title="Check my text")
def check_my_text(text: str, sources: str) -> str:
    """Fact-check a text against sources and correct it."""
    return (f"Call check_text on the text below with these sources: {sources}\n"
            "List each problem with the wording of the source. Then give a corrected version, and run "
            f"compare_versions on old and new to show that nothing else changed.\n\n{text}")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="factcheck-mcp", description="MCP server that checks quotes, figures and dates.")
    ap.add_argument("--version", action="version", version=__version__)
    ap.add_argument("--root", type=Path, help="allow reading source files inside this folder (default: no files)")
    a = ap.parse_args(argv)
    if a.root:
        if not a.root.is_dir():
            ap.error(f"not a folder: {a.root}")
        load.root = a.root.resolve()
    mcp.run("stdio")


if __name__ == "__main__":
    main()
