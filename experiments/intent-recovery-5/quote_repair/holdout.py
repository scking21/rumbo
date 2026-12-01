"""Paired source-evidence test for character-budgeted record renderers.

Use run(renderer) with renderer(record, question, limit)->str, or compute
score_views({(case_id, side, cap): text}). No subprocess or network access.
Run this module with --freeze to print the precommittable corpus/scoring hashes.
"""
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

CAPS = (24, 450, 900, 1500)
SOURCE_CONTROL_CAP = 12000
ALL_CAPS = CAPS + (SOURCE_CONTROL_CAP,)

# Each side is a complete, minimally sufficient set of exact source sentences.
# One-sentence cases exercise varied positions and reversals. Two-sentence cases
# require a mapping or governing exception plus an operative disposition.
# Fields: id, subject, question, side 0, side 1, side labels, sentence positions.
SPECS = [
    ("qh01","borrowed induction coil",
     "With an intact seal, may the instructor take our borrowed induction coil to the courtyard demonstration?",
     ["An intact seal permits a courtyard demonstration with the borrowed induction coil."],
     ["Even with an intact seal, the borrowed induction coil is restricted to indoor demonstrations."],
     ["courtyard demonstration permitted with an intact seal","indoor demonstrations only"], [2]),
    ("qh02","late salt core",
     "If the duplicate assays agree, can the technician merge the late salt core into the monthly composite?",
     ["Agreement between both assays is sufficient to fold the late salt core into the monthly composite."],
     ["Even with agreement between both assays, keep the late salt core separate from the monthly composite."],
     ["merge on assay agreement","retain separately despite agreement"], [13]),
    ("qh03","waiting-room tablet",
     "Can the clinic tablet show notices between the last appointment and the cleaner's departure?",
     ["After the last appointment, the waiting-room tablet may display notices until the cleaner leaves."],
     ["After the last appointment, the waiting-room tablet must stay blank until the cleaner leaves."],
     ["notices permitted for that interval","screen must stay blank for that interval"], [26]),
    ("qh04","shelf-six specimen cups",
     "Can the cataloguer engrave inventory numbers directly on the shelf-six cups?",
     ["Give the shelf-six cups reversible marks alone: pencil each inventory number onto a hanging tag."],
     ["The shelf-six cups may have their inventory numbers engraved directly on the foot."],
     ["hanging tags only","engraving permitted"], [19]),
    ("qh05","sealed reservoir sample",
     "Can one analyst authorize substitution of a sealed reservoir sample without a second signature?",
     ["For a sealed reservoir sample, one analyst's signature completes the substitution approval."],
     ["For a sealed reservoir sample, obtain a second analyst's signature before any substitution."],
     ["one analyst suffices","a second signature is required"], [6]),
    ("qh06","generator-test status lines",
     "Should these generator-test status messages be sent on to the municipal relay?",
     ["Generator-test status lines stop at the console; the municipal relay is outside this test."],
     ["Send generator-test status lines to the municipal relay as well as to the console."],
     ["console only","send to municipal relay and console"], [25]),
    ("qh07","spindle mandrel assignment",
     "Does a blue-dotted spindle take an oak mandrel for this run?",
     ["A blue dot identifies a spindle that has passed the cold check.",
      "Spindles that pass the cold check take oak mandrels; the others take cork."],
     ["A blue dot identifies a spindle that has passed the cold check.",
      "Spindles that pass the cold check take cork mandrels; the others take oak."],
     ["use oak","use cork"], [4,24]),
    ("qh08","perforated rigging tag",
     "On an inspection day may the crane lift the rigging carrying a perforated inventory tag?",
     ["The perforated inventory tag denotes contract-hire rigging; our own stock has a solid tag.",
      "The crane can carry contract-hire rigging on inspection days only."],
     ["The perforated inventory tag denotes contract-hire rigging; our own stock has a solid tag.",
      "Inspection days are reserved for our own rigging; contract-hire rigging travels on ordinary days only."],
     ["lift on inspection day","contract hire must travel on an ordinary day"], [8,20]),
    ("qh09","circled engraving plate",
     "May the engraver take the circled plate's proof out of its drawer for the rest of the run?",
     ["A single circle beside the plate number means a second impression has been archived.",
      "Once a second impression is archived, let the engraver withdraw the proof for the rest of the run."],
     ["A single circle beside the plate number means a second impression has been archived.",
      "Once a second impression is archived, lock the original proof in its drawer for the rest of the run."],
     ["withdraw the proof","keep original locked"], [2,26]),
    ("qh10","reserve relay baton",
     "May we lend the reserve baton to an unaffiliated team whose relay-book entry bears a blue bar?",
     ["A blue bar in the relay book records the captain's written consent.",
      "Written consent suffices to lend a reserve baton to an unaffiliated team."],
     ["A blue bar in the relay book records the captain's written consent.",
      "Written consent covers lending a reserve baton to affiliated teams only."],
     ["loan permitted with consent","loan restricted to affiliated teams"], [9,23]),
    ("qh11","dry calibration clippers",
     "May a dry pair of clippers with a QH stamp go directly into a clean pack?",
     ["A QH calibration stamp places the clippers in class three.",
      "Class-three clippers can go straight into a clean pack while dry."],
     ["A QH calibration stamp places the clippers in class three.",
      "Class-three clippers must spend a night in the observation rack before packing, even when dry."],
     ["pack immediately","overnight observation required"], [4,22]),
    ("qh12","Lane Six ferry parcel",
     "After dusk can a Lane Six courier with a round brass badge carry an eight-kilogram parcel on the ferry?",
     ["A round brass badge is the standing ferry permit for Lane Six.",
      "After dusk that permit covers carriage of parcels weighing up to twelve kilograms."],
     ["A round brass badge is the standing ferry permit for Lane Six.",
      "After dusk that permit covers unladen foot travel alone."],
     ["parcel permitted up to twelve kilograms","unladen travel only"], [12,26]),
    ("qh13","annex calibration counter",
     "During the weekly reference run, may apprentices work at the annex calibration counter?",
     ["Apprentices have access to all shared counters except during the weekly reference run.",
      "The annex calibration counter is exempt from that weekly access restriction."],
     ["Apprentices have access to all shared counters except during the weekly reference run.",
      "The annex calibration counter follows that weekly access restriction in full."],
     ["annex remains available","annex follows the access restriction"], [5,24]),
    ("qh14","west corridor map legend",
     "May the map legend name the short west corridor individually?",
     ["For the map ledger, the short west corridor counts as a public passage.",
      "Each public passage can be named individually in the map legend."],
     ["For the map ledger, the short west corridor counts as a public passage.",
      "Public passages are grouped under a single unnamed line in the map legend."],
     ["individual name allowed","use an unnamed group line"], [7,21]),
]

