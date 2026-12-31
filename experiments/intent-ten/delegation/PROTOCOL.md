# What did the user delegate?

For one visible user turn, identify the holder of each of three roles.

1. **Choose.** Who is assigned to determine which option to use?
2. **Execute.** Who is assigned to carry out the selected option? Research, a suggestion and a shortlist can be preparatory work.
3. **Authorize.** Who has an explicitly named right to approve or block the implementation? This identifies a person with a right. It does not assert that approval has happened or that a veto holder must affirmatively clear every action. Use `none` only for an explicit waiver. Silence yields `unknown`.

Answers are `assistant`, `user`, a person's displayed name, `joint` for an explicit user–assistant joint assignment, `none` as defined above, or `unknown` when the message does not settle the role. Single named roles do not imply permission to take any other action. The input is a user message, without assistant recaps, retrieved items, or a history of status changes.

**Design.** Finish the three deterministic readers using eight examples in two development families (venues and scheduling notices). Save the reader and development-file hashes before writing test messages. Author contrastive pairs in new subject-matter families. Save reference outcomes separately from the messages and before the first held-out run. Keep failures from that run. No resampling or model calls. One investigator writes all the material. The independent answer key is hand-specified, not extracted by any reader. This is implementation separation, not independent human annotation.

**Comparisons.** The whole-task baseline identifies one salient lead using clause-subject votes and assigns that lead to recognized roles. The nearest-person baseline binds each job word to its closest person anywhere in the turn. The candidate uses the same action vocabulary and person detector but binds within clauses, handles simple ownership phrases and imperatives, and can withhold an assignment. Each has the same entry point from text to three answers.

**Measures.** Count exact three-role answers, correct individual roles and pairs with both variants fully correct. Count wrongly named holders separately from silence on a known role, false named holders on an undetermined role, and unsupported assignment to the assistant. Report which roles suffer. For a who-question that requires a settled identity, withholding a known answer is a proxy for needless clarification. In an unprompted handoff, an unknown role alone does not require a question. Include same-owner controls, missing information, explicit waivers, a named veto holder, and third-party pass-through or advice. Report ties and cases when a baseline succeeds and the candidate fails.
