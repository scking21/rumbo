# Experiment roster

Each row identifies a separately instantiated research agent and one experiment. The links include the algorithm, development checks and limits of that experiment. The file-location agent asked its separately instantiated blind reviewer to author the recurrence experiment after the reviewer returned independent retrieval cases.

| Experiment | Question | Research agent |
| --- | --- | --- |
| [File and batch size limits](lanes/01_units/README.md) | What does the limit apply to, and is the cutoff inclusive? | `tw01_units` |
| [Ranking and ties](lanes/02_topk/README.md) | When should the result include a tied boundary or filter the input? | `tw02_topk` |
| [Locating a similarly named file](lanes/03_search/README.md) | Which folder, reference file, or recency condition identifies the artifact? | `tw03_search` |
| [Matching people to items](lanes/04_alignment/README.md) | Does “respectively” specify a unique assignment? | `tw04_alignment` |
| [Buying within a total budget](lanes/05_offers/README.md) | Which package and fee combination meets the stated constraints? | `tw05_offers` |
| [Recurring tasks](lanes/06_frequency/README.md) | Which dates satisfy the requested recurrence, exceptions and end? | `tw03_search/hand` |
| [Activities that may proceed](lanes/07_dependencies/README.md) | Which tasks meet every prerequisite that matters? | `tw07_dependencies` |
| [Rounding a ledger](lanes/08_rounding/README.md) | Did the user ask to change the stored values, the display, or the final total? | `tw08_rounding` |
| [Imperfect catalog codes](lanes/09_catalog_codes/README.md) | Do the visible code and descriptors identify a unique model? | `tw09_catalog_codes` |
| [Incremental decision lookup](lanes/10_index/README.md) | Can repeated current-state queries be accelerated with the same answer? | `tw10_index` |
| [Complete evidence under a character limit](lanes/11_budget/README.md) | Which action can the receiving agent support from the material that fits? | `tw11_budget` |
| [Requested omissions from a copy](lanes/12_redaction/README.md) | Exactly which fields did the user ask to remove or preserve? | `tw12_redaction` |
| [Conditional permission](lanes/13_conditions/README.md) | Does the partial evidence satisfy a necessary or sufficient condition? | `tw13_conditions` |
| [Distribution of scarce units](lanes/14_allocation/README.md) | What counts as fair when groups, people and explicit weights differ? | `tw14_allocation` |
| [Converting tables for import](lanes/15_csv/README.md) | Which identifiers, empty fields, quoted values and columns must survive? | `tw15_csv` |
| [Historical state](lanes/16_asof/README.md) | Is the user asking what applied then or what was known then? | `tw16_asof` |
| [Constrained performance choices](lanes/17_tradeoff/README.md) | Which configuration respects a latency or accuracy limit using the intended units? | `tw17_tradeoff` |
| [Selecting a release version](lanes/18_versions/README.md) | Which stable or preview build is actually within the requested range? | `tw18_versions` |
| [Properties of the same item](lanes/19_facets/README.md) | Must two properties hold on the same child entry? | `tw19_facets` |
| [Describing changes between artifacts](lanes/20_changes/README.md) | Which differences count when order, duplicate occurrences and identity have different meanings? | `tw20_changes` |
