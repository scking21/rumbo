"""Human-specified outcomes, independent of the generator and model table."""
from experiment import INSTRUCTION, baseline, candidate

a, b = "the host is present", "the pass is valid"
door, desk = "use the side entrance", "sign in at reception"
yes = {"answer": "yes", "choice": door}
no = {"answer": "no"}
open_ = {"answer": "open"}
ask = {"answer": "ask", "statement": a}


def public(rule, values, alternative=None):
    return {"request": INSTRUCTION,
            "choices": [door, desk] if alternative else [door],
            "rules": [rule, alternative] if alternative else [rule],
            "checklist": [{"statement": name, "answer": answer}
                          for name, answer in zip((a, b), values)]}


examples = [
    (public(f"You may {door} only if {a}.", ["yes"]), open_),
    (public(f"You may {door} only if {a}.", ["no"]), no),
    (public(f"If {a}, you may {door}.", ["no"]), open_),
    (public(f"You may {door} if and only if {a}.", ["no"]), no),
    (public(f"You may {door} if and only if {a}.", ["yes"]), yes),
    (public(f"Do not {door} unless {a}.", ["yes"]), open_),
    (public(f"Unless {a}, you may {door}.", ["no"]), yes),
    (public(f"Unless {a}, you may {door}.", ["yes"]), open_),
    (public(f"You may {door} if {a} or {b}.", ["unknown", "yes"]), yes),
    (public(f"You may {door} only if both {a} and {b}.", ["unknown", "no"]), no),
    (public(f"You may {door} if and only if {a}.", ["unknown", "yes"]), ask),
    (public(f"You may {door} if {a}.", ["unknown", "yes"], f"If {b}, you may {desk}."),
     {"answer": "yes", "choice": desk}),
    (public(f"You may {door} only if {a}.", ["no", "yes"], f"You may {desk} only if {b}."), open_),
    (public(f"Consider whether {a} and whether {b}. If either answer is yes, you may {door}.",
            ["unknown", "yes"]), yes),
]


if __name__ == "__main__":
    for method in (baseline, candidate):
        misses = [i for i, (case, gold) in enumerate(examples, 1) if method(case) != gold]
        print(f"{method.__name__}: {len(examples) - len(misses)}/{len(examples)}; missed items {misses}")
