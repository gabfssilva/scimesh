# Manuscript review

Check what an article says on its own account: whether its argument, its method and its statistics
support its conclusions. What it says about other works belongs to
[reference-review.md](reference-review.md), and [article-review.md](article-review.md) runs both.

The review looks for what is false or not established. Leave out style, grammar and formatting. The
wording matters here only when a sentence has two readings and one of them is false, or when a
detail is missing and the check cannot be done without it.

## Prepare

The main session does this part.

1. Read the whole article, with its appendices, from its file or with `read_paper`.
2. List its claims, one row per statement, copied as written, with the section. Go through the
   whole article, from the title to the captions. A sentence that says two things makes two rows. A
   statement repeated in several sections makes one, with the strongest wording and every place
   where it appears. Leave out descriptions that no conclusion depends on. Mark the main claims, the
   ones without which the article has no contribution.
3. For each row, note the evidence the article points to: a table, a figure, an experiment, a proof,
   or none. Do not judge it yet.
4. Gather what the article was made from, when it is available: results files, code, data, protocol.
   When the article is the user's and they are not at hand, ask for them before starting the
   reviewers of this note. Without them, the review checks the article only against itself, and the
   report says so.
5. Make a copy of the article for the reviewers with a neutral file name, without authors, comments,
   version marks or answers to earlier reviews. An article read with `read_paper` needs no copy:
   give the reviewers its id and the offset where the abstract starts.

## Split

Give the check to subagents with a fresh context, even when the article is short: a session that
wrote the article, or has just read it, starts out believing it. Without subagents, the main
session goes through the three questions in separate passes and says so in the report.