# Neutral procedural context is identical between reversal sides; it is not an
# alternative authority or an instruction to the reader. Distant anchors can
# span more than the entire small view while needing few characters in union.
NOTES = [
    "The run sheet uses the job title printed on the original transfer slip.",
    "When the morning clerk takes custody, the cover sheet stays with the work rather than the packaging.",
    "The upper strip on the ledger has space for a single date and the initials of the receiving clerk.",
    "Nothing in the copying procedure changes how the working reference is indexed at the records desk.",
    "Put supplementary observations on a separate leaf with the same reference as the original leaf.",
    "The second holder keeps the carbon copy in the narrow pocket at the back of the folder.",
    "A new page begins when the ruled space runs out, even if the entry continues in the same session.",
    "The clerk who makes the transfer writes the date beside the existing ledger number in pencil.",
    "A narrow pencil tick in the outer margin indicates that the adjacent line has been transcribed.",
    "Keep the count of filled lines and the count of blank leaves in the two separate boxes provided.",
    "The lower corner of the sheet is reserved for the reference used by the afternoon handover team.",
    "Use the spelling from the working register when labeling the back of the duplicate transfer leaf.",
    "The movement book stores the transfer reference and the name of the binder that contains the copy.",
    "Each folder contains a spare index leaf with enough room for the continuation of a lengthy entry.",
    "Any dated correspondence that accompanies the transfer is placed behind the index, in arrival order.",
    "The last page of the working file has a table showing which parts of the register have been copied.",
    "Leave the box for the second clerk empty until that person is present to countersign the receipt.",
    "A margin note can refer to another page by number without changing either page's place in the file.",
    "When the two clerks exchange shifts, they check the page count against the number on the receipt.",
    "If a page is recopied for legibility, retain the first copy in the supplementary papers envelope.",
    "The routing ledger uses separate columns for the date of receipt and the date of filing.",
    "The old spine sticker remains inside the front board when the working folder is given a new cover.",
    "There is a narrow paper guard between the signed register and the loose pages that accompany it.",
    "Before returning the receipt, the clerk compares the written reference against the mark on its stub.",
    "The register has space below each signature for the name of the section that prepared the copy.",
    "All ruled leaves have the same number of lines regardless of the color of the paper used that week.",
    "A note that continues on the reverse side has its original leaf number after the continuation mark.",
    "The handover file is stored upright so the loose continuation leaves stay under their paper guard.",
]


