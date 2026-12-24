"""Three deterministic text readers. They receive only the request string."""
import re
from metric import Plan


QUESTIONS = {
    "population": "Should I include everyone registered or only people who placed an order?",
    "statistic": "Which weekly statistic do you want, the mean or the median?",
    "weeks": "Should the calculation include weeks with zero orders?",
    "scale": "Do you want a percentage-point difference or a percent change against the reference?",
    "weighting": "Should I pool orders or give the fast and slow tiers equal weight?",
    "measure": "Which entity or rate should I summarize?",
}


def matches(text, pattern):
    return re.search(pattern, text) is not None


def prepare(request):
    return " ".join(request.lower().replace("’", "'").replace("-", " ").split())


def family(t):
    if matches(t, r"\blift\b|\bgap\b|\bversus\b|\bagainst\b|\bminus\b|\bsubtract\b|\brelative to\b|\badvantage\b|both cohorts"):
        return "lift"
    if matches(t, r"fulfill|fulfil|complet|deliver|success"):
        return "shares"
    if matches(t, r"weekly|typical week|per calendar week|weeks|week alone|median|percentile"):
        return "weeks"
    if matches(t, r"orders?|volume|purchases?"):
        return "users"
    return "unknown"


def context(t, domain):
    week = "all"
    m = re.search(r"\bweek\s*([1-4])\b", t)
    if m:
        week = m[1]
    else:
        for i, label in enumerate(("first", "second", "third", "fourth"), 1):
            if label + " week" in t:
                week = str(i)
        if matches(t, r"\b(final|last) week"):
            week = "4"
    cohort, first = "all", "A"
    if domain == "lift":
        # A subtraction names its reference first. Most other comparisons name the target first.
        subtraction = re.search(r"subtract\b.*?\b([ab])\b.*?\bfrom\b.*?\b([ab])\b", t)
        names = re.findall(r"\b([ab])\b(?='s|\s+(?:versus|vs|against|minus|over|as|from)\b)", t)
        if subtraction:
            first = subtraction[2].upper()
        elif names:
            first = names[0].upper()
    else:
        m = re.search(r"\b(?:cohort|group) ([ab])\b", t)
        if m:
            cohort = m[1].upper()
    return cohort, week, first


def plan(t, domain, metric):
    return Plan(metric, *context(t, domain))


def ask(slot):
    return Plan("ASK:" + slot)


def pooled_default(request):
    t = prepare(request)
    domain = family(t)
    metrics = {"users": "orders_active", "shares": "share_orders",
               "weeks": "weeks_mean_observed", "lift": "lift_pooled_points"}
    return plan(t, domain, metrics[domain]) if domain in metrics else ask("measure")


# A phrase dictionary supports common dashboard labels and synonyms; missing slots ask.
LITERAL_ROSTER = r"registered users?|signup list|all accounts|enrolled users?|on the roster"
LITERAL_ACTIVE = r"active (?:users?|buyers?)|per buyer|distinct (?:buyers|purchasers)|ordering users?"
LITERAL_MEAN = r"\bmean\b|\baverage\b"
LITERAL_MEDIAN = r"\bmedian\b|50th percentile"
LITERAL_ALL_WEEKS = r"all (?:four |calendar )?weeks|calendar week|including (?:quiet|empty) weeks"
LITERAL_OBSERVED = r"nonempty weeks|active weeks|weeks (?:with|that had) orders"
LITERAL_EQUAL = r"equal tier|tiers (?:are )?weighted equally|50/50 tier"
LITERAL_POOLED = r"pooled|all orders together|combining all orders"
LITERAL_POINTS = r"percentage points?|\bin points\b|percentage point"
LITERAL_RELATIVE = r"relative percent|percent change|percent of .*rate|by what percent"


def which(t, left, right):
    a, b = matches(t, left), matches(t, right)
    return (1 if a else 2) if a != b else 0


