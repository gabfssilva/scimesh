# Search log

One row per call. `S` rows are database searches and `C` rows are citation searches. A search is
complete when the database did not fail and it returned fewer records than were asked for and
fewer than the database's limit.

| Id | Date | Type | Database | String or source study | Asked | Returned | Complete | File |
|---|---|---|---|---|---|---|---|---|
| S01 | YYYY-MM-DD | database | openalex | Q1 | 1000 | | yes | searches/S01-openalex.json |
| C01 | YYYY-MM-DD | citations out | openalex | R012 | 500 | | yes | searches/C01-R012-out.json |