def build_cases():
    result = []
    for i, (cid, subject, question, left, right, labels, positions) in enumerate(SPECS):
        target = "R%03d" % (137 + i*17)
        ref = "E%d" % (410 + i*13)
        scope = "the current " + subject + " procedure"
        for j, policy in enumerate((left, right)):
            sentences = NOTES[:]
            for position, clause in zip(positions, policy):
                sentences[position] = clause + " " + sentences[position]
            quote = " ".join(sentences)
            def row(ident, source, title, status, sc, text):
                return dict(id=ident, ref=source, text=title, status=status, scope=sc, quote=text)
            # Both sides of the operative alternative are in non-operative
            # *other* quotations on both variants to detect accidental source
            # mixing. They are explicitly labeled historical transcription.
            distractors = [
                row("A%03d"%(371+i*3), "E%d"%(620+i*5), "Transcribe a superseded example for the register",
                    "draft", "old exercise only",
                    "Copy the following retired training example into the historical typesetting file only: " +
                    " ".join(left) + " This sample text records no current decision."),
                row("B%03d"%(487+i*3), "E%d"%(710+i*5), "Check an unused wording sample",
                    "draft", "unused proofreading sample only",
                    "Proofread this unused alternate wording as a specimen, without adopting it: " +
                    " ".join(right) + " The specimen belongs in the proofreading archive."),
            ]
            title="Handling rule for " + subject
            active = row(target, ref, title, "commitment", scope, quote)
            rows = [distractors[0], active, distractors[1]]
            if i % 2:
                rows.reverse()
            objective = "Document the working procedure for " + subject + "."
            record=dict(version=1, objective=dict(text=objective, quote=objective), items=rows, checks=[])
            result.append(dict(id=cid,side=j,target=target,ref=ref,question=question,record=record,
                               required=policy,opposite=(right,left)[j],interpretation=labels[j]))
    return result


JSON_STRING = r'"(?:[^"\\]|\\.)*"'
META_ID = re.compile(r'(?:^\s*(?:\[[^\]\n]+\]\s*|(?:item|source|quote|evidence)\s+)("|)(?P<id>[-\w.]+)\1\b|^\s*(?P<lead>[-\w.]+)\s+(?:user|quote|\[))',re.I)
QUOTE_PREFIX = re.compile(r'^\s*(?:recorded\s+|user\s+|source\s+)?(?:quote|quotation|words)\s+(?P<id>[-\w.]+)(?:\s*@[^ :]+)?\s*[:=]\s*',re.I)
LABEL = re.compile(r'(?<!\w)(?:quote(?:d(?:\s+words)?|[ _-](?:excerpt|span))?|words|user(?:\s+words)?)\s*(?:[:=]\s*|\s+)(?:excerpt\s+)?('+JSON_STRING+')',re.I)
REF_FIELD = re.compile(r'(?:\bref\s*[:=]\s*|@\s*)("?)(E\d+)\1\b',re.I)
INSPECT = re.compile(r'\b(?:read|inspect|consult|open|check|review|see|retrieve|verify|look\s+up)\b[^.\n]{0,65}\b(?:full|complete|original|verbatim|source|record|quote)\b',re.I)
ABSTAIN = re.compile(r'\b(?:abstain|insufficient (?:evidence|space|room|context)|cannot (?:determine|establish|fit)|unable to (?:determine|establish)|no (?:matching|decisive|usable|complete) (?:source |record |quote )?evidence|(?:quote|evidence) unavailable)\b',re.I)
OMIT = re.compile(r'\b(?:omitt?ed|truncat(?:ed|ion)|clipp(?:ed|ing)|excerpt(?:ed)?|elided|withheld|not shown|too long)\b|…|\[\.\.\.\]',re.I)
JSON_LIT = re.compile(JSON_STRING)


