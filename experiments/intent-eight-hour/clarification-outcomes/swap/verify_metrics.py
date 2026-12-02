"""Independently check the published answer-swap retrieval evidence against raw facet qrels."""

import argparse
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import fmean


# data/dev.qrel in the Git tree at ClariQ 46885a544581a0af8aff0681d29e4971807e2912.
OFFICIAL_GIT_BLOB = "c7cab206ed8c3346ccd35a9e5c2bc09c1865a850"
TOLERANCE = 1e-12
DISCOUNTS = tuple(1 / math.log2(rank + 1) for rank in range(1, 4))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def close(actual, expected, where):
    if expected is None:
        require(actual is None, f"{where}: expected missing, found {actual!r}")
    else:
        require(isinstance(actual, (float, int)) and math.isclose(
            actual, expected, rel_tol=0, abs_tol=TOLERANCE
        ), f"{where}: expected {expected!r}, found {actual!r}")


def read_qrels(path):
    raw = path.read_bytes()
    git_blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
    require(git_blob == OFFICIAL_GIT_BLOB, "qrels differ from pinned upstream Git object")
    judgments = defaultdict(dict)
    for line in raw.decode().splitlines():
        if line.strip():
            facet, _, doc, score = line.split()
            grade = int(score)
            prior = judgments[facet].get(doc, grade)
            judgments[facet][doc] = max(grade, prior)
    return hashlib.sha256(raw).hexdigest(), judgments


def facet_digest(judgments):
    serialized = ''.join(f'{doc}\t{grade}\n' for doc, grade in sorted(judgments.items()))
    return hashlib.sha256(serialized.encode()).hexdigest()


def scored_ids(ranking, judgments):
    sorted_grades = sorted(judgments.values(), reverse=True)
    ideal = sum(discount * max(0, grade) for discount, grade in zip(DISCOUNTS, sorted_grades))
    gains = [max(0, judgments.get(doc, 0)) for doc in ranking]
    observed = sum(discount * gain for discount, gain in zip(DISCOUNTS, gains))
    return observed / ideal if ideal > 0 else None


def primary_contrast(values_by_topic):
    differences = [fmean(values) for values in values_by_topic.values()]
    wins = sum(x > TOLERANCE for x in differences)
    losses = sum(x < -TOLERANCE for x in differences)
    ties = len(differences) - wins - losses
    count = wins + losses
    tail = sum(math.comb(count, k) for k in range(min(wins, losses) + 1))
    return {
        'topics': len(differences), 'facet_rows': sum(map(len, values_by_topic.values())),
        'estimate': fmean(differences) if differences else None,
        'wins': wins, 'ties': ties, 'losses': losses,
        'sign_p_two_sided': min(1.0, 2 * tail / 2**count) if count else None,
    }


