# Screening record

One row per unique record. Reasons are criterion codes from the protocol.

- Stage 1: `include`, `exclude` or `unsure`.
- Stage 2: `include`, `exclude` or `not retrieved`.
- With two reviewers, add the columns `Stage 1 (B)` and `Reason 1 (B)`, and write the resolved
  decision in `Stage 1`.

| Id | Title | Year | DOI or id | Found by | Stage 1 | Reason 1 | Stage 2 | Reason 2 | Note |
|---|---|---|---|---|---|---|---|---|---|
| R001 | | | | S01 | | | | | |

## Duplicates

One row per record merged into another. The number of rows is the number of duplicates removed.

| Kept | Removed (DOI or id) | Found by | Rule |
|---|---|---|---|
| R001 | | S02 | same DOI |
