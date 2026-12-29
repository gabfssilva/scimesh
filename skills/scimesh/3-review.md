# Level 3: systematic review

A review that another person could repeat and audit. The protocol is fixed before the searches,
every search and every decision is written down, and every count in the report is computed from
the files.

The model judges: it writes criteria with the user, screens, extracts and synthesizes. The files
hold the record. Nothing that matters lives only in the conversation.

## Review folder

Propose a folder (default `reviews/<slug-of-the-question>/` under the working directory) and
create it after the user confirms. Start each file from its template in `templates/`.

| File | Holds | Template |
|---|---|---|
| `protocol.md` | Question, criteria, sources, strings, procedures. Approved before any registered search | [protocol.md](templates/protocol.md) |
| `search-log.md` | One row per registered search or citation search | [search-log.md](templates/search-log.md) |
| `searches/` | The result set of each logged search, as returned | |
| `screening.md` | One row per unique record, with the decision of both stages | [screening.md](templates/screening.md) |
| `papers/<id>.md` | The extraction of one included study | [paper.md](templates/paper.md) |
| `report.md` | Flow, included studies, synthesis, limitations | [report.md](templates/report.md) |

Write the review files in the user's language.

## Approvals

Ask the user at these points and work without asking between them:

1. To start a review at this level.
2. The protocol, before the first registered search.
3. The pilot of the first screening stage.
4. Disagreements between reviewers, and stage 2 cases the criteria do not settle.
5. Any amendment to the approved protocol.

## Phases

### 1. Question and exploratory search

Write the question in one sentence and confirm it.

Ask whether the user wants an exploratory search first. If yes, run a level 2 survey to learn the
vocabulary, the synonyms, the venues and a few clearly relevant papers. Nothing found here enters
the review. The relevant papers go into the protocol as known relevant papers, which the
registered searches must find.

### 2. Protocol

Fill `protocol.md` with the user:

- Inclusion and exclusion criteria. Each one must be answerable with yes or no for a single
  paper. Push back on a criterion that is not.
- Databases, search strings and limits (years, language, document type).
- Screening procedure: one reviewer or two independent ones, and who resolves a disagreement.
- Citation searching: directions, number of rounds, cap of results per paper.
- Extraction form, optional quality checklist, and how the studies will be grouped.

Test each string before approval: it must return the known relevant papers. Adjust the string
until it does, or record why a paper is out of its reach.

When the user approves, write the date in the protocol. From then on the protocol changes only
through a row in its Amendments table, with the date, the reason and the phases that were redone.

### 3. Registered searches

Run every string on every database of the protocol, one database per call, so that each count
belongs to one database.

- With a shell and the `scimesh` command, write the result set straight to a file:

  ```
  scimesh search '<string>' -p openalex -n 1000 -f json -o searches/S01-openalex.json --on-error fail
  ```

  The file's `total` is the number of records returned. `--on-error fail` stops the command when
  the database fails. Without it the failure is only a warning, and the file holds the records
  fetched before it.
- Without a shell, call `search_papers` with `abstracts: false` and a high `max_results`, and
  write the returned list to the file.
- A search is complete when it returns fewer records than were asked for and fewer than the
  database's limit in the table of [SKILL.md](SKILL.md). When it returns as many as were asked
  for, raise the limit and run it again. When it stops at the database's limit, log it as not
  complete.
- Add one row to `search-log.md` per call: id, date, database, string, asked, returned, file.

Never screen a record that does not come from a logged search.

### 4. Deduplication

Build `screening.md` with one row per unique record, numbered `R001`, `R002` and so on.

- Two records are the same when their DOIs are equal, ignoring case and the resolver prefix.
- Without a DOI on either side, they are the same when their titles are equal after lowercasing
  and removing punctuation, and their authors do not conflict.
- A preprint and its published version are one record. Keep the published DOI and note the
  preprint.
- List every merge in the Duplicates table of `screening.md`. The number of duplicates removed is
  the number of rows in that table.

### 5. Screening, stage 1: title and abstract

For each record decide `include`, `exclude` or `unsure`.

- Exclude only when the title and the abstract clearly fail a criterion, and record that
  criterion's code.
- `unsure` goes to stage 2. So does a record without an abstract, after `get_paper` with
  `providers: ["openalex", "semantic_scholar"]` fails to bring one.
- Work in batches of at most 25 records and write the decisions to `screening.md` after each
  batch.
- Pilot: after the first 20 records, show the user the decisions and the reasons. If a criterion
  was read differently from what the user meant, amend the protocol and redo the pilot.
- With two reviewers, the second pass runs with a fresh context (a subagent or another model)
  that receives the protocol and the records, not the first decisions. Record both decisions.
  List the disagreements for whoever the protocol names to resolve them.
