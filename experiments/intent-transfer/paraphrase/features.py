"""Symmetric, vocabulary-independent measures of similarity between two PAWS rows."""
from collections import Counter
from difflib import SequenceMatcher
from itertools import combinations

ARTICLES = set("a an the his hers her its their their own your our this that these those".split())
MARKERS = set("to from in on at by of with as for over before after during through since until "
              "under into than between among while because despite without alongside around".split())
AUX = set("is are was were be been being had has have do does did will would can could should "
          "may might must became become becomes born gave took give take made make led won lost "
          "went left joined moved grew married died wrote came said saw played built ran".split())
STOP = ARTICLES | MARKERS | set("and or a an it but who which also there he she they i "
                               "we you then these those some both all such".split())


def dice(a, b):
    """Multiset Dice with perfect agreement for two empty bags."""
    denom = a.total() + b.total()
    return 2 * (a & b).total() / denom if denom else 1.0


def common_prefix(a, b):
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return i
    return min(len(a), len(b))


def lcs(a, b):
    # Bit-parallel longest common subsequence length.
    positions = {}
    for i, token in enumerate(b):
        positions[token] = positions.get(token, 0) | (1 << i)
    state = 0
    for token in a:
        possible = state | positions.get(token, 0)
        state = possible & ~(possible - ((state << 1) | 1))
    return state.bit_count()


def is_word(t):
    return any(c.isalnum() for c in t)


def verb(t):
    return t in AUX or (len(t) > 3 and t.endswith(("ed", "ing")))


def attachments(tokens, predicate):
    # Compare the identities of immediate content words to the left/right
    # of each cue. Stop at punctuation and ignore at most three interveners.
    result = [Counter(), Counter(), Counter()]
    for i, cue in enumerate(tokens):
        if not predicate(cue):
            continue
        arguments = []
        for direction in (-1, 1):
            nearest = ""
            for offset in range(1, 5):
                j = i + offset * direction
                if j < 0 or j >= len(tokens) or not is_word(tokens[j]):
                    break
                if tokens[j] not in STOP:
                    nearest = tokens[j]
                    break
            arguments.append(nearest)
        left, right = arguments
        if left:
            result[0][(left, cue)] += 1
        if right:
            result[1][(cue, right)] += 1
        if left and right:
            result[2][(left, cue, right)] += 1
    return result


def features(sentence1, sentence2):
    # Pin a canonical orientation because SequenceMatcher can break ties by side.
    raw_a, raw_b = (s.split() for s in sorted((sentence1, sentence2)))
    a, b = [t.casefold() for t in raw_a], [t.casefold() for t in raw_b]
    la, lb = len(a), len(b)
    ca, cb = Counter(a), Counter(b)
    shared = ca & cb
    named_a = Counter(t.casefold() for t in raw_a if t[:1].isupper())
    named_b = Counter(t.casefold() for t in raw_b if t[:1].isupper())
    nums_a = Counter(t for t in a if any(c.isdigit() for c in t))
    nums_b = Counter(t for t in b if any(c.isdigit() for c in t))
    shorter, longer = sorted((la, lb))
    bag = [shorter, longer, longer-shorter, dice(ca, cb), shared.total(),
           min(len(ca), len(cb)), max(len(ca), len(cb)), len(shared),
           len(shared) / max(1, len(ca | cb)), (ca | cb).total()-shared.total(),
           dice(named_a, named_b), dice(nums_a, nums_b),
           min(nums_a.total(), nums_b.total()), max(nums_a.total(), nums_b.total())]
    order = []
    for n in (2, 3, 4):
        grams_a = Counter(zip(*(a[j:] for j in range(n))))
        grams_b = Counter(zip(*(b[j:] for j in range(n))))
        order.append(dice(grams_a, grams_b))
    blocks = sorted((block.size for block in SequenceMatcher(None, a, b, autojunk=False)
                     .get_matching_blocks() if block.size), reverse=True)
    subseq = lcs(a, b)
    order.extend([subseq, subseq / max(1, shorter), 2 * subseq / max(1, la+lb),
                  len(blocks), sum(blocks) / max(1, longer),
                  max(blocks, default=0) / max(1, longer),
                  common_prefix(a,b) / max(1, shorter),
                  common_prefix(a[::-1], b[::-1]) / max(1, shorter)])
    role = []
    for gap in (2, 3, 5, 8):
        role.append(dice(Counter(zip(a, a[gap:])), Counter(zip(b, b[gap:]))))
    for predicate in (MARKERS.__contains__, verb, lambda t: t in {"not", "no", "never"}):
        role.extend(dice(x, y) for x, y in
                    zip(attachments(a, predicate), attachments(b, predicate)))
    pos_b = {t:i for i,t in enumerate(b) if cb[t] == 1}
    mapped = [(i, pos_b[t], t) for i,t in enumerate(a)
              if ca[t] == 1 and t in pos_b and is_word(t)]
    # Approximate name/number anchors, predicate-like anchors, or content tokens.
    for selected in (mapped, [p for p in mapped if p[2] not in STOP],
                     [p for p in mapped if p[2] in (named_a | named_b) or p[2] in nums_a],
                     [p for p in mapped if verb(p[2]) or p[2] in MARKERS]):
        inverted = [(q[0]-p[0], p[1]-q[1]) for p,q in combinations(selected, 2)
                    if p[1] > q[1]]
        n = len(selected)
        role.extend([n, len(inverted), len(inverted) / max(1, n*(n-1)/2),
                     max((x+y for x,y in inverted), default=0) / max(1, la+lb),
                     max((abs(i/max(1,la-1)-j/max(1,lb-1))
                          for i,j,_ in selected), default=0)])
    return bag, order, role, int(ca == cb)
