---
name: scimesh
description: >-
  Research scientific literature with the scimesh MCP server at three depths: look up one paper or
  check one claim, survey a topic, or run a systematic review with a protocol, registered
  searches, two-stage screening and a PRISMA flow. Use to find, read or cite papers, trace related
  work, verify a claim against its source, or review the literature on a question. Triggers on
  paper, artigo, literatura, related work, citations, DOI, arXiv, survey, literature review,
  systematic review, revisão de literatura, revisão sistemática. Also use for research-worthiness,
  finding research topics or deciding whether an idea is worth pursuing (temas de pesquisa, vale a
  pena pesquisar, avaliar uma proposta de pesquisa), and to review an article or draft: its
  citations and bibliography (revisar referências, validar citações), or its argument, method and
  statistics (revisar artigo, revisão adversarial, peer review, parecer).
---

# Researching with scimesh

The scimesh tools search arXiv, CORE, Crossref, dblp, Europe PMC, OpenAlex, Scopus and Semantic
Scholar, follow citations (OpenCitations too) and read full text. Their descriptions give the
query syntax and the arguments. This skill gives the order of work for three depths of research,
and the rules for reporting what the sources say.

## Choose the task

For topic discovery or a decision about pursuing a research idea, start with
[research-worthiness.md](research-worthiness.md). This mode uses the evidence levels below
and keeps their approval rules.

To review an article or a draft, start with [article-review.md](article-review.md). It joins two
notes that also work alone: [reference-review.md](reference-review.md) checks the citations and
whether the cited works say what the article claims, and
[manuscript-review.md](manuscript-review.md) checks the article's own argument, method and
statistics.

For a literature question alone, go straight to the level.

## Pick the evidence level

| Level | Use when | Produces | Read |
|---|---|---|---|
| 1. Lookup | The request names one paper or one claim | The paper, or a verdict on the claim with the passage | [1-lookup.md](1-lookup.md) |
| 2. Survey | The request is a question about a topic, and a sourced answer is enough | An answer and a table of the papers behind it | [2-survey.md](2-survey.md) |
| 3. Review | The result must be complete and reproducible: it goes into a paper, a dissertation or a decision that depends on coverage | A review folder: protocol, search log, screening record, extractions, report | [3-review.md](3-review.md) |

- Use the lowest level that answers the request, and read only that level's file.
- Say in the answer which level was used.
- Move up when the user asks. Propose moving up when a survey keeps finding new relevant papers
  after its budget, or when the user asks how many papers exist or whether anything was missed.
- Level 3 starts only after the user agrees to it. It takes many calls and asks for approvals.

Steps that repeat one task over many papers or reviewers are defined as workflows in the note that
uses them. [workflows.md](workflows.md) has their notation, the rules, and how to run them with or
without subagents. Read it only when a note points to it.

## Rules of evidence

These hold at every level.

- A statement about a paper's method, data or numbers comes from `read_paper`, never from the
  abstract or from memory.
- For each paper, say what was read: metadata, abstract, or full text and which sections.
- Give the DOI or arXiv id of every paper. Never cite a paper that no tool returned.
- Say whether a paper is a preprint. When a preprint and a published version both exist, cite the
  version that was read.
- Citation counts differ between databases. Name the database with the number.
- An empty search is not evidence of absence. Report the queries and the databases tried.

## Tool notes

| Database | Search | Citations | Notes |
|---|---|---|---|
| openalex | yes | in and out | Default. Broadest open coverage. Needs `OPENALEX_API_KEY` to go past 200 results in one call |
| arxiv | yes | none | Preprints. No citation counts of its own: a `CITEDBY` filter uses counts looked up on OpenAlex |
| semantic_scholar | yes | in and out | API key optional. At most 1000 results per search and 1000 citations per direction |
| scopus | yes | in only | Needs `SCOPUS_API_KEY` and institutional access. At most 25 citing papers per call |
| europepmc | yes | in and out | Biomedicine and preprints (bioRxiv, medRxiv and others) |
| crossref | yes | out only | DOI metadata. Searches titles and authors, never abstracts |
| dblp | yes | none | Computer science. No abstracts and no citation counts |
| core | yes | none | Open-access aggregator. 100 requests a day without `CORE_API_KEY` |
| opencitations | no | in and out | Citation graph only |

- A database that fails makes the whole call fail with its message. Repeat the call without it
  and say which database was left out.
- `get_citations` is the exception: arxiv, core, dblp, crossref with `in`, scopus with `out`, and
  semantic_scholar when its API refuses the request return an empty list instead of failing. An
  empty list from them does not mean the paper has no citations.
- Paper ids are DOIs. An arXiv paper has the DOI `10.48550/arXiv.<id>`, which every tool takes. A
  bare arXiv id works in `read_paper`, and in `get_paper` only with `providers: ["arxiv"]`. A
  paper without a DOI, such as one in the AISTATS proceedings on PMLR, is read with `title` and
  `year`.
- `read_paper` returns one page at a time. A page that stops before the end of the paper ends
  with the offset of the next one.
- `search_cached_text` searches only papers that were already read or downloaded.
- API responses are cached for a day, so repeating a call is cheap. A failed download is
  remembered for 7 days.

## Language

Answer in the user's language. Keep paper titles in their original language.