- After the pilot, the rest of the stage can run as the [screen-stage-1](#screen-stage-1) workflow.

### 6. Screening, stage 2: full text

For each record that passed stage 1, call `read_paper` (with `title` and `year` when there is no
DOI).

- No full text: mark `not retrieved`. This is not an exclusion. At the end of the stage, list
  these records and ask whether the user can supply the PDFs.
- Otherwise decide `include` or `exclude`. An exclusion carries exactly one reason: the first
  criterion that fails, in the order of the protocol.
- Note the section that grounded each decision.
- The stage can run as the [screen-stage-2](#screen-stage-2) workflow.

### 7. Citation searching

For each included study, call `get_citations` in the directions set by the protocol: `out` for
the works it cites, `in` for the works citing it. With a shell:

```
scimesh citations <doi> -d out -p openalex -n 500 -f json -o searches/C01-R012-out.json
```

- This command has no `--on-error` option. When the database fails it prints
  `Provider <name> failed`, exits normally and writes only the records fetched before the
  failure. Log that search as not complete. When there are no citations it prints
  `No citations found` and writes no file.
- Log each call in `search-log.md` as a citation search (`C01`, `C02`, ...), with the id of the
  source study.
- A record that is not yet in `screening.md` gets a new id and goes through stages 1 and 2. Only
  these new records count as identified from citation searching.
- Repeat on the newly included studies for the number of rounds in the protocol, or until a
  round adds no included study.
- When the protocol's cap cuts a list short, the log row says the search is not complete and the
  report lists it as a limitation.
- The [citation-rounds](#citation-rounds) workflow describes the rounds.

### 8. Extraction and check

Create `papers/<id>.md` for each included study and fill the protocol's form.

- Every value comes from `read_paper` and carries its location: section, table or figure.
- Write `not reported` when the paper does not state a value. Do not infer one. If the form asks
  for a computed value, show the computation.
- If the protocol has a quality checklist, answer each question with yes, partly or no, and the
  location.

Then check each extraction in a second pass, with a fresh context when a subagent is available:
read the source again, compare every value, and record each correction in the Check section of
the file. The [extract-and-check](#extract-and-check) workflow describes both passes.

### 9. Synthesis and report

Fill `report.md`:

- Flow. Compute every count from the files and never estimate one. The counts must add up:
  identified (from databases and from citation searching) minus duplicates equals screened; screened minus excluded at stage 1 equals sought;
  sought minus not retrieved equals assessed; assessed minus excluded at stage 2 equals included;
  and the exclusions per reason sum to the stage 2 exclusions.
- Included studies: one row per study, from `papers/*.md`.
- Synthesis, grouped as the protocol planned. Every statement cites included studies by id.
  Where studies disagree, say so and give the conditions under which each result holds.
- Gaps: what the included studies do not answer.
- Limitations: databases not covered, records not retrieved, searches that were not complete,
  screening by one reviewer, and the date of the last search.

A paper outside the included set may appear only as background and is marked as such.

## Resuming and updating

- All state is in the folder. In a new session, read `protocol.md`, `search-log.md` and
  `screening.md`, find the first phase with unfinished rows and continue from there. Do not redo
  a finished phase unless an amendment requires it.
- To update a review later, run the same strings again, add new rows to the log with the new
  date, give new ids to the records that were not there before and take them through the same
  phases.

## Workflows

Phases 5 to 8 repeat one task over many records. [workflows.md](workflows.md) has the notation,
how to run it with a workflow tool, with subagents or in sequence, and the rules. Each workflow
states the size from which it is worth using. Below that size, work in the main session.

The pilot, the protocol and the amendments stay outside the workflows.

### screen-stage-1

Phase 5, after the pilot. Worth using with more than 25 records.

```
workflow: screen-stage-1
input: protocol, batches            # rows of screening.md without a decision, 25 per batch
steps:
  - each: batch in batches
    parallel: 5
    do:
      agent: screener
      gets: criteria of the protocol, batch (id, title, abstract)
      does: decide include, exclude or unsure; exclude only on a clear failure of a criterion
      returns: [{ id, decision, reason }]
  - branch: the protocol asks for two reviewers
    do:
      each: batch in batches
      parallel: 5
      do:
        agent: second screener
        gets: criteria of the protocol, batch (id, title, abstract)
        does: the same task, without the first decisions
        returns: [{ id, decision, reason }]
  - combine:
      does: write the decisions to screening.md and list the records where the reviewers differ
  - branch: some records differ
    do:
      ask: whoever the protocol names resolves each disagreement
```

### screen-stage-2

Phase 6. Worth using with more than 5 records.

```
workflow: screen-stage-2
input: protocol, records            # rows that passed stage 1
steps:
  - each: record in records
    parallel: 5
    do:
      agent: assessor
      gets: criteria of the protocol, record (id, title, year)
      does: read_paper, then decide on the full text
      returns: { id, decision: include | exclude | not retrieved, reason, location }
  - combine:
      does: write the decisions to screening.md and list the records not retrieved
  - branch: some records were not retrieved
    do:
      ask: can the user supply these PDFs?
```

### citation-rounds

Phase 7.

```
workflow: citation-rounds
input: protocol, studies            # included studies whose citations were not searched yet
steps:
  - loop:
      max: the rounds of the protocol
      until: a round includes no new study
      do:
        - each: study in studies
          does: get_citations in the protocol's directions; save the result; log it
        - combine:
            does: give new ids to the records that are not in screening.md
        - workflow: screen-stage-1, on the new records
        - workflow: screen-stage-2, on the records that passed
        - combine:
            does: studies becomes the studies included in this round
```

### extract-and-check

Phase 8. Worth using with more than 5 studies.

```
workflow: extract-and-check
input: protocol, studies            # included studies
steps:
  - each: study in studies
    parallel: 5
    do:
      pipe:
        - agent: extractor
          gets: extraction form of the protocol, study.id
          does: read_paper and fill the form, with a location for every value
          returns: { id, fields: [{ field, value, location }] }
        - loop:
            max: 2
            until: the checker returns no mismatch
            do:
              - agent: checker
                gets: study.id, the extracted fields
                does: read_paper again and compare every value with the source
                returns: { id, mismatches: [{ field, extracted, source, location }] }
              - branch: there are mismatches
                do:
                  agent: fixer
                  gets: study.id, the mismatches
                  does: correct only the flagged values, from the source
                  returns: { id, fields: [{ field, value, location }] }
  - combine:
      does: write papers/<id>.md with the fields and the corrections; list any mismatch left
```
