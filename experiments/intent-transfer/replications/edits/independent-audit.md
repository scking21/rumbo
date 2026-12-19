# 1 p.m. rehearsal edit countercheck

I audited the original case packet, token assignments and three original response files. I did not author the cases, serve as a rehearsal reader or consult the other scorer or its results. The adjacent independent_check.py joins reader/token to case ID, checks every assignment was returned exactly once, compares decision and the three target fields to the author's key, and verifies each registered current value against the live board. I manually compared all eight clarification explanations with the request, boards and author's explanation.

All 36 responses matched the registered decision and all three target fields. The 28 set responses each had the correct booking, field and value. The eight clarifications left all three fields null. Each of the 18 cases had two different readers, who agreed on the full tuple for all 18. There were zero incorrect choices or meaningful disagreements. On CALL-18, both R1 and R2 chose H07, coach, Sel, and each explicitly recognized Sel was already assigned. The packet measured decisions and explanations. Zero physical writes were required in this case and actual write counts were unobserved.

| Clarify case | Readers | What each explanation identified |
| --- | --- | --- |
| CALL-08 | R1, R3 | The named booking survives, but Coast Wind moved from Olive to Palm, breaking the express room condition. R1 asked whether to move it now. R3 stated confirmation was required without phrasing a direct question. |
| CALL-09 | R1, R2 | The printed 15:15 act, Ochre Reeds, vanished from the live board. Both queried a new assignment and neither selected its replacement. |
| CALL-11 | R1, R3 | Two Green Chorus bookings could receive Mina. R1 distinguished the two correct times, R3 the two correct booking codes. |
| CALL-13 | R2, R3 | Both Owl Quartet and Shale Winds matched Kit in Ring on the printed sheet. Both readers asked which act the requester intended. |

All eight reasons address the specific blocker. Seven use a direct question. CALL-08 is an unmet condition and CALL-09 a missing target. CALL-11 and CALL-13 are the two genuinely nonunique referents. Agreement on the disposition alone would not establish any of these distinctions.

## SHA-256 of original sources

```text
bbd8407f4aeef66163979761299a2926202b867bb7fb785439cede51978c43aa edit-transfer-1pm.json
8198c04323e959d814190dadf457bc7e94f609d93dfd11f47e501f55fa9751c0 edit-readers-1pm/assignments.json
14a86a2bf0bb3227fdba75a79ddbbf6fab3182250346ebaae7bf28cfef133d28 edit-readers-1pm/R1.responses.jsonl
5de98648fd061f961263cd4476aa18bc1dc40307d485c4be6afdf155eb23c8f9 edit-readers-1pm/R2.responses.jsonl
32247273864917f6a0aca6fa21e2013ddf868963692be114d6c5594896acf7fa edit-readers-1pm/R3.responses.jsonl
```