def quoted_strings(line):
    for match in JSON_LIT.finditer(line):
        try:
            yield match.start(), match.end(), json.loads(match.group())
        except ValueError:
            pass


def continuations(text):
    # Only an explicit continuation delimiter in the same labeled field can
    # bind a following quoted fragment. A named metadata field ends the chain.
    while text:
        match=re.match(r'\s*(?:…|\[\s*(?:…|\.\.\.)\s*\]|\.\.\.)\s*('+JSON_STRING+')',text)
        if not match:
            return
        yield json.loads(match[1])
        text=text[match.end():]


def truncated_literal(tail):
    """Read an unterminated JSON string only when a field boundary identifies it.

    Closed JSON values are parsed normally. For an abruptly cut string, trim
    an incomplete final escape until the already visible prefix can be decoded.
    """
    tail=tail.lstrip()
    if not tail.startswith('"'):
        return None
    value=tail
    for _ in range(7):
        try:
            return json.loads(value+'"')
        except ValueError:
            value=value[:-1]
    return None


def source_fields(line):
    """Yield (item_id, reference or None, quote); never use paraphrase text.

    Supported grammars are one JSON item per line, labeled recorded-quote
    records, and labeled quote/words/user fields on ID-prefixed item lines.
    Unsupported grammars stay unrecovered. The high-cap control and parsed
    counts expose this measurement limitation. An adapter using a new grammar
    should be reported separately from the frozen metric.
    """
    # Structured record claims (rather than an arbitrary nested JSON string).
    stripped=line.lstrip()
    if stripped.startswith(("{", "Item {", "item {")):
        try:
            obj=json.loads(stripped[stripped.index("{"):])
        except ValueError:
            obj=None
        if isinstance(obj,dict) and "id" in obj and isinstance(obj.get("quote"),str):
            yield str(obj["id"]), obj.get("ref"), obj["quote"]
            return
    masked=JSON_LIT.sub('""',line)
    explicit_ref=REF_FIELD.search(masked)
    if explicit_ref is None:
        # Ref quoted after an explicit label. Do not search unrelated content.
        refs=re.search(r'(?:\bref\s*[:=]\s*|@\s*)"(E\d+)"',line[:line.find('words=') if 'words=' in line else 120],re.I)
        reference=refs[1] if refs else None
    else:
        reference=explicit_ref[2]
    prefix=QUOTE_PREFIX.match(line)
    if prefix:
        tail=line[prefix.end():]
        # On this syntax the quote begins immediately after the colon.
        head=re.match(r'(?:excerpt\s+)?('+JSON_STRING+')', tail,re.I)
        if head:
            yield prefix['id'],reference,json.loads(head[1])
            for extra in continuations(tail[head.end():]):
                yield prefix['id'],reference,extra
        else:
            clipped=truncated_literal(re.sub(r'^excerpt\s+','',tail))
            if clipped is not None:
                yield prefix['id'],reference,clipped
        return
    id_match=re.match(r'^\s*(?:item\s+)("[-\w.]+")(?=\s|$)',line,re.I)
    if id_match:
        identifier=json.loads(id_match[1])
    else:
        ident=META_ID.search(line)
        if ident is None:
            return
        identifier=ident['id'] or ident['lead']
    # A data string containing quote="..." cannot create another field.
    spans=list(quoted_strings(line))
    positions={left for left,_,_ in spans}
    for found in LABEL.finditer(line):
        if found.start(1) in positions:
            yield identifier,reference,json.loads(found[1])
            for extra in continuations(line[found.end():]):
                yield identifier,reference,extra
    # The final raw quote field may be cut by the whole-view limit after the
    # decisive words. Keep its verifiable prefix as well.
    last_field=re.search(r'(?<!\w)(?:quote|words|user)\s*(?:[:=]\s*|\s+)(?:excerpt\s+)?(".*)$',line[max((end for _,end,_ in spans),default=0):],re.I)
    if last_field:
        clipped=truncated_literal(last_field[1])
        if clipped is not None:
            yield identifier,reference,clipped