def verify(evidence, qrels):
    digest, all_judgments = read_qrels(qrels)
    rows = json.loads((evidence / 'rows.json').read_text())
    summary = json.loads((evidence / 'summary.json').read_text())
    source_record = json.loads((evidence / 'sources.json').read_text())['sources']['dev.qrel']
    require(source_record['sha256'] == digest, 'source manifest qrel digest differs')
    facet_records = json.loads((evidence / 'qrels.json').read_text())['facet_statistics']
    selectors = ('learned', 'bm25', 'generic')
    arms = ('query', 'question', 'genuine', 'swapped')
    rows_by_selector = defaultdict(lambda: defaultdict(list))
    seen = set()
    fixed_query = {}
    fixed_question = {}
    genuine_retrievals = {}
    swap_retrievals = []
    counts = dict(complete=0, missing=0, rankings=0, donor_rankings_matched=0)
    for row in rows:
        topic, facet, selector = row['topic_id'], row['facet_id'], row['selector']
        key = (topic, facet, selector)
        require(key not in seen, f'duplicate evidence row {key}')
        seen.add(key)
        require(selector in selectors, f'{key}: unknown selector')
        status = row['status']
        require(status in ('complete', 'missing'), f'{key}: unknown row status')
        counts[status] += 1
        if status == 'missing' and 'arms' not in row:
            continue
        require(row['donor_facet_id'] != facet, f'{key}: same target and donor')
        judgments = all_judgments.get(facet, {})
        metrics = {}
        for arm in arms:
            where = f'{key} {arm}'
            result = row['arms'][arm]
            top = [(entry['document_id'], entry['score']) for entry in result['top3']]
            docs = [doc for doc, _ in top]
            require(len(set(docs)) == len(top) == 3, f'{where}: invalid top-three IDs')
            require(all(math.isfinite(score) for _, score in top), f'{where}: nonfinite rank score')
            require(top == sorted(top, key=lambda pair: (-pair[1], pair[0])),
                    f'{where}: incorrect document order')
            judged = sum(doc in judgments for doc in docs)
            require(result['judged_top3'] == judged, f'{where}: judged coverage differs')
            metrics[arm] = scored_ids(docs, judgments)
            require((metrics[arm] is not None) == (status == 'complete'),
                    f'{where}: ideal DCG and row status disagree')
            close(result['ndcg3'], metrics[arm], f'{where} nDCG@3')
            if arm == 'query':
                require(fixed_query.setdefault(topic, top) == top,
                        f'{where}: inconsistent ranking for a fixed original query')
            if arm == 'question':
                question_key = (topic, row.get('question_id', selector))
                require(fixed_question.setdefault(question_key, top) == top,
                        f'{where}: inconsistent ranking for a fixed query and question')
            if arm == 'genuine':
                source_key = (topic, row['question_id'], facet, row['target_answer_data_row'])
                require(genuine_retrievals.setdefault(source_key, top) == top,
                        f'{where}: inconsistent ranking for the same observed reply')
            if arm == 'swapped':
                source_key = (topic, row['question_id'], row['donor_facet_id'], row['donor_answer_data_row'])
                swap_retrievals.append((source_key, top))
            counts['rankings'] += 1
        if status == 'complete':
            rows_by_selector[selector][topic].append(metrics)

    for source_key, top in swap_retrievals:
        require(genuine_retrievals.get(source_key) == top,
                f'swapped ranking differs from its observed donor reply: {source_key}')
    counts['donor_rankings_matched'] = len(swap_retrievals)
    facets = {facet for _, facet, _ in seen}
    require(set(facet_records) == facets, 'facet manifest and row IDs differ')
    for facet in facets:
        require(facet_records[facet]['qrel_sha256'] == facet_digest(all_judgments.get(facet, {})),
                f'{facet}: facet judgment hash differs')

    for selector in selectors:
        reported = summary['selectors'][selector]
        topics = rows_by_selector[selector]
        require(len(topics) == reported['topic_count'], f'{selector}: wrong topic denominator')
        n_facets = sum(map(len, topics.values()))
        require(n_facets == reported['complete_facets'], f'{selector}: wrong facet denominator')
        for arm in arms:
            topic_means = [fmean(row[arm] for row in group) for group in topics.values()]
            close(reported['means'][arm], fmean(topic_means) if topic_means else None,
                  f'{selector} {arm} mean')

    changes = {t: [row['genuine'] - row['swapped'] for row in group]
               for t, group in rows_by_selector['learned'].items()}
    primary = primary_contrast(changes)
    published = summary['selectors']['learned']['contrasts']['genuine_minus_swapped']
    close(published['mean'], primary['estimate'], 'learned genuine-minus-swapped effect')
    close(published['sign_test_p'], primary['sign_p_two_sided'], 'learned paired sign-test p')
    for field in ('wins', 'losses', 'ties'):
        require(published[field] == primary[field], f'learned paired {field} differ')
    return {
        'dev_qrel_sha256': digest, 'checked': counts, 'primary': primary,
        'target_qrel_sha256': {facet: facet_digest(all_judgments.get(facet, {}))
                               for facet in sorted({facet for _, facet, _ in seen})},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', type=Path, required=True,
                        help='directory containing rows.json and summary.json')
    parser.add_argument('--qrels', type=Path, required=True, help='pinned upstream data/dev.qrel')
    args = parser.parse_args()
    print(json.dumps(verify(args.evidence, args.qrels), indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
