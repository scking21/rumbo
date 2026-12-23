# 0.3.79 · A brief or a pasted record is not the user speaking

Claude Code plugin 0.3.79, built on 0.3.78.

Before: in a Claude cloud session, quotes that only an agent had reported became verified. The Stop hook looks for each quote in the user's messages, and there it found them in two places the user had not written:

- the capsule pasted into the session's brief, which holds every quote of the record;
- the brief itself. Rumbo already skipped briefs on a computer, where the app marks them as its own. A cloud session marks its brief `human`.

`carry` then told the next computer that the user had said those words, and the `NOT_HEARD` warning was gone.

After: a message that opens as a session brief does not count, whatever its mark, and a capsule is left out of any message it is pasted into. The words around a pasted capsule still count. A quote stays reported until the user says it.

Found by running 0.3.78 in Claude cloud sessions on 2026-12-23; [the cloud guide](CLOUD.md) lists what worked there.

Limits: a decision that the user made in one session and that reaches the next only as a brief stays `NOT_HEARD` there, unless its capsule says that a hook heard it. A damaged capsule without its end line, or its opening brace and key typed in a sentence, hides the words after it in that message. A brief without the app's first line still counts as the user's message.

Tests: `rumbo/tests/test_cloud.py`, `test_typed_words.py`.
