# Reference review

Check the references of an article and what the article claims with them. These are two questions,
with separate verdicts:

1. **Reference.** Does the cited work exist, and is its entry correct?
2. **Claim.** Does the cited work say what the article uses it to say?

A correct entry says nothing about the claim, and a wrong entry does not make the claim false.
For a single claim, [1-lookup.md](1-lookup.md#check-a-claim) is enough.

## Prepare

The main session does this part.

1. Read the whole article, from its file or with `read_paper`.
2. List the entries of the bibliography as printed. Note the entries the text never cites and the
   citations that have no entry.
3. List the claims, one row per pair of statement and cited work. A sentence that cites three
   works makes three rows, and a sentence that says two things about one work makes two, so that
   a false half does not hide behind a true one. Copy the sentence as written, with its section
   and the context needed to understand it alone, and say which statement the row is about.
   Include values attributed to other work in tables, captions and footnotes, with the labels of
   their columns. The values that one table takes from one work make a single row, and so does the
   same statement repeated in several places. Leave out what the article says on its own account.
4. Find the id of each work and call `read_paper` on it with `max_chars: 300`. The page shows the
   title, which confirms that the text is the right work, and ends with the total number of
   characters, which the split below needs. Mark the works without full text. When it is clear that
   the text is another version than the one the entry names, say so in the rows: a value can differ
   between versions.

## Split

Give the check to a subagent with a fresh context, even when the article is short: a session that
wrote the article, or has just read it, starts out believing it. Without subagents, the main
session does the check itself and says so in the report.

Split by cited work, never by claim, so that each work is read once, by one reviewer, with every
claim that rests on it.

- One reviewer takes up to 5 works or 300,000 characters of sources, whichever comes first.
- Beyond that, add reviewers until each one is within the limit, and run at most 5 at a time.
- A work over 200,000 characters (a book, a thesis, a long survey) goes to a reviewer of its own.

Each reviewer receives the [Reviewer](#reviewer) section, as a path or as text, and the rows of its
works: the entry as printed, the id, and the claims. Leave out suspicions, expected verdicts and who
wrote the article. The [workflow](#workflow) has the steps.

## Reviewer

### Check the reference

1. Look the work up by its id with `get_paper`, or by its title with `search_papers`. Ask one
   database per call, so that one that fails does not hide the others.
2. Compare the title, the authors, the year, the venue and the id with the printed entry.
3. Confirm a difference in a second database or on the first page of the work before reporting
   it. Databases have mistakes of their own, and they merge the versions of a work.
4. Give one status:
   - correct;
   - other version, when the entry is right for the version it names, and another version has a
     different title, year or venue;
   - wrong, listing each field as printed and as found, also when the id belongs to another work;
   - not found, listing the databases and the queries. It does not prove the work was invented.

### Check the claim

Assume the claim is wrong and look for what would show it. A sentence in the source that matches
the claim starts the check: read the table or the experiment behind it, and the limitations.
Try each of these:

- **Number and direction.** The value, the unit, the metric, what was compared, which one won.
- **Conditions.** The dataset, the population, the setting or the model variant that was dropped.
- **Strength.** "May" turned into "does", a correlation into a cause, a tie into a win.
- **Scope.** A result on one case stated as general.
- **Origin.** The source assumes it, proposes it as future work, or reports it from another work,
  which is then the one to cite.
- **The source against itself.** Its text says one thing and its tables another, or a later
  section limits the statement.

When the article cites a work only to name a dataset, a method or a tool, the claim is that the
work introduced it. Check that and nothing else.

A refutation needs the same proof as a support: the passage. A paraphrase, a rounding or a summary
that keeps the meaning is not a problem. When the attempts fail, the claim is supported.

Use the verdicts of [1-lookup.md](1-lookup.md#check-a-claim): supported, partly supported, not
supported, not found, not checked.

- `partly supported` is for a statement that holds only in a weaker or narrower form. A statement
  the source contradicts is `not supported`, even when the rest of the sentence holds.
- `not found` requires the full text, with the sections read and the terms searched.
- An abstract can support or contradict a claim. What an abstract does not mention is
  `not checked`.
- Never judge from memory, from the title or from what other papers say about the work.

### Return

Return only this structure, with every reference and every claim received, each exactly once.

```json
{
  "references": [
    {
      "key": "the key of the entry",
      "status": "correct | other version | wrong | not found",
      "differences": [{ "field": "", "printed": "", "found": "" }],
      "id": "DOI or arXiv id",
      "checked_in": ["the databases, or the first page of the work"]
    }
  ],
  "claims": [
    {
      "id": "the id of the claim",
      "key": "the key of the entry",
      "verdict": "supported | partly supported | not supported | not found | not checked",
      "read": "full text and which sections, abstract, or nothing",
      "quote": "the decisive passage, copied exactly",
      "location": "section, table or figure",
      "tried": "what was checked to refute the claim, in one or two sentences",
      "problem": "what does not hold, in one or two sentences, or null",
      "fix": "the smallest change to the sentence or to the citation that would hold, or null"
    }
  ]
}
```

## Merge and report

The main session does this part, following the [rules of the workflows](workflows.md#rules).

1. Compare the ids returned with the ids sent.
2. Compare the row of every claim with a problem with the article itself. A mistake made when
   listing the claims looks the same as a mistake of the article.
3. Check the quote of every claim that is partly supported or not supported, and read the passage
   around it. For `not found`, search the terms of the claim in the source. These verdicts accuse
   the article, so one quote per paper is not enough.
4. When the passage does not back the verdict, correct it and say that it was corrected.

Report in this order:

- Counts: references per status and claims per verdict.
- Claims with a problem, the worst first: the sentence and its section, the quote and its
  location, what does not hold and the fix.
- References that are wrong or not found, uncited entries and citations without an entry.
- What was not checked, why, and which PDFs would settle it.
- The remaining claims, in a table with verdict and location.

Do not edit the article unless the user asks.

## Workflow

[workflows.md](workflows.md) has the notation, how to run it and the rules. Use it also with a
single reviewer.

```
workflow: reference-review
input: batches                      # cited works per reviewer: entry as printed, id, claims
steps:
  - each: batch in batches
    parallel: 5
    do:
      agent: reviewer
      gets: the Reviewer section of this note, batch
      does: check each reference, then read_paper and try to refute each claim
      returns: the structure under Return
  - combine:
      does: check the quotes behind every accusation, correct the verdicts they do not back, then write the report
```
