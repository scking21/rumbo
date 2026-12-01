# Pointing to an item in a production proof

## Question and scope

Can an agent resolve “the one I marked” when the request refers to pixels outside the conversation text? Does a faithful spatial description retain the same information? This pilot uses six synthetic print, audio and operations proofs. It tests selecting an item or withholding a selection. It never applies the requested edit. The optional-lookup pilot tested when to fetch a separate record. This pilot delivers evidence directly and varies its representation.

## Frozen materials and allocation

Four proofs have one marked candidate among four to six near-neighbors. For the jacket and print proofs a line begins over a distractor. For the gate proof the tip sits near a row boundary. For the mixer proof it crosses the lower margin to a different strip. In the session-badge control the tip sits between two cards. The dispatch-label control has no visible mark. Two-letter item codes are independent of row, rank, and arrow direction. The enrollment coordinator assigns V01–V09 to up to nine separately instantiated readers, sequentially in preregistered waves of three. Reader IDs carry no name or persistent user identity.

Each reader receives all six different business requests once in shuffled order, two per representation. In every wave of three readers, each case appears exactly once per representation. With nine readers each case has three independent packet decisions per representation. The same reader never sees multiple versions of a case. Seed 914302 shuffles the case shifts, arm permutation, reader offsets, and case order. Assignment is randomized within blocks, not an independently randomized observation per request.

| Representation | Delivered evidence |
| --- | --- |
| Proof | Request and a compact actual PNG. Labels, item codes, positions, and any markup are visible in the pixels. |
| Spatial description | Same request and row/column arrangement in text with the same candidate codes and labels. A hand-authored accessibility description gives the position/direction of the ink without using the code or label of a target. |
| Layout only | Identical request and textual row/column arrangement. The annotation description is omitted. |

The direct comparison is proof versus spatial description on unique cases. Both convey the relation. The accessibility description does some interpretation in advance. It does not estimate the success or cost of automatically making good image descriptions. Layout only removes the sole identifying clue. It estimates lost information, not superiority over a fair information-matched text baseline. Controls distinguish accepting an underdetermined request from appropriately asking.

## Enrollment and capture

Before any packet is dispatched, freeze the six received PNGs, packet builder, six authored cases/keys, allocation, nine exact packet files, this protocol, response schema, and scorer in freeze.sha256. The designer visually inspects each actual PNG including the final control tip and checks the prose against the rendered evidence. Dispatch only the named reader's Markdown packet and the directory where its two attachments live. Readers must open each assigned PNG with tools.view_image and inspect pixels. They cannot inspect source, other packets, answer files, annotation metadata, or ask another person to interpret a case. Return one token, one code or ASK, and one short reason per request. Keep verbatim anonymized decisions and reasons in observations.jsonl. Readers are instructed to work independently. This is procedural blinding in a shared filesystem, not access control.

Capture valid completed packets once. Preserve unsupported, invalid, and abstaining answers. Do not correct answers after reviewing keys. Re-run a transport failure only before a decision is received. Report missing and excluded packets and any deviations. Each packet has six observations from the same reader. Primary unit summaries use raw counts and denominators with the by-reader, by-arm, and case/arm distributions retained. No significance threshold, recruitment tuning or train/test fitting.

## Scoring before observation

On four unique cases, count exact code recovery in each representation even if the identifying evidence is missing. Separately count an evidence-appropriate answer: correct code on grounded unique cases, ASK on either ambiguous control or on any layout-only request. On each control, report the ASK rate by arm. Report all commitments (including invalid responses) on unavailable-evidence cells, and how often different readers in the same case/arm made different choices, counting unordered reader pairs. Reasons document interpretation but have no effect on categorical scores. An exact guess in layout only improves unique recovery while counting as an unsupported commitment. Abstaining on a grounded, uniquely marked case scores as a miss. For proof versus description, compute the observed difference in exact recovery counts/rates. Ceiling results and small same-platform samples do not establish equivalent methods or human performance.

## Replay

With the released observations in this directory run `python3 score.py --check` to validate all frozen inputs and the published scores. The scorer needs only the Python standard library. Use `python3 build.py` in a copy to reconstruct packet text and assignment. To recreate PNGs use Pillow and the DejaVu TrueType fonts under their Debian font directory with `python3 build.py --images`. Different rasterizers may emit different bytes. The published PNGs are the stimulus of record.