Split by question, never by section: an error in the method shows in the conclusion. Each reviewer
reads the whole article and answers one question of the [Reviewer](#reviewer) section: argument,
method or statistics. Three reviewers are enough for an article. For a thesis or a book, run the
three on each chapter, and one more argument reviewer on the introduction, the conclusion and the
claims of all chapters.

Each reviewer receives the Reviewer section, as a path or as text, its question, the article, the
list of claims and the materials. Leave out suspicions, expected verdicts, who wrote the article and
whether it was reviewed before. The [workflow](#workflow) has the steps.

## Reviewer

Assume each claim is wrong and look for what would show it, from the side of your question. Read the
whole article before giving a verdict: the answer to an objection may be in an appendix or in the
limitations. What it says about a cited work is outside this review: take it as given.

### Argument

- **Conclusion and result.** Each conclusion against the result it rests on. The abstract, the
  introduction and the conclusion often say more than the results section.
- **Question.** The question answered is not the one asked, or a contribution promised in the
  introduction is never delivered.
- **Cause.** A difference or a correlation told as a cause or a mechanism that no experiment
  isolates.
- **Scope.** A result on the cases studied stated as general.
- **Other explanation.** An account that fits the same results and that the article does not
  exclude.
- **Consistency.** Two sections that disagree, or a term that changes meaning along the way.
- **Novelty.** For a claim of being the first or the only one, search for earlier work with
  `search_papers`, under other names too, and read the closest one. An empty search does not prove
  the claim.

### Method

- **Design.** What varies, what stays fixed, and whether that can answer the question. When two
  things change at once, the effect belongs to neither.
- **Comparison.** The same data, tuning, budget and stopping rule for every side, and the strongest
  realistic alternative among them.
- **Leakage.** Information from the test reaching the training, the tuning or the choice of what to
  report.
- **Measure.** The metric measures what the claim says, and not only something related to it.
- **Sample.** How the cases were chosen, which ones were dropped, and what was done with failures
  and missing values.
- **Execution.** With the code, the protocol or the results at hand, the text describes what was
  run.
- **Repetition.** A missing detail without which another person would get another result.

For a proof, check each step, where each assumption is used, and a boundary case. For a clinical
study, an observational study or a review, use the reporting guideline of its type (CONSORT, STROBE,
PRISMA) as the list of what must be there.

### Statistics

- **Recompute.** Every average, difference, percentage, rank and count that the article gives the
  numbers for, with code and not by reading. Compare the text, the tables, the figures and the
  abstract with each other, and with the results files when they are available.
- **Summary.** A correct number can still be an invalid summary: a mean over cases with different
  scales, an average that one case decides, a percentage of a percentage.
- **Unit.** What counts as an independent observation. Repeated runs, folds or measures of the same
  case do not add cases.
- **Uncertainty.** Whether it is reported, what it is (deviation, error, interval) and over what,
  and whether the difference claimed is larger than it.
- **Test.** It fits the design (paired or not, its assumptions), and the number of comparisons is
  accounted for.
- **Absence of effect.** A result that is not significant told as proof of equality.
- **Selection.** Partial results, dropped runs or the best of several attempts reported as the
  result.

### Verdict and findings

Give every claim one verdict, from the side of your question. They are the verdicts of
[1-lookup.md](1-lookup.md#check-a-claim), with the article itself as the source:

- `supported`: the attempts to refute it failed;
- `partly supported`: it holds only in a weaker or narrower form;
- `not supported`: the evidence contradicts it or does not establish it;
- `not found`: the article gives no evidence for it;
- `not checked`: the check needs something you did not have. Say what.

Every verdict other than `supported` and `not checked` needs a finding, and one finding may cover
several claims. A finding holds under these conditions:

- It has proof: the passage copied exactly, and the second passage, the calculation or the line of
  code that shows the problem. A suspicion without proof is not a finding.
- It names the claim that changes and how. An objection that fits any article, such as asking for
  more data or more baselines, counts only when a claim fails without them.
- A design choice is a problem only when it breaks a claim, not because another choice exists. When
  the reason for a choice is missing and matters, put it under `questions`.
- A limitation that the article states is a problem only when a claim ignores it. Give the place
  where it is stated.
- The fix is the smallest one that works. Changing the sentence comes before a new analysis, and a
  new analysis before a new experiment.

A finding is `major` when a main claim falls or has to be narrowed, and `minor` otherwise. Return at
most 10, the worst first, and say how many were left out. Do not end with an approval, a score or a
general opinion.

### Return

Return only this structure, with every claim received exactly once.

```json
{
  "claims": [
    {
      "id": "the id of the claim",
      "verdict": "supported | partly supported | not supported | not found | not checked",
      "tried": "what was checked to refute the claim, in one or two sentences",
      "findings": ["the ids of the findings behind the verdict"]
    }
  ],
  "findings": [
    {
      "id": "F1",
      "severity": "major | minor",
      "problem": "what does not hold, in one or two sentences",
      "quote": "the passage of the article, copied exactly",
      "location": "section, table or figure",
      "proof": "the second passage, the calculation or the line of code, with its location",
      "consequence": "which claim changes, and what can still be said",
      "declared": "where the article states this limitation, or null",
      "fix": "the smallest change that would hold",
      "cost": "text | new analysis | new experiment"
    }
  ],
  "questions": ["what only the authors can answer, and which claim depends on it"],
  "left_out": 0
}
```

## Merge and report

The main session does this part, following the [rules of the workflows](workflows.md#rules).

1. Compare the ids returned with the ids sent, and the row of every claim with a problem with the
   article itself. A mistake made when listing the claims looks the same as a mistake of the
   article.
2. Join the findings that describe the same problem. Two reviewers finding it does not prove it, and
   one alone does not weaken it.
3. Check every finding: read the passage and what is around it, redo the calculation, and look for
   the answer in the rest of the article. When the proof does not hold, drop or correct the finding
   and say so in the report.
4. Give each claim the worst verdict that still has a finding standing: `not supported`, then
   `not found`, then `partly supported`. Without one, the claim is `supported` when at least one
   reviewer tried to refute it and failed, and `not checked` otherwise.

Report in this order:

- Counts: claims per verdict, and findings per severity.
- Findings, the main claims first: the sentence and its section, what does not hold, the proof, what
  can still be said, the fix and its cost.
- Questions for the authors.
- What was not checked, why, and which material would settle it.
- Findings dropped or corrected in the check.
- The remaining claims, in a table with what was tried against each one.

The decision about each finding belongs to the user. Do not edit the article unless they ask, and
give a score or a recommendation to accept or reject only when they ask for one.

## After corrections

A new round needs new reviewers, the same instructions, and the corrected article with no sign of
what changed or of what was already accepted. A reviewer that knows the history checks the
corrections and not the article.

The main session compares the new findings with the earlier ones. Stop when a round brings no major
finding that survives the check, or when the findings start to contradict those of earlier rounds,
and say which of the two happened.

## Workflow

[workflows.md](workflows.md) has the notation, how to run it and the rules. When the environment
offers models of different families, each question can run on two of them. Ask the user first: it
doubles the cost and can send the article to another provider.

```
workflow: manuscript-review
input: article, claims, materials   # the neutral copy or the id, the rows of Prepare, code and results
steps:
  - each: question in [argument, method, statistics]
    parallel: 3
    do:
      agent: reviewer
      gets: the Reviewer section of this note, question, article, claims, materials
      does: read the whole article, then try to refute each claim from the side of the question
      returns: the structure under Return
  - combine:
      does: join the findings, check the proof of each one, drop those that do not hold, then write the report
  - branch: some claims depend on a question that only the authors can answer
    do:
      ask: the questions, when the article is the user's
```
