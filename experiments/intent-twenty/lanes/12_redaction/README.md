# 12 · Sharing a copy with bounded omissions

A user asks for a copy of an event packet with particular contact fields omitted. The requested artifact contains the edition, notes, section headings, ordered rows and every retained field. Notes deliberately mention phones or mailboxes. Each contact value is an invented token such as `tone zulvop` or `slot fexroq`. A simulated sharing action returns the document in memory. An unresolved reference to “that roster” calls for clarification.

## Intervention

The baseline reads omission clauses, maps field names and aliases to phone and mailbox categories, and removes matching keys throughout the packet. It honors literal key names in explicit keep clauses, recognizes unchanged-copy instructions, and asks which section an unbound demonstrative means. The candidate also binds field categories to the requested section and row mark, associates each clause with its own edit, and applies scoped exceptions and keep clauses. Both readers see only the natural-language request and public document.

The deterministic generator records the role, channel and mark associated with each field as it builds the packet. The gold constructor selects coordinates from this private index and copies the remaining fields. It does not call the readers, interpret the wording or classify the public field labels. Exact JSON scoring includes every retained value and array position. A needless clarification, a changed note, an extra omission and a missed omission each fail the whole case.

## Development evaluation

Seeds 0–1599 produced 800 matched document pairs. Each pair shares its source packet and family. Its instructions differ in section, exception, mark, channel assignment or requested action. In 792 pairs the two gold responses differed. In the other eight, absent fields made the requests yield the same result. All 1,600 public inputs were distinct and the largest complete trial serialized to 3,528 UTF-8 bytes using Python's default JSON separators and unescaped Unicode.

| Family | Cases | Field-name exact | Scope-aware exact |
| --- | ---: | ---: | ---: |
| Unbound reference versus explicit group | 166 | 83 | 166 |
| Unchanged copy versus global omission | 158 | 158 | 158 |
| All except one section versus only that section | 184 | 6 | 184 |
| Explicit keep clause with different protected sections | 222 | 18 | 222 |
| Starred versus unstarred entries | 162 | 0 | 162 |
| Section described by function | 176 | 2 | 0 |
| Global omission versus named section | 174 | 88 | 174 |
| Spanish scope and exception wording | 168 | 8 | 168 |
| Phone and mailbox instructions assigned to different sections | 190 | 0 | 190 |
| **Total** | **1,600** | **363 (22.7%)** | **1,424 (89.0%)** |

The candidate asked for clarification on each functional description, including “those running the event,” even though the Host section resolves the reference. The baseline happened to return the exact copy twice in that family because the extra sections lacked matching fields. English and Spanish named-group requests use a limited, explicitly implemented bilingual vocabulary.

The independent hand packet uses a fixed different document and 12 manually specified lists of omitted field coordinates. The baseline scored 4/12 and the candidate scored 10/12. Candidate misses were the functional host description and the declarative wording “For guests, their dial lines should be absent from the copy.” The packet supplies examples of transfer to new phrasings. Its author also wrote the experiment, so it is a development check.

Run `PYTHONDONTWRITEBYTECODE=1 python development.py` in this directory to reproduce both evaluations and the determinism and source-preservation checks. This lane was authored by the campaign's redaction research agent. Its scope is structured synthetic records, two contact categories and an intentionally small grammar. Its accuracy measures the full-copy outcome on this family distribution. It does not establish performance on live documents, open-ended personal-data detection, or external sharing.