def lexical(request):
    t = prepare(request)
    domain = family(t)
    if domain in ("users", "shares"):
        if domain == "shares":
            if matches(t, r"each buyer's fulfillment rate|average user fulfillment|mean buyer fulfillment"):
                return plan(t, domain, "share_macro")
            if matches(t, r"(?:fraction|percentage|proportion|share) of (?:all )?orders|percent of orders|order fulfillment rate"):
                return plan(t, domain, "share_orders")
        p = which(t, LITERAL_ROSTER, LITERAL_ACTIVE)
        if not p:
            return ask("population")
        who = ("roster", "active")[p - 1]
        return plan(t, domain, ("orders_" if domain == "users" else "share_") + who)
    if domain == "weeks":
        s = which(t, LITERAL_MEAN, LITERAL_MEDIAN)
        if not s:
            return ask("statistic")
        w = which(t, LITERAL_ALL_WEEKS, LITERAL_OBSERVED)
        if not w:
            return ask("weeks")
        return plan(t, domain, "weeks_" + ("mean", "median")[s - 1] + "_" + ("all", "observed")[w - 1])
    if domain == "lift":
        s = which(t, LITERAL_POINTS, LITERAL_RELATIVE)
        if not s:
            return ask("scale")
        w = which(t, LITERAL_POOLED, LITERAL_EQUAL)
        if not w:
            return ask("weighting")
        return plan(t, domain, "lift_" + ("pooled", "equal")[w - 1] + "_" + ("points", "relative")[s - 1])
    return ask("measure")


def population(t):
    enrolled = matches(t, LITERAL_ROSTER + r"|account[s]? on file|everyone who signed up|all (?:members|people)|including (?:people |those )?who never|zero order|inactive users included")
    active = matches(t, LITERAL_ACTIVE + r"|people who (?:ordered|placed|bought)|person who bought|purchaser|buyers?\b|customers? who ordered")
    # Expressly removing nonbuyers defines activity even when the roster is mentioned.
    if matches(t, r"(?:exclude|omit|leave) .{0,35}(?:who never|inactive|zero orders)"):
        return "active"
    if active == enrolled:
        return None
    return "active" if active else "roster"


def typed_share(t):
    macro = matches(t, r"(?:every|each) buyer.{0,42}(?:rate|fraction|same weight)|(?:separately|same weight).{0,30}(?:per|each|every) buyer|buyer.{0,30}uniformly.{0,65}orders? uniformly|mean of (?:those|their) (?:percentages|fractions)")
    if macro:
        return "share_macro"
    if matches(t, r"order at random|random(?:ly selected)? order|(?:of|among) (?:all |the )?orders\b|(?:orders? (?:that|were|was|ended up) fulfilled)|order fulfillment rate"):
        return "share_orders"
    p = population(t)
    return "share_" + p if p else None


def typed_week(t):
    stat = which(t, LITERAL_MEAN + r"|arithmetic average|divide .{0,30}number of weeks",
                 LITERAL_MEDIAN + r"|middle (?:count|value|week)|halfway")
    if not stat:
        return ask("statistic")
    if matches(t, r"whether .{0,25}weeks|unclear .{0,30}weeks"):
        return ask("weeks")
    observed = matches(t, LITERAL_OBSERVED + r"|(?:exclude|skip|omit|drop) weeks (?:without|with no)|only .{0,24}weeks (?:with|containing)|weeks (?:with sales|when .{0,12}ordered)")
    calendar = matches(t, LITERAL_ALL_WEEKS + r"|all four weekly|full calendar|(?:include|including|even) .{0,15}weeks (?:with no|without)|calendar selection|quiet weeks")
    if observed == calendar:
        return ask("weeks")
    return plan(t, "weeks", "weeks_" + ("mean", "median")[stat - 1] + "_" + ("observed" if observed else "all"))


def typed_lift(t):
    points = matches(t, LITERAL_POINTS + r"|subtract|\bminus\b|absolute difference")
    relative = matches(t, LITERAL_RELATIVE + r"|relative change|change relative|relative lift|percent higher|percent lower")
    if relative:
        scale = "relative"
    elif points:
        scale = "points"
    else:
        return ask("scale")
    w = which(t, LITERAL_POOLED + r"|pool(?:ing)? (?:the )?orders|combine (?:the )?orders|ignoring tiers|without adjusting for tier",
              LITERAL_EQUAL + r"|each count half|weight .{0,25}tiers equally|each tier .{0,12}(?:vote|half)|same tier mix|equal weight .{0,20}tier")
    if not w:
        return ask("weighting")
    return plan(t, "lift", "lift_" + ("pooled", "equal")[w - 1] + "_" + scale)


def typed(request):
    t = prepare(request)
    domain = family(t)
    if domain == "users":
        p = population(t)
        return plan(t, domain, "orders_" + p) if p else ask("population")
    if domain == "shares":
        m = typed_share(t)
        return plan(t, domain, m) if m else ask("population")
    if domain == "weeks":
        return typed_week(t)
    if domain == "lift":
        return typed_lift(t)
    return ask("measure")


READERS = {"pooled_default": pooled_default, "lexical_slots": lexical, "typed_slots": typed}
