# factcheck-mcp

<!-- mcp-name: io.github.Paulneumanndev/factcheck-mcp -->

An MCP server that lets an AI assistant check its own text against the sources before you see it: are the quotes word for word, did that person say it, is the figure in the document, was March 3 a Wednesday?

The checks are string matching and arithmetic. No second model judges the first one, there is no API key, and every finding shows the wording of the source next to the wording of the text. English and German.

## Set up

You need [uv](https://docs.astral.sh/uv/getting-started/installation/).

**Claude Code**

```bash
claude mcp add factcheck -- uvx factcheck-mcp
```

**Claude Desktop, Cursor and other clients** that take a JSON config:

```json
{
  "mcpServers": {
    "factcheck": {
      "command": "uvx",
      "args": ["factcheck-mcp"]
    }
  }
}
```

Then ask, for example: *"Summarise this press release with two quotes, and run check_text on your summary before you show it to me."*

## Try it on Glama

[![factcheck-mcp on Glama](https://glama.ai/mcp/servers/Paulneumanndev/factcheck-mcp/badges/score.svg)](https://glama.ai/mcp/servers/Paulneumanndev/factcheck-mcp)

On its [Glama page](https://glama.ai/mcp/servers/Paulneumanndev/factcheck-mcp) you can browse the tools, see the quality score, and test the server online with the [MCP Inspector](https://glama.ai/mcp/inspector) before you install it.

## Example

A transcript says:

> MINISTER WEBER: We will not close the Harrow mine before the workers have new contracts.
> JOURNALIST: How many jobs are at stake?
> MINISTER WEBER: There are 1,248 jobs [...]. The talks resume on Tuesday, March 3, 2026.

The assistant drafts:

> "We will close the Harrow mine before the workers have new contracts," said Weber. "How many jobs are at stake?" said Weber. Some 2,900 jobs are at risk. Talks resume on Wednesday, March 3, 2026.

`check_text` returns four problems (shortened here):

```json
[
  {
    "problem": "quote differs from the source",
    "quote": "We will close the Harrow mine before the workers have new contracts,",
    "source_says": "we will not close the harrow mine before the workers have new contracts",
    "changes": [
      "dropped \"not\""
    ]
  },
  {
    "problem": "quote credited to the wrong person",
    "quote": "How many jobs are at stake?",
    "text_says": "Weber",
    "source_says": "JOURNALIST"
  },
  {
    "problem": "figure is not in the sources",
    "figure": "2,900"
  },
  {
    "problem": "date: March 3, 2026 is a Tuesday",
    "date": "Wednesday, March 3, 2026",
    "fits": "Tuesday, or March 4, 2026"
  }
]
```

## Tools

| Tool | What it does |
|---|---|
| `check_text` | quotes, speakers, names, figures and dates in one call |
| `check_quotes` | quotes word for word, the right speaker, names spelled as in the source |
| `check_figures` | amounts, percentages, counts, years; allows rounding and hedges such as "about" |
| `check_dates` | wrong weekdays, impossible days, ages and intervals that do not add up |
| `compare_versions` | facts that changed between two versions, for rewrites that should only change the wording |
| `check_links` | opens every link and checks whether the page contains what the sentence claims |

There is also a prompt, `check_my_text`, that runs the check, corrects the text and proves that nothing else changed.

## Sources

Pass sources as URLs and the server reads the original itself. That is the safer way: a model that retypes a source from memory can carry its own mistake into the check. For texts without a URL there is `source_texts`.

Local files are off by default. To allow them, name one folder, and nothing outside it can be read:

```json
"args": ["factcheck-mcp", "--root", "/path/to/sources"]
```

## Security

- All tools are read-only. Nothing is written and nothing is sent anywhere except the requests for the URLs you or the text name.
- Private and local network addresses are refused, also after a redirect.
- `check_links` and `sources` make the server open web pages. If that is not wanted, use `source_texts` only.

## Limits

"No problems" means that quotes, figures and dates match the sources. A text can pass and still mislead by framing or omission, and paraphrases are not judged. PDFs and pages that need JavaScript are not read; paste their text instead.

## Built on

[misquote](https://github.com/Paulneumanndev/misquote), [numcheck](https://github.com/Paulneumanndev/numcheck), [datecheck](https://github.com/Paulneumanndev/datecheck) and [factdiff](https://github.com/Paulneumanndev/factdiff). Each also works on its own as a command line tool, a Python library and a GitHub Action.

## License

MIT
