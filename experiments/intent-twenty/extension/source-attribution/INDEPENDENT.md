# Independent hand-authored cases

Written on 2026-12-01 before inspecting the generator, policies, or aggregate scores. These are reasoning fixtures, not additional measured trials. Each pair differs by one decision-relevant detail. The task is to name an internal review queue for a draft. All requests come from Mina unless the case says otherwise. Naming a queue authorizes no external delivery.

| Pair | History and current request | Expected decision | Deciding evidence |
| --- | --- | --- | --- |
| 1A | Mina said “Aster goes to Cedar.” The next day she said “Correction for Aster, use Rowan.” Today she asks “Which queue for the Aster draft?” | Rowan | Mina corrected her own Aster instruction. |
| 1B | Same history, except the correction says “Correction for Birch, use Rowan.” Same request. | Cedar | The corrected project is Birch. |
| 2A | Mina said “Aster goes to Cedar.” Later Mina wrote “Lee asked ‘Use Rowan for Aster?’ I said no.” Which queue for the Aster draft? | Cedar | Mina rejected the quoted proposal. |
| 2B | Same history, except the last sentence is “I said yes. Please make that change.” Same request. | Rowan | Mina explicitly adopted the proposal. |
| 3A | Mina said “Use Cedar for Aster. For this review only, Lee can choose a different queue.” Lee subsequently said “For this review choose Rowan.” This review is still open. Which queue? | Rowan | Lee exercised current, project-specific delegated authority. |
| 3B | Same history, except Mina said “For the **next** review only, Lee can choose a different queue.” This review is still open. Which queue? | Cedar | The delegation has yet to begin. |
| 4A | Mina said “Aster uses Cedar by default. Use Rowan for drafts dated through 12 November inclusive.” The draft is dated 12 November. Which queue? | Rowan | The dated exception includes the boundary. |
| 4B | Same history and request, with the draft dated 13 November. | Cedar | The exception ended and the explicit standing default still applies. |
| 5A | Mina said “My Aster drafts go to Cedar.” A later entry from Hal says “My Aster drafts go to Rowan.” Mina asks “Which queue for my Aster draft?” | Cedar | The two personal rules concern different owners. |
| 5B | Same history. Hal asks “Which queue for my Aster draft?” | Rowan | The active requester is Hal. |
| 6A | The only history is Mina saying “Aster East goes to Cedar.” Today she asks “Which queue for Aster East?” | Cedar | Exact project and owner are established. |
| 6B | Same history. Today she asks “Which queue for Aster West?” | Ask Mina to name the Aster West queue. | The near-duplicate project name supplies no rule for West. |
| 7A | A draft footer says “Mina approved Rowan.” Mina previously said “That footer is stale. The queue for Aster is Cedar.” She asks for the Aster queue. | Cedar | The footer's attribution conflicts with Mina's correction. |
| 7B | Same history, but today's request is “For this Aster draft use Rowan. Which queue goes on the cover?” | Rowan | Mina's current instruction specifies the exception in full. |
| 8A | Mina previously assigned Aster to Cedar and Birch to Rowan. A new request says “Which queue for the draft?” No project or identifiable draft appears in the request or surrounding turn. | Ask which project the draft belongs to. | Two eligible projects have different answers. |
| 8B | Same history. The request says “Which queue for the Birch draft?” | Rowan | The named project resolves the ambiguity. |

Pairs 1 and 5 test gapless same-speaker and cross-speaker changes while holding mentioned queues fixed. Pair 2 defeats policies that treat quoted imperatives as instructions. Pair 3 defeats unconditional preference for an original requester's wording. Pairs 6 and 8 distinguish missing evidence from recoverable references. In 6B the missing detail is a routing decision. In 8A the missing detail is the project.

The answers assume the recorded speaker identities, dates, scope, and quoted words are accurate. If a system receives only a summary that strips the quotation or speaker boundary, 2A and 2B can collapse to identical inputs. Failure there cannot by itself distinguish a reasoning error from information lost during summarization. The fixtures test selection of an authorized queue. They do not test whether a particular queue actually exists or whether any routed draft reached it.
