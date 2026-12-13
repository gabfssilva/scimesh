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

Use the [research-worthiness workflow](workflows.md#research-worthiness) to explore,
challenge, refine and judge. Supply the framing and evidence above as the brief. Work in the
conversation unless the user asks for files. An assessment does not launch a study.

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
