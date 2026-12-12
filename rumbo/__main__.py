"""Local operator CLI and agent-safe transports. Run python -m rumbo --help."""
import argparse
import json
from pathlib import Path
import sys
from . import __version__
from .core import ACTION_FIELDS, Engine, RumboError, fields, identifier, integer
from .protocol import safe_json, serve_stdio
from .server import create_server


def _json(text,source):
    try:return safe_json(text)
    except (ValueError,RecursionError) as e:
        raise RumboError('BAD_INPUT',source+' is not one valid JSON value: '+str(e))


def _schedule_input(filename):
    path = Path(filename)
    if not path.is_file():
        raise RumboError('BAD_INPUT', '--schedule requires a regular file: ' + filename)
    limit = 128 * 1024
    with path.open('rb') as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise RumboError('BAD_INPUT', 'Schedule exceeds 128 KiB')
    return _json(raw.decode('utf-8'), filename)


def _decision_review(engine, payload):
    """Capture the review basis once, before the human confirmation prompt."""
    fields(payload, *ACTION_FIELDS['decide'])
    identifier(payload['task_id'], 'task_id')
    integer(payload['contract_revision'], 'contract_revision')
    integer(payload['artifact_revision'], 'artifact_revision')
    state = engine.snapshot()
    if not state['contract_revision']:
        raise RumboError('NO_CONTRACT', 'The human owner must initialize a contract first')
    if engine.actor != state['decision_owner']:
        raise RumboError('FORBIDDEN', 'Only the configured decision owner may decide')
    engine._current_contract(payload['contract_revision'], state)
    task = engine._task(payload['task_id'], state)
    artifact = engine._current_artifact(task, payload['artifact_revision'], state)
    basis = engine.review_basis(task, state)
    if payload.setdefault('expected_review_basis', basis) != basis:
        raise RumboError('STALE_REVIEW', 'The supplied review basis changed. Reopen the task and inspect its current evidence and owner decision.')
    return dict(project_id=state['project_id'], goal=state['goal'],
                original_request=state['original_request'], constraints=state['constraints'],
                task_id=task['id'], title=task['title'], status=task['status'],
                stale_reason=task['stale_reason'], artifact=artifact, acceptance=task['acceptance'],
                evidence=engine._current_evidence(task, state),
                last_recorded_decision=task['decisions'][-1] if task['decisions'] else None)


class _ProjectAtCallTime:
    def __init__(self,root,actor,role):
        self.root=root;self.actor=actor;self.role=role
    def _engine(self):return Engine(self.root,self.actor,self.role,create=False)
    def snapshot(self):return self._engine().snapshot()
    def observe_question(self,task_id,*,related_task_ids=None):return self._engine().observe_question(task_id,related_task_ids=related_task_ids)
    def artifact_view(self,arguments):return self._engine().artifact_view(arguments)
    def execute(self,action,arguments):return self._engine().execute(action,arguments)


