# Independent review of the sealed recurrence labels

The scorer reviewed all 24 public cases, their handwritten answers and their rationales before reading model code or predictions. The model SHA-256 was e5de8459efdd299397084cc51c7c38eb03a710bb0c55e70c42f0ea4dd0e659ac and the holdout SHA-256 was 07026f2d08cbb47c9d5fe404f71e3147250eb41af06ed73c22a6b9139b7da368. Both matched the assigned freeze. The review found no disputed answers or rationales. Every case stays in the denominator.

| Case | Independent calendar check |
|---|---|
| rec-01 | Keep Jan 5 and replace Jan 19 with Jan 22. The original phase then gives Feb 2, Feb 16 and Mar 2. |
| rec-02 | Jan 22 becomes the anchor, giving Feb 5 and Feb 19. Mar 5 comes after the window. Jan 5 is still due. |
| rec-03 | Four-week steps from May 6 give Jun 3, Jul 1 and Jul 29. A one-off changes only Jun 3 to Jun 5. |
| rec-04 | Jun 5 plus 28 and 56 days yields Jul 3 and Jul 31. The May start precedes the window. |
| rec-05 | In leap year 2024 the original fortnight includes Feb 16, Mar 1, Mar 15 and Mar 29. Move Mar 1 to Feb 28. |
| rec-06 | Feb 16 precedes the move. Counting 14 and 28 days from Feb 28 gives Mar 13 and Mar 27. |
| rec-07 | Sep 4 is still due. Moving Sep 18 to Sep 20 puts it past the Sep 19 cutoff. |
| rec-08 | Aug 19 plus 14, 28 and 42 days yields Sep 2, Sep 16 and Sep 30. All three fall in the window. |
| rec-09 | The first Wednesdays are Nov 6, Dec 4 and Jan 1. Adding two weeks gives Nov 20, Dec 18 and Jan 15. |
| rec-10 | Month ends in the window are Jan 31, Feb 29 and Mar 31 in 2024. |
| rec-11 | A last-day fallback produces Apr 30 and Jun 30 on either side of May 31. |
| rec-12 | Oct 10 plus 28, 56 and 84 days gives Nov 7, Dec 5 and Jan 2 inclusive. An earlier completion is immaterial. |
| rec-13 | The Apr 8 due date establishes Apr 22, May 6 and May 20. The later completion date gives no replacement due date. |
| rec-14 | Jul 1/15/29 and Jul 8/22 are both possible. The Jun 24 completion cannot decide between them. |
| rec-15 | The move fixes Mar 5. One-off gives later Mar 17 and Mar 31 while restart gives Mar 19. Clarification affects this window. |
| rec-16 | After skipping Jan 17, the first three remaining are Jan 3, Jan 31 and Feb 14. |
| rec-17 | The query starts on the skipped Jan 15. The remaining fourteenth-day slots are Jan 29, Feb 12 and Feb 26. |
| rec-18 | Four slots from Nov 18 through Dec 30 inclusive at 14-day intervals. |
| rec-19 | Stopping before Dec 30 leaves Nov 18, Dec 2 and Dec 16. |
| rec-20 | Jan 30 and Mar 30 equal the two inclusive endpoints. February has no 30th. |
| rec-21 | The Mar 18 slot moves inside the window to Mar 21. Apr 1 and Apr 15 keep their original phase. |
| rec-22 | Feb 3 and Feb 17 precede both the move and the end of the query. |
| rec-23 | Both policies include Jan 31 and Mar 31. Only one includes Feb 28. Clarification affects the window. |
| rec-24 | A change scheduled for March cannot affect the Feb 3 and Feb 17 slots through Mar 2. |

Before opening the predictions, the scorer retained the three primary matched pairs in the packet (01/02, 03/04, 05/06). Each pair requires both exact answers to count as a successful distinction. Per-model accuracy and paired item-level gains/losses use full answer equality on all 24 cases. An incomplete date list is a miss.
