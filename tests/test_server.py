import asyncio
import json
import sys

import pytest
from mcp import Client, StdioServerParameters

from factcheck_mcp import load
from factcheck_mcp.server import mcp

SOURCE = """MINISTER WEBER: We will not close the Harrow mine before the workers have new contracts.
JOURNALIST: How many jobs are at stake?
MINISTER WEBER: There are 1,248 jobs, and 39.6 percent of them are held by people over fifty.
The talks resume on Tuesday, March 3, 2026."""
GOOD = ('"We will not close the Harrow mine before the workers have new contracts," said Weber. '
        "About 40 percent of the 1,248 workers are over fifty. Talks resume on Tuesday, March 3, 2026.")
BAD = ('"We will close the Harrow mine before the workers have new contracts," said Weber. '
       '"How many jobs are at stake?" said Weber. '
       "Some 2,900 jobs are at risk. Talks resume on Wednesday, March 3, 2026.")


def call(name, server=mcp, **args):
    async def go():
        async with Client(server) as c:
            return await c.call_tool(name, args)
    r = asyncio.run(go())
    if r.is_error:
        raise RuntimeError(r.content[0].text)
    return r.structured_content or json.loads(r.content[0].text)


def test_tools_are_listed_and_read_only():
    async def go():
        async with Client(mcp) as c:
            return (await c.list_tools()).tools
    tools = asyncio.run(go())
    assert {t.name for t in tools} == {"check_text", "check_quotes", "check_figures", "check_dates",
                                       "compare_versions", "check_links"}
    assert all(t.annotations.read_only_hint and t.description for t in tools)


def test_good_text_passes():
    r = call("check_text", text=GOOD, source_texts={"transcript": SOURCE})
    assert r["ok"], r
    assert r["checked"] == {"quotes": 1, "figures": 2, "dates": 1}


def test_bad_text_names_each_problem():
    r = call("check_text", text=BAD, source_texts={"transcript": SOURCE})
    found = " | ".join(p["problem"] for p in r["problems"])
    for want in ("quote differs", "wrong person", "figure is not", "is a Tuesday"):
        assert want in found, found
    assert len(r["problems"]) == 4


def test_compare_versions():
    r = call("compare_versions", old="The mine has 1,248 workers. It will not close.",
             new="There are 1,284 workers at the mine. It will not close.")
    assert not r["facts_unchanged"] and "1,284" in r["changes"][0]["new"]


def test_dates_need_no_source():
    assert not call("check_dates", text="On Wednesday, March 3, 2026.")["ok"]


def test_missing_source_is_an_error_not_a_pass():
    with pytest.raises(RuntimeError, match="no source text"):
        call("check_text", text=GOOD)


def test_files_only_inside_root(tmp_path, monkeypatch):
    (tmp_path / "in").mkdir()
    (tmp_path / "in" / "s.txt").write_text(SOURCE, encoding="utf-8")
    (tmp_path / "secret.txt").write_text("secret", encoding="utf-8")
    with pytest.raises(load.NotAllowed, match="off"):
        load.load("s.txt")
    monkeypatch.setattr(load, "root", (tmp_path / "in").resolve())
    assert call("check_text", text=GOOD, sources=["s.txt"])["ok"]
    for bad in ("../secret.txt", str(tmp_path / "secret.txt")):
        with pytest.raises(load.NotAllowed, match="outside"):
            load.load(bad)


@pytest.mark.parametrize("url", ["http://127.0.0.1/", "http://localhost:8080/", "http://169.254.169.254/latest",
                                 "http://192.168.0.1/", "http://[::1]/", "http://0.0.0.0/"])
def test_private_addresses_are_refused(url):
    with pytest.raises(load.NotAllowed):
        load.from_url(url)
    with pytest.raises(load.NotAllowed):
        load._Redirects().redirect_request(None, None, 302, "", {}, url)


def test_links(monkeypatch):
    monkeypatch.setattr(load, "from_url", lambda url: SOURCE)
    ok = "The mine has [1,248 jobs](https://example.org/a) at stake according to the ministry."
    assert call("check_links", text=ok)["ok"]
    r = call("check_links", text=ok.replace("1,248", "2,900"))
    assert "2,900" in r["problems"][0]["not_on_page"][0]


def test_over_stdio():
    server = StdioServerParameters(command=sys.executable, args=["-m", "factcheck_mcp.server"])
    assert call("check_text", server=server, text=GOOD, source_texts={"t": SOURCE})["ok"]
