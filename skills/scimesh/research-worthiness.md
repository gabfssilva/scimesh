# Research-worthiness

Help the researcher decide which question deserves investment. Judge the strongest feasible
version that still answers their question. Explain what changed between the initial idea and
the version being scored.

## Frame the decision

1. Recover the original interest, intended contribution, background, data access, resources
   and constraints from the conversation. Ask only for missing details that would change
   the decision. State assumptions where a provisional assessment will do.
2. For a broad topic, derive distinct questions from competing explanations, contradictory
   results or limits of prior work. Explain each in plain language and compare what each
   could teach. Select the candidate that fits the researcher's interest and constraints.
   For a concrete proposal, start there. Keep a change of subject separate from a refinement.
3. State the problem, research question and contribution. For an empirical claim give its
   mechanism, prediction, null or competing account and a result that would count against
   it. For theoretical or exploratory work specify the proposition, counterexample or
   observation that would change the interpretation.
4. Use the [evidence levels](SKILL.md#pick-the-evidence-level) and their reporting rules.
   Use a lookup to check a specific claim and a survey to assess broader overlap. Ask before
   starting a systematic review. Search alternative names and neighboring fields, including
   negative results. Read the closest work and state what it already answers and what
   remains. An empty search leaves novelty uncertain.
5. Sketch a design. Name the strongest realistic alternative, what varies, what stays fixed,
   the unit of independent evidence, the measure and the main confounder. For a proof,
   identify assumptions and a boundary case. Specify the smallest check that could change
   the recommendation and what each outcome would mean. Label illustrative examples and
   distinguish proposed tests from completed ones.

Use the [workflow](#workflow) to explore, challenge, refine and judge. Supply the framing and
evidence above as the brief. Work in the conversation unless the user asks for files. An
assessment does not launch a study.

## Assess the proposal

For each dimension, develop a case grounded in the actual proposal. Give the strongest
support and objection you can substantiate, the effect of a feasible refinement, and any
residual risk. If evidence on one side is missing, say what is unknown. Distinguish a flaw
in the current design from an obstacle that survives redesign.

| Dimension | Question for the assessment |
|---|---|
| Originality | What does the closest study leave open? What would a replication or extension resolve? |
| Scientific relevance | Which explanation, assumption or finding could change? |
| Practical relevance | Which decision could change, for whom, and under what conditions? |
| Theoretical grounding | What supports the proposed mechanism or motivates the exploratory question? |
| Falsifiability | Which observation, proof or counterexample would discriminate between accounts? |
| Methodological feasibility | Can the design isolate the effect or establish the claim? |
| Operational feasibility | Are the data, permissions, time, compute and skills available for the proposed scope? |
| Generalizability | How far does the evidence reach relative to the stated claim? |
| Durability | What survives a change in tools, datasets or models? |
| Information value | What would a negative, null or inconclusive result teach us? |
| Follow-up potential | Which next questions would the result make answerable? |
| Researcher fit | How does this serve the researcher's interests, experience and goals? |

## Score each dimension after the argument

| Score | Anchor |
|---|---|
| 1 | Evidence shows a fundamental limitation for this dimension, even after a feasible repair. |
| 2 | A specific limitation calls for a substantial change in scope or method. |
| 3 | The proposal is adequate for the stated scope, with manageable limitations. |
| 4 | A concrete strength survives the main objection. |
| 5 | An exceptional strength is supported by a direct comparison or a decisive argument. |

Rate confidence independently. High means direct evidence addresses the decisive issue,
moderate means a consequential assumption remains, low means the judgment is provisional.
Limited evidence lowers confidence. It does not by itself justify a low score or a default
score of 3. State the assumption behind any provisional score and what would change it.

For example, a result confined to one language can answer a question about that language.
The same design provides weak support for a claim across languages. Evaluate scope against
the claim. Explain which dimensions drive this decision: a theoretical contribution can
have limited immediate practical use and still warrant pursuing.

## Decide

Use the [report template](templates/worthiness-report.md) in the user's language. For a
comparison, apply the same criteria to each proposal under consideration. Weigh the cost of
overlooking a promising idea alongside the cost of pursuing a weak one.

- **Proceed** when the contribution and a credible path to establish it are clear.
- **Pilot** when a bounded test can settle an uncertainty that changes the decision.
- **Reframe** when a specific repair preserves the original interest.
- **Investigate further** when missing evidence prevents a defensible decision. Name the
  source or observation that would settle it.
- **Abandon** only when a substantiated obstacle defeats the contribution even after a fair
  attempt to repair it. Explain why the repair fails, what remains valuable and what evidence
  could reopen the question.

A failed implementation, a narrow scope, disagreement among reviewers or a missing paper
alone does not settle the value of a topic. Avoid a numerical cutoff or an overall average.

## Workflow

[workflows.md](workflows.md) has the notation, how to run it and the rules. Here the agents
review the same question instead of splitting papers.

The main session prepares a neutral brief with the original interest, candidate questions,
constraints and verified evidence on both sides. Keep the sources and their limitations visible
throughout.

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
