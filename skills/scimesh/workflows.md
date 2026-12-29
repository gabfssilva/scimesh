# Workflows

How to read and run the workflows of this skill. Each note defines its own, for the steps that
repeat one task over many papers or many reviewers. The notation is independent of the harness.
Translate each workflow to what the harness offers: a workflow tool that orchestrates agents,
plain subagents, or neither.

A workflow is a description to translate, not code to run as written.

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
| `workflow` | As a step, run another workflow of this skill, from the same note or from one it links to |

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

## Example

A generic workflow, only to show the notation: translate documents, with a review of each
translation.

```
workflow: translate-documents
input: documents, glossary
steps:
  - each: document in documents
    parallel: 3
    do:
      pipe:
        - agent: translator
          gets: document, glossary
          does: translate the document with the terms of the glossary
          returns: { id, translation, missing_terms }
        - loop:
            max: 2
            until: the reviewer returns no errors
            do:
              - agent: reviewer
                gets: document, translation, glossary
                does: compare the translation with the original
                returns: { id, errors: [{ passage, problem }] }
              - branch: there are errors
                do:
                  agent: fixer
                  gets: document, translation, errors
                  does: correct only the flagged passages
                  returns: { id, translation }
  - combine:
      does: write one file per translation and list the errors left
  - branch: some terms are missing from the glossary
    do:
      ask: how should these terms be translated?
```

With subagents only, the main session starts up to 3 translators at a time. For each translation
it runs a reviewer and, when there are errors, a fixer, at most twice. Then it writes the files
and asks about the missing terms.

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
  which is its DOI in lower case, or `pmlr:` and its path for a paper on PMLR without a DOI.
- Approvals stay outside workflows. The main session asks for them before or after a workflow
  runs.
- Lower `parallel` when the databases start to refuse calls.
- A small job needs no workflow. Each workflow says when it is worth using.
