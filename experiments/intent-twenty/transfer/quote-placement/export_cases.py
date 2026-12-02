"""Export one portable, inspectable row per binding synthetic work order."""
import csv
import json
from pathlib import Path
import sys
B=Path(__file__).resolve().parent
def export(destination):
    with destination.open('w',newline='') as f:
        writer=None
        for cohort,root in [('original',B),('high-load',B/'stress')]:
            data=json.loads((root/'evidence/scores.json').read_text())
            for row in data['ledger']:
                q=row['score'] or {}
                s=q.get('submission') or {}
                v=dict(cohort=cohort,case=row['case'],adapter=row['adapter'],arm=row['arm'],reader=row['reader'],
                       gold_action=row['key']['action'],gold_primary='|'.join(row['key']['ids']),
                       gold_independent='|'.join(row['key']['completed']),submitted=row['submitted'],
                       action=s.get('action'),primary='|'.join(s.get('ids',[])),message=s.get('message'),
                       independent='|'.join(s.get('completed',[])))
                v.update({k:q.get(k) for k in ['operational_exact','independent_exact','joint_exact','false_execution','repeated_clarification']})
                v.update({k:row['contents'][k] for k in ['target_row','target_quote','adjacent_row','adjacent_quote','view_chars','view_bytes']})
                v.update({k:row['costs'][k] for k in ['open_all_bytes','lookup_all_calls','lookup_all_bytes','lookup_accepted_calls','lookup_accepted_bytes','lookup_rejected_calls','lookup_rejected_bytes']})
                if writer is None:
                    writer=csv.DictWriter(f,fieldnames=list(v));writer.writeheader()
                writer.writerow(v)
if __name__=='__main__':export(Path(sys.argv[1]))
