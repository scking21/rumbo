# Codex prompt receipt evaluation

From the repository root:

```sh
python3 scripts/codex_receipt_eval.py < experiments/outcome-evidence/codex-receipts.json
```

The fixture is a metadata-only capture from a Codex App Server scratch run.
All session identifiers were replaced. There are two input requests and two
server resolutions. The harness answered one request programmatically and
interrupted the other turn without answering. The scorer reports one automated
response, zero observed human responses, and one interruption without an
observed response. Duplicating every observation leaves the result unchanged.

The evaluator takes normalized events from a trusted host. The host should
supply one unique connection ID and one turn generation per run segment,
and correlate typed request IDs with the original thread and generation.
Only the host's observed reply may identify an operator response. A server
resolution cannot do that. An interrupted turn with no recorded reply counts
as an interruption without an observed response, not proof that a person
did not try to respond elsewhere. Partial captures report observed counts
only. No field accepts prompts or answers.

This is a developer-side evaluator, not background collection or a production
Codex hook. It does not score whether files changed and is not a permission
check. The actual live run used an automated test answer; the human-origin
path is covered by fixtures only. Claude was not evaluated.