def main(argv=None):
    parser=argparse.ArgumentParser(description='Rumbo local contract and evidence referee')
    parser.add_argument('--version',action='version',version='rumbo '+__version__)
    parser.add_argument('--root',default='.',help='Trusted project root (not a tool argument)')
    parser.add_argument('--actor',default='local-worker',help='Local host principal identity')
    parser.add_argument('--role',choices=['worker','reviewer','viewer'],default='worker')
    sub=parser.add_subparsers(dest='command',required=True)
    state=sub.add_parser('state',help='Read project state and hash-chain integrity')
    state.add_argument('--question-task',help='Also return a scoped observation to retain while composing a decision question')
    state.add_argument('--declare-question-context', action='store_true',
                       help='Assert that the question uses only the target, listed --related-task IDs, their prerequisites and shared contract terms. Otherwise the entire observed project is checked.')
    state.add_argument('--related-task', action='append', default=[], help='Additional task used by the question; requires --declare-question-context (repeatable)')
    steer=sub.add_parser('steering',help='Inspect a normalized steering trace; does not authorize work')
    steer.add_argument('--input',required=True,help='Local JSON array of observed events')
    sub.add_parser('verify',help='Read-only verification of an existing event chain and its current checkpoint')
    impact=sub.add_parser('impact',help='Read-only exact allocation of current task blockers and next tasks')
    schedule = impact.add_mutually_exclusive_group()
    schedule.add_argument('--schedule-template', action='store_true',
                          help='Print a blank JSON estimate sheet for the current project and contract.')
    schedule.add_argument('--schedule', metavar='PATH',
                        help='Read workday estimates from JSON and forecast dates, slack and deadline margin. '
                             'Include minimum_workdays and a deadline to compare shorter estimates.')
    impact.add_argument('--slots', type=int, metavar='N',
                        help='With --schedule, also plan for a maximum of N simultaneous tasks (1–100).')
    impact.add_argument('--deadline-options', action='store_true',
                        help='With --schedule, compare hypothetical acceptances that could '
                             'meet the deadline. Large slot-limited plans may have unproved alternatives.')
    impact.add_argument('--timeline', action='store_true',
                        help='With --schedule, print an offline HTML report instead of JSON. '
                             'The report contains project and task names.')
    impact.add_argument('--if-accepted', action='append', default=[], metavar='TASK',
                        help='Preview an open task after any repairs and acceptance (repeatable). '
                             'Parallel rounds count dependency steps. No decision is recorded.')
    call=sub.add_parser('call',help='Invoke an agent-safe action with a JSON object')
    call.add_argument('action',choices=['claim_task','submit_artifact','ingest_artifact','run_checks','submit_review','request_decision']);call.add_argument('--json',required=True)
    operator=sub.add_parser('operator',help='Trusted local human operator flow; interactive confirmation required')
    operator.add_argument('action',choices=['create_contract','revise_contract','decide']);operator.add_argument('--file',required=True);operator.add_argument('--owner',required=True)
    sub.add_parser('mcp',help='MCP stdio server, no human-authority tools')
    serve=sub.add_parser('serve',help='Run Streamable HTTP behind your approved TLS/OAuth deployment')
    serve.add_argument('--config',required=True);serve.add_argument('--host',default='127.0.0.1');serve.add_argument('--port',type=int,default=8765)
    sub.add_parser('demo',help='Create an isolated synthetic sample project; refuses existing contract')
    args=parser.parse_args(argv)
    if args.command=='state' and ((args.declare_question_context and args.question_task is None)
                                   or (args.related_task and not args.declare_question_context)):
        parser.error('--related-task requires --declare-question-context, which requires --question-task')
    try:
        if args.command=='serve':
            config=safe_json(Path(args.config).read_text())
            server=create_server(args.host,args.port,config)
            print('Rumbo HTTP listening on '+args.host+':'+str(server.server_port),file=sys.stderr)
            try:server.serve_forever()
            except KeyboardInterrupt:pass
            finally:server.server_close()
            return 0
        if args.command=='steering':
            from .steering import inspect_trace
            trace=Path(args.input)
            with trace.open(encoding='utf-8') as stream:
                raw=stream.read(4_194_305)
            if len(raw)>4_194_304:
                raise RumboError('BAD_INPUT','Steering trace exceeds 4 Mi characters')
            result=inspect_trace(_json(raw,args.input))
        elif args.command=='demo':
            from .demo import create_demo
            result=create_demo(args.root)
        elif args.command=='operator':
            if not sys.stdin.isatty():
                raise RumboError('HUMAN_CONFIRMATION_REQUIRED','Noninteractive invocation refused; use the trusted local operator flow. A terminal is not proof of human identity')
            payload=_json(Path(args.file).read_text(),args.file)
            if args.action == 'decide':
                engine = Engine(args.root, args.owner, 'human', create=False)
                review = _decision_review(engine, payload)
                print('Review the current criteria and evidence. Inspect the separate artifact bytes against the recorded SHA-256 before confirming:')
                print(json.dumps(review, indent=2, ensure_ascii=True))
            print(json.dumps(payload,indent=2,ensure_ascii=args.action == 'decide'))
            phrase='CONFIRM '+args.action
            if input('As the human decision owner, type '+phrase+': ')!=phrase:
                raise RumboError('CANCELLED')
            if args.action != 'decide':
                engine = Engine(args.root, args.owner, 'human')
            result = engine.execute(args.action, payload)
        else:
            if args.command=='mcp':
                # A host starts this before the owner may have initialized the project: answer the
                # handshake, and let each tool call find (or refuse) the ledger as it then stands.
                serve_stdio(_ProjectAtCallTime(args.root,args.actor,args.role));return 0
            # Only the owner's create_contract or demo may start a ledger.
            read_only = args.command in ('verify', 'impact')
            engine=Engine(args.root,args.actor,'viewer' if read_only else args.role,read_only=read_only,create=False)
            if args.command=='call':
                result=engine.execute(args.action,_json(args.json,'--json'))
            elif args.command=='impact':
                from .impact import analyze_impact
                snapshot=engine.snapshot()
                if not snapshot['contract_revision']:
                    raise RumboError('NO_CONTRACT', 'The existing ledger has no owner-approved contract')
                if (args.deadline_options or args.timeline or args.slots is not None) and args.schedule is None:
                    raise RumboError('BAD_INPUT', '--slots, --deadline-options and --timeline require --schedule PATH')
                if args.schedule_template:
                    if args.if_accepted:
                        raise RumboError('BAD_INPUT', 'Use --if-accepted with --schedule, not --schedule-template')
                    from .schedule import template
                    result = template(snapshot)
                else:
                    result=analyze_impact(snapshot, if_accepted=args.if_accepted)
                if args.schedule is not None:
                    from .schedule import forecast
                    spec = _schedule_input(args.schedule)
                    options = dict(deadline_options=args.deadline_options, slots=args.slots)
                    result['schedule'] = forecast(snapshot, spec, **options)
                    if 'scenario' in result:
                        scenario = result['scenario']
                        scenario['schedule'] = forecast(snapshot, spec, assumed_ids=scenario['assumed_ids'], **options)
                    if args.timeline:
                        from .timeline import render
                        sys.stdout.buffer.write(render(snapshot, spec, result).encode('utf-8'))
                        return 0
            elif args.command=='state' and args.question_task is not None:
                result=engine.observe_question(args.question_task, related_task_ids=args.related_task if args.declare_question_context else None)
            else:
                result=engine.checkpoint() if args.command=='verify' else engine.snapshot()
        print(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False))
        return 0
    except (RumboError,OSError,ValueError,RecursionError) as e:
        print(str(e),file=sys.stderr);return 2


if __name__=='__main__':
    raise SystemExit(main())
