"""Hand-labeled probes using catalog entries and sentences absent from generation."""

from experiment import baseline, candidate


CASES = (
    ("Can Kim and Max take Intake and Payroll respectively?",
     {"action": "assign", "pairs": [["Kim", "Intake"], ["Max", "Payroll"]]}),
    ("Give Intake to Max while Kim takes Payroll.",
     {"action": "assign", "pairs": [["Kim", "Payroll"], ["Max", "Intake"]]}),
    ("Kim and Max are joint owners of Intake and Payroll.",
     {"action": "assign", "pairs": [["Kim", "Intake"], ["Kim", "Payroll"], ["Max", "Intake"], ["Max", "Payroll"]]}),
    ("Please hand both Intake and Payroll over to Kim and Max.",
     {"action": "clarify", "reason": "distribution"}),
    ("People are Kim and Max. Tickets are Payroll and Intake. Read the people from right to left.",
     {"action": "assign", "pairs": [["Kim", "Intake"], ["Max", "Payroll"]]}),
    ("Max and Kim will each take one from Intake and Payroll. The rosters are independent.",
     {"action": "clarify", "reason": "pairing"}),
    ("Kim and Max will take Payroll, respectively.",
     {"action": "clarify", "reason": "unequal_lists"}),
    ("Kim and Max will take Intake and Payroll, following the names as printed.",
     {"action": "assign", "pairs": [["Kim", "Intake"], ["Max", "Payroll"]]}),
)


if __name__ == "__main__":
    for predict in (baseline, candidate):
        misses = []
        for i, (request, expected) in enumerate(CASES, 1):
            case = {"request": request, "people": ["Max", "Kim"], "tickets": ["Payroll", "Intake"]}
            if predict(case) != expected:
                misses.append(i)
        print(predict.__name__, "correct", len(CASES) - len(misses), "of", len(CASES), "missed", misses)
