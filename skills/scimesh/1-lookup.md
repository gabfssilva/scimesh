# Level 1: lookup

One paper, or one claim checked against its source.

## Find the paper

- With a DOI: `get_paper`. Pass `providers: ["openalex", "semantic_scholar"]` when the abstract
  or the author list comes back short; the answers are merged.
- With an arXiv id: `get_paper` with `providers: ["arxiv"]`, or with the DOI
  `10.48550/arXiv.<id>` on openalex and semantic_scholar.
- With a title: `search_papers` with `TITLE("the title")`. A title quoted from memory is often
  slightly wrong. When the phrase finds nothing, search its distinctive words joined with AND.
- With an author and a topic: `AUTHOR(name) AND TITLE-ABS(topic)`, plus `PUBYEAR` when the year is
  known.
- When several records match (a preprint and its published version, or papers with the same
  title), list them with year, venue and id, and say which one the answer uses.

## Answer a question about the paper

1. Call `read_paper` and follow the offset note until the section that answers the question is
   read.
2. Answer from the passage, and give the section, table or figure where it is.
3. When no full text is found, say so, answer only what the abstract supports, and label the
   answer as taken from the abstract.

For a paper that was already read, `search_cached_text` finds a term faster than paging through
the text again.

## Check a claim

1. Identify the source the claim relies on. When the claim names none, search its key terms and
   present the best match as a candidate source, not as the source.
2. Read the passage that should support the claim.
3. Compare three things: the statement, the number, and the conditions of the number (dataset,
   metric, setting, population).
4. Give one verdict:
   - supported;
   - partly supported, saying which part is not;
   - not supported, quoting what the source says instead;
   - not found, when the source was read and has no such statement;
   - not checked, when the full text was unavailable.
5. Quote the passage and give its section.

## Report

- Reference: authors, year, title, venue, DOI or arXiv id.
- What was read: abstract, or full text and which sections.
- The answer or the verdict, with the location of the passage.
