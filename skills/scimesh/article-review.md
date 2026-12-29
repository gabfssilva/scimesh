# Article review

Review a whole article or draft. The work is divided between two notes:

| Note | Question | Use it alone when |
|---|---|---|
| [reference-review.md](reference-review.md) | Do the cited works exist, and do they say what the article claims with them? | The request is about citations, the bibliography or related work |
| [manuscript-review.md](manuscript-review.md) | Do the argument, the method and the statistics of the article support its conclusions? | The request is about the article's own results and reasoning |

This note says how to run them together. Read both before starting.

## Prepare once

Read the article once and make both lists of claims in the same pass, following the Prepare section
of each note.

- What a sentence says about a cited work goes to the reference review.
- What it says on the article's own account goes to the manuscript review.
- A sentence that does both makes one row in each. "Our method beats X [12], which reaches 81%" says
  that work 12 reports 81%, and that the result of the article is better.
- For each row of the manuscript review, note the rows of the reference review it rests on: a value
  copied from another work, a method taken from it, a gap the article says it fills. A claim that
  one thing caused a difference rests on every row that says what else is equal or different.

## Run

The two reviews do not depend on each other, so their reviewers can run at the same time, at most 5
at a time. Each reviewer receives only what its note lists. The links between the two lists stay
with the main session.

Follow each note up to the check of its findings. The report is a single one, below.

## Report

Before writing, follow the links made in Prepare. For every row of the reference review with a
verdict other than `supported`, check the article's own claims that rest on it. Neither review sees
this alone. A comparison falls when the cited work does not report the value, or reports it under
other conditions, even when the arithmetic is right. When the row is `not checked`, say only that
the claim rests on a citation that was not checked.

A claim that changes in this step gets a verdict and a finding of the manuscript review, marked as
found here, and enters the counts.

Report in this order:

- Counts of both reviews: references per status, claims per verdict, findings per severity.
- The problems of both, in one list, the ones that affect the main claims first. Give each one the
  fields its note asks for, and say which review found it.
- Questions for the authors.
- References that are wrong or not found, uncited entries and citations without an entry.
- What was not checked, why, and what would settle it.
- The remaining claims, in one table per review.

After corrections, run the manuscript review again in full, as its note says. In the reference
review, repeat only the rows that changed.

## Workflow

[workflows.md](workflows.md) has the notation, how to run it and the rules.

```
workflow: article-review
input: article, materials
steps:
  - combine:
      does: read the article, list the claims for both reviews and the links between them
  - workflow: reference-review, on the cited works and their claims, without its report
  - workflow: manuscript-review, on the article's own claims, without its report
  - combine:
      does: check the own claims that rest on a citation with a problem, then write one report
```
