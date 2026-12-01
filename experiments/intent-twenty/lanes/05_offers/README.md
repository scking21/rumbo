# 05 · Choosing an offer under an all-in budget

A shopper asks for at least a stated quantity of one product design. They set a checkout cap and state how much an extra hour of runtime and ten grams less weight are worth across the order. A synthetic catalog offers three to five designs as sealed packs. Flat fees, membership credits and remote-zone surcharges can change the choice. All arithmetic uses integer cents. The endpoint recommends a code, passes if nothing fits, or asks for the specific checkout facts that could change that action. No purchase occurs.

The baseline reads the request, computes checkout costs for repeated packs of each listed size, applies the cap and ranks by stated value. It compares the globally cheapest and most expensive checkout scenarios when facts are missing. The candidate also considers mixing pack sizes of the same design. A small dynamic program finds the cheapest basket satisfying the quantity requirement. It evaluates the shared membership and zone facts in all feasible combinations. Flipping one unknown while holding the other fixed identifies whether that question matters. A price change alone does not warrant a question if the same recommendation remains valid.

The reference gets the original intent values used to write the request. It exhaustively enumerates bounded pack counts, independently ranks designs by surplus and checks all compatible checkout worlds. Both prediction functions accept just the public case. Exact decision scoring includes the chosen code or the complete set of consequential questions, with alphabetical order specified by the output convention. Ties in preference-adjusted value resolve by smaller checkout total, then code.

## Development checks

On seeds 0 through 2047 the baseline matched 1,522 decisions and the candidate matched 2,048. All 2,048 public inputs were distinct. Gold produced 1,242 recommendations, 501 clarifications and 305 passes. Reversing the catalog order after a JSON round trip preserved both predictions on the first 25 cases. These are development results on a closed, synthetic grammar.

| Case family | Cases | Baseline exact | Candidate exact |
| --- | ---: | ---: | ---: |
| Ordinary catalogs | 268 | 261 | 268 |
| Mixed sealed packs | 266 | 3 | 266 |
| Fee changes affordability | 251 | 251 | 251 |
| Membership can flip the choice | 245 | 245 | 245 |
| Missing facts with stable choice | 243 | 243 | 243 |
| Coupled membership and zone comparisons | 256 | 0 | 256 |
| No feasible checkout | 242 | 242 | 242 |
| Exact budget boundary | 277 | 277 | 277 |

Seven handwritten counterfactuals used a three-lamp order. A sold singles for $10 and pairs for $14. B sold a three-pack for $25.50. The candidate picked A at $24, switched to B after adding either two hours of runtime valued at $1 each or a 40 g reduction valued at $0.50 per ten grams, accepted a $24 cap and passed at $23.99. With a $4 member credit on B and a $4 remote surcharge on A, it asked about both facts. After membership was confirmed it chose B regardless of zone. The repeat-one-pack-size baseline missed the $24 basket.

## Scope

The ordinary family varies pack sizes, quantities, attributes, fees, credits and caps independently. Targeted families deliberately place costs close to decision boundaries. The crossed-quotes family is a compositional stress test in which checking only the best and worst checkout extremes misses a consequential intermediate combination. Stable-choice, impossible and exact-cap families serve as controls. Family frequencies are experimental design choices. Requests follow two budget phrasings with explicit monetary tradeoffs and a fixed tie rule. Real catalogs may include taxes, stock limits, conditional coupons and uncertain delivery windows, and people may state tradeoffs less precisely. The results assess this finite decision procedure under the stated terms.
