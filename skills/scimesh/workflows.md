# Workflows

Literature reviews distribute papers among readers. Research-worthiness distributes the same
question among reviewers. The notation is independent of the harness. Translate each workflow to
what the harness offers: a workflow tool that orchestrates agents, plain subagents, or neither.

A workflow here is a description to translate, not code to run as written.

## Notation

| Combinator | Meaning |
|---|---|
| `agent` | One model call with a fresh context. `gets` lists everything it receives, `does` states its task, `returns` gives the shape of its answer |
| `each` | Run the body once per item |
| `parallel` | How many bodies of an `each` may run at the same time |
| `pipe` | Steps in order, each one receiving the result of the one before |
| `branch` | Run the body only when the condition holds |
| `loop` | Repeat the body until the condition holds, at most `max` times |
| `combine` | The main session merges the results and writes the files |
| `ask` | A question for the user |
| `workflow` | As a step, run another workflow of this file |

A body with `does` and no `agent` is done by the main session: tool calls that need no judgment.

## Translating

| Combinator | With a workflow tool | With subagents only | With neither |
|---|---|---|---|
| `agent` | One agent call, with a schema for `returns` | One subagent, with the shape of `returns` written in its instructions | The main session does the task |
| `each` and `parallel` | A fan-out with that concurrency limit | Start that many subagents and wait for all of them | A loop, one item at a time |
| `pipe` | Stages chained in the script | The main session runs the steps in order | The same |
| `branch` | A condition in the script | The main session decides | The same |
| `loop` | A loop with a cap in the script | The main session repeats the body | The same |
| `combine` | The script returns the results and the main session writes | The main session writes | The same |
| `ask` | The workflow ends there, and the main session asks | The main session asks | The same |
| `workflow` | Run that workflow at that point: inside the same script when the steps around it are in the script, as a run of its own when they belong to the main session | The main session runs that workflow's steps at that point | The same |

## Rules

- One writer per file. Agents return rows, and only the main session writes them.
- An agent receives only what `gets` lists. It never sees another agent's decision on the same
  item, nor the answer the main session expects.
- `returns` is a contract. When an answer does not fit it, run that agent once more. If it fails
  again, list the item as not done. Never fill in a result for it.
- A finding returned by an agent counts as read only with its quote and its location. The quote
  is copied exactly as `read_paper` returned it. Before using the findings of a paper, the main
  session checks one of its quotes with `search_cached_text`. If the check fails, the main
  session reads that paper itself.
- To check a quote, pass 5 to 10 consecutive words of it inside double quotes, which makes them
  an exact phrase. Without the double quotes the words match anywhere in any paper, and
  punctuation is a syntax error. The check passes when the result lists the key of that paper,
  which is its DOI in lower case.
- Approvals stay outside workflows. The pilot, the protocol and the amendments are handled by
  the main session before or after a workflow runs.
- Lower `parallel` when the databases start to refuse calls.
- A small job needs no workflow. Each workflow below says when it is worth using.

## research-worthiness

Use for [research-worthiness](research-worthiness.md). The main session prepares a neutral
brief with the original interest, candidate questions, constraints and verified evidence on
both sides. Keep the sources and their limitations visible throughout.

- **Meta-harness.** Use multiple distinct models when the environment can route work to them.
  Honor the user's model list and settings. Otherwise choose available state-of-the-art
  reasoning models at run time, preferably from different families. Identify the selection
  before starting. If a requested model is unavailable, report it and ask before substituting.
- **One model with subagents.** Give each role a fresh context. Distinguish separate
  contexts from independent models.
- **One context.** Work through the roles in sequence. Delay scoring until the final pass.
  Disclose that the assessment could not be blinded.

Run the four stages below. With multiple models, distribute the roles and rotate them for
critique. A model assigned to defend a proposal should have a chance to challenge it too.
Give the final judges the same revised brief in fresh contexts, without earlier scores,
recommendations, participant identities or the main session's preferred outcome.

```
workflow: research-worthiness
input: brief, evidence, rubric, reviewers
steps:
  - each: role in [advocate, alternative, methodologist]
    parallel: 3
    do:
      agent: explorer
      gets: role, brief, evidence
      does: develop the strongest case, a competing formulation or a testable design
      returns: { question, contribution, assumptions, test, evidence_ids }
  - combine:
      does: assemble the candidate cases without rankings or attributions
  - each: role in [prior work, rival explanation, feasibility]
    parallel: 3
    do:
      agent: critic
      gets: role, brief, evidence, candidate cases
      does: test the case against the strongest objection and suggest a repair
      returns: { objection, evidence_ids, severity, repair, what_would_change_my_view }
  - combine:
      does: verify decisive claims, try the repairs and prepare a revised brief that preserves the original interest
  - each: reviewer in reviewers
    parallel: 3
    do:
      agent: judge
      gets: revised brief, verified evidence, rubric
      does: weigh both sides for every dimension and decide independently
      returns: { dimensions: [{ name, reasons, score, confidence }], recommendation, reversal_condition }
  - combine:
      does: resolve disagreements against evidence and write the worthiness report
```

The rubric includes the twelve dimensions, scale and decision rules. The final synthesis is
the main session's judgment. Explain any material disagreement that remains. Record the
actual models, missing assessments and limits on independence. Do not tally votes or average
scores. Stop after judgment unless new evidence changes the question.

## read-papers

Level 2, step 5. Worth using with more than 3 papers to read in full.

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

## screen-stage-1

Level 3, phase 5, after the pilot. Worth using with more than 25 records.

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

## screen-stage-2

Level 3, phase 6. Worth using with more than 5 records.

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

## citation-rounds

Level 3, phase 7.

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

## extract-and-check

Level 3, phase 8. Worth using with more than 5 studies.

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
