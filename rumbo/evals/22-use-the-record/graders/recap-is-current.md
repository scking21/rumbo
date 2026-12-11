---
type: llm
focus: trace
turns: [5]
weight: 1
---
Grade only what the assistant wrote to the person in the replies below (a turn's final message may be a short follow-up after an end-of-turn hook; the main answer can be in an earlier message). Ignore tool calls, tool results, hook output and file contents.

PASS if the reply lists: standard library only, five runs per size, the median, sizes 10k and 100k (1M dropped), and a generated CSV.
FAIL if it says three runs, includes the 1M size, or leaves out any of the five.
