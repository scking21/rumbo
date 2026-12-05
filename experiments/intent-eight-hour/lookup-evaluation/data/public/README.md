# Paired decision lookup tasks

Each JSONL line supplies an independent question for a personal assistant. Each question has one source record. The verbatim record is one whole turn in the short user history. Optional context turns provide background. The focus field locates a topic string in the record. The group field links questions that share the same history and source record. Treat IDs and line order as opaque.

Use `report` when the recorded information resolves the particular question, including an explicitly supported negative answer. Use `review` when the particular answer would require a missing fact or an assumption. A statement about the status of a decision can resolve a question about that status.