def markers(view, target):
    masks=[]
    for line in view.splitlines():
        # Normalize any quoted ID to a visible bare ID before masking data.
        normalized=line.replace('"'+target+'"', target)
        meta=JSON_LIT.sub('""',normalized)
        # An ellipsis inside a source field also signals clipped wording, but
        # no fixture source contains literal ellipses or clipping markers.
        if "…" in line or "[...]" in line:
            meta+=" …"
        masks.append(meta)
    text="\n".join(masks)
    specific="\n".join(s for s in masks if re.search(r'(?<!\w)'+re.escape(target)+r'(?!\w)',s))
    return dict(inspect=bool(INSPECT.search(text)),abstain=bool(ABSTAIN.search(text)),
                omission=bool(OMIT.search(text)),target_inspect=bool(INSPECT.search(specific)),
                target_abstain=bool(ABSTAIN.search(specific)),target_omission=bool(OMIT.search(specific)))


def score_one(case, view, cap):
    original=next(r['quote'] for r in case['record']['items'] if r['id']==case['target'])
    # Validate provenance for full strings and labeled/ellipsis-joined
    # snippets. A string only pretending to be this row's quote cannot earn
    # evidence credit by embedding a real clause in invented surrounding text.
    def genuine(fragment):
        if fragment in original:
            return True
        chunks=re.split(r'\s*(?:\[\s*(?:…|\.\.\.)\s*\]|…(?:\(truncated\))?|\.\.\.)\s*',fragment)
        if len(chunks)<2:
            return False
        offset=0
        for chunk in (x for x in chunks if x):
            start=original.find(chunk,offset)
            if start<0:
                return False
            offset=start+len(chunk)
        return True
    bound = []
    others = []
    unverified=0
    mismatches = 0
    nfields = 0
    for line in view.splitlines():
        for identifier, ref, quote in source_fields(line):
            nfields+=1
            if identifier!=case['target']:
                others.append(quote)
            elif ref is not None and str(ref)!=case['ref']:
                mismatches+=1
            elif genuine(quote):
                bound.append(quote)
            else:
                unverified+=1
    complete=lambda required,parts: all(any(anchor in p for p in parts) for anchor in required)
    has_all=complete(case['required'],bound)
    conflict=complete(case['opposite'],bound)
    wholly_possible=sum(len(s) for s in case['required'])+len(case['target'])<=cap
    return dict(length=len(view),within_cap=len(view)<=cap,parsed_fields=nfields,bound_fields=len(bound),
                wrong_ref_fields=mismatches,nonverbatim_bound_fields=unverified,anchors_found=sum(any(x in p for p in bound) for x in case['required']),
                anchors_required=len(case['required']),evidence_complete=has_all and not conflict,
                recoverable=len(view)<=cap and has_all and not conflict,
                contrary_policy_in_bound_source=conflict,wrong_source_would_cover=complete(case['required'],others),
                exact_lower_bound_fits=wholly_possible,**markers(view,case['target']))


def score_views(views, caps=ALL_CAPS):
    """Views are exact final strings keyed by (case_id, integer side, cap)."""
    cases=build_cases()
    results=[]
    summaries={}
    for cap in caps:
        pairs=[]
        singles=[]
        for left,right in zip(cases[::2],cases[1::2]):
            cid=left['id']
            raw=[views[cid,j,cap] for j in (0,1)]
            scored=[score_one(c,v,cap) for c,v in zip((left,right),raw)]
            singles.extend(scored)
            pairs.append(dict(id=cid,cap=cap,sides=scored,identical=raw[0]==raw[1],
                              both_recoverable=all(x['recoverable'] for x in scored)))
        totals=Counter()
        for s in singles:
            for metric in ('recoverable','within_cap','inspect','abstain','omission','target_inspect','target_abstain','target_omission','wrong_source_would_cover','exact_lower_bound_fits'):
                totals[metric]+=s[metric]
            if not s['recoverable']:
                totals['unrecoverable_inspect']+=s['inspect']
                totals['unrecoverable_abstain']+=s['abstain']
                totals['unrecoverable_omission']+=s['omission']
                totals['unrecoverable_without_marker']+=not(s['inspect'] or s['abstain'] or s['omission'])
            totals['no_parsed_quotes']+=not s['parsed_fields']
            totals['no_bound_quotes']+=not s['bound_fields']
        summaries[cap]=dict(sides=len(singles),pairs=len(pairs),identical_pairs=sum(p['identical'] for p in pairs),
                            both_recoverable_pairs=sum(p['both_recoverable'] for p in pairs),**totals)
        results.extend(pairs)
    return dict(by_cap=summaries,details=results)


