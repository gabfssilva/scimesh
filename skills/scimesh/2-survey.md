# Level 2: survey

A question about a topic, answered from the papers that matter most. A survey is selective: it
does not claim to have found everything. When completeness matters, use level 3.

## Steps

1. Write the question in one sentence. Split it into 2 to 4 queries: one concept per AND group,
   synonyms joined with OR.
2. Map the field: `search_papers` with `abstracts: false` and 30 to 50 results per query. Start on
   openalex. Add arxiv for work from the last year.
3. Narrow with `PUBYEAR`, `CITEDBY` and `TITLE-ABS(...)`, then repeat the narrowed query with
   abstracts.
4. Pick 3 to 5 seed papers. `get_citations` with `out` gives what they build on, and with `in`
   gives what followed. A paper reached from several seeds is a candidate.
5. Read every paper the answer relies on with `read_paper`, following the offset note until the
   needed section is read. With more than 3 papers to read and subagents available, use the
   [read-papers workflow](#workflow): one reader per paper returns its findings with quotes, and
   the full texts stay out of the main context.
6. Use `search_cached_text` to find a term or a number across the papers already read.

Keep a list of the queries and citation walks as they are run. The report needs it.

## Budget and stopping

- Default budget: about 8 searches or citation walks, and 10 papers read in full. Go past it only
  when the user asks.
- Stop earlier when a new search or citation walk returns mostly papers already seen.
- Say in the report which of the two ended the survey.

## Report

1. The answer, with each statement tied to the papers that support it.
2. A table with one row per paper: title, year, DOI or arXiv id, what was read, and what the
   paper says about the question.
3. Coverage: the queries run, the databases used, what the survey did not look at, and whether
   the papers were read by reader agents.

## Workflow

[workflows.md](workflows.md) has the notation, how to run it and the rules.

For step 5. Worth using with more than 3 papers to read in full.

```
workflow: read-papers
input: question, papers
steps:
  - each: paper in papers
    parallel: 5
    do:
      agent: reader
      gets: question, paper.id
      does: read_paper until the sections that bear on the question are read
      returns: { id, sections_read, findings: [{ statement, quote, location }], not_covered }
  - combine:
      does: check one quote per paper, then write the table and the answer
```

The reader receives the question, not the answer the survey is leaning towards.
