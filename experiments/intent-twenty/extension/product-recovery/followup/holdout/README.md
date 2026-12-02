# Independent source-quote retrieval study

This held-out study contains 24 independently written, fictional conversations about local decisions. The author did not inspect any implementation, study examples, results, or earlier answer keys. Each example stands on its own.

`cases.json` provides the questions, focus phrases or item IDs, optional scopes, version-1 records, and chronological conversation turns. The order of items in a record need not match the order of the conversation. `gold.json` stores one independently authored judgment for each question. Join the two arrays by case ID. Treat each evidence and history list as a set.

A report requires one current item that answers the question, along with an exact whole human turn supporting the answer. Interpretation also depends on the requested scope, source context, later turns, and relevant revisions. A review indicates that a plausible candidate needs human judgment or lacks a requested value. A no-match judgment indicates the absence of a relevant active item. A question about a stated preference can be answered by the preference itself.

Evidence lists contain relevant current item IDs. History lists contain all of their ancestors, with shared ancestors listed once. True negative cases have empty evidence and history. Judge the requested action and both ID sets before reading the rationale.

Initial sealing used SHA-256 over the exact UTF-8 bytes of both JSON files and this README. Verify them from this directory with `sha256sum -c SHA256SUMS`.