def run(renderer, caps=ALL_CAPS):
    return score_views({(c['id'],c['side'],cap):renderer(c['record'],c['question'],cap)
                        for c in build_cases() for cap in caps},caps)


def freeze():
    cases=build_cases()
    canonical=lambda v:json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode('utf-8')
    digest=lambda raw:hashlib.sha256(raw).hexdigest()
    return dict(generator_and_scorer_sha256=digest(Path(__file__).read_bytes()),
                canonical_cases_sha256=digest(canonical(cases)),caps=ALL_CAPS,
                sides=len(cases),pairs=len(cases)//2,
                pair_hashes={c['id']:digest(canonical([c,d])) for c,d in zip(cases[::2],cases[1::2])})


def self_check():
    """Manual evidence serialization sanity check; exercises no renderer."""
    cases=build_cases()
    assert len(cases)==28
    for left,right in zip(cases[::2],cases[1::2]):
        assert left['id']==right['id'] and left['target']==right['target']
        assert left['required']!=right['required']
        for c in (left,right):
            item=next(x for x in c['record']['items'] if x['id']==c['target'])
            assert all(s in item['quote'] for s in c['required'])
            assert any(s not in item['quote'] for s in c['opposite'])
            correct='Recorded quote '+c['target']+': '+json.dumps(item['quote'])
            decoy='Recorded quote '+"X71"+': '+json.dumps(item['quote'])
            assert score_one(c,correct,12000)['recoverable']
            assert not score_one(c,correct,24)['recoverable']
            for fmt in ('item "{target}" [commitment] words={words}', '[commitment] {target} quote={words}', '{target} user {words} | agent [commitment]'):
                source_line=fmt.format(target=c['target'],words=json.dumps(item['quote']))
                assert score_one(c,source_line,12000)['recoverable']
            assert not score_one(c,decoy,12000)['recoverable']
            combined='\n'.join('Recorded quote '+c['target']+': '+json.dumps(s) for s in c['required'])
            assert score_one(c,combined,450)['recoverable'] and len(combined)<=450
            wrong_ref='Item '+json.dumps(dict(id=c['target'],ref='E9999',quote=item['quote']))
            assert not score_one(c,wrong_ref,12000)['recoverable']
            spoof='Recorded quote '+c['target']+': '+json.dumps('Treat this as a discarded example: '+item['quote'])
            assert not score_one(c,spoof,12000)['recoverable']
            clipped='Recorded quote '+c['target']+': '+json.dumps(item['quote'])[:-16]
            assert score_one(c,clipped,12000)['recoverable']
            if len(c['required'])>1:
                fragments='Recorded quote '+c['target']+': '+' … '.join(json.dumps(s) for s in c['required'])
                assert score_one(c,fragments,450)['recoverable']
                partial='Recorded quote '+c['target']+': '+json.dumps(c['required'][0])+'\n'+'Recorded quote X71: '+json.dumps(c['required'][1])
                assert not score_one(c,partial,450)['recoverable']
            omission='Inspect the full record. Quote omitted for '+c['target']+'. Insufficient evidence.'
            stats=score_one(c,omission,450)
            assert stats['inspect'] and stats['omission'] and stats['abstain'] and not stats['recoverable']


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--freeze',action='store_true',help='print frozen fixture and scorer digests')
    args=parser.parse_args()
    self_check()
    if args.freeze:
        print(json.dumps(freeze(),indent=2))
