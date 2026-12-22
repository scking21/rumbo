#!/usr/bin/env python3
"""Local, passive observations of an explicitly selected Codex runner. Never launches a job or stores events."""
import argparse
from datetime import datetime, timezone
import json
import re
import sys

ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z')
STATES = {'pending_init', 'running', 'interrupted', 'completed', 'errored', 'shutdown', 'not_found'}
KINDS = {'tool_call', 'command_execution', 'mcp_tool_call', 'hook_prompt', 'function_call_output',
         'sub_agent_activity', 'collab_tool_call'}
TOOLS = {'spawn_agent','send_input','wait','close_agent','send_message','followup_task','interrupt_agent','list_agents'}
EDGES = {'item.started','item.updated','item.completed'}

def ok(check):
    if not check:
        raise ValueError('invalid input')

def identifier(value):
    return isinstance(value, str) and bool(ID.fullmatch(value))

def unique(pairs):
    v = {}
    for key, value in pairs:
        ok(key not in v)
        v[key] = value
    return v

def decode(raw):
    def reject(_): raise ValueError('invalid number')
    value = json.loads(raw, object_pairs_hook=unique, parse_constant=reject)
    ok(isinstance(value, dict))
    return value

def document():
    raw = sys.stdin.buffer.read(65537)
    ok(len(raw) <= 65536)
    return decode(raw)

def keyset(value, required, optional=()):
    ok(isinstance(value, dict) and set(required) <= set(value) <= set(required) | set(optional))

def version(v):
    ok(isinstance(v, str))
    m = re.fullmatch(r'(?:codex-cli )?(\d{1,4})\.(\d{1,4})\.(\d{1,4})([-+][A-Za-z0-9.-]+)?',v)
    ok(m is not None)
    return tuple(int(m[i]) for i in range(1,4)) + (0 if (m[4] or '').startswith('-') else 1,)

def events(thread, workers, stream, discover=False, follow=False):
    ok((thread is None or identifier(thread)) and len(workers)<=64 and len(set(workers))==len(workers)
       and all(identifier(w) and w != thread for w in workers))
    rows = {w:{'worker_number':i,'last_observed':'unobserved','last_sequence':None,'running_observed':False}
            for i,w in enumerate(workers,1)}
    def emit(row, seq):
        if follow:
            # This is when this process read the evidence, not a clock in the CLI producer.
            print(json.dumps({'receipt':'worker_observation','source_sequence':seq,'worker':row.copy(),
                              'locally_read_at_utc':datetime.now(timezone.utc).isoformat(),'live_now_verified':False,
                              'assignment_verified':False,'acceptance_verified':False},sort_keys=True),flush=True)
    counts = {k:0 for k in sorted(KINDS)}
    health={'fatal_errors':0,'warnings':0,'item_errors':0,'completed_turns':0,'failed_turns':0,'last_terminal':None}
    def observed_health(kind):
        if follow:
            print(json.dumps({'receipt':'health_observation','source_sequence':seq,'kind':kind,
                              'locally_read_at_utc':datetime.now(timezone.utc).isoformat(),'acceptance_verified':False}),flush=True)
    seen = {}; seq = 0; total = 0; turns = 0; ended = 0; unknown = 0; started = False
    while True:
        raw = stream.readline(524289)
        if not raw: break
        seq+=1;total+=len(raw)
        ok(len(raw)<=524288 and total<=8*1024*1024 and seq<=20000)
        ev=decode(raw); kind=ev.get('type');ok(isinstance(kind,str))
        if kind=='thread.started':
            actual=ev.get('thread_id');ok(not started and seq==1 and identifier(actual) and actual not in rows)
            if thread is None:thread=actual
            ok(actual==thread)
            started=True;continue
        ok(started)
        if kind=='turn.started': turns+=1;continue
        if kind in ('turn.completed','turn.failed'):
            ended+=1;health['completed_turns' if kind=='turn.completed' else 'failed_turns']+=1
            health['last_terminal']=kind;observed_health(kind);continue
        if kind=='error':
            health['fatal_errors']+=1;observed_health('fatal_error');continue
        if kind not in EDGES: unknown+=1;continue
        it=ev.get('item');ok(isinstance(it,dict))
        itemid=it.get('id');typ=it.get('type');ok(identifier(itemid) and isinstance(typ,str))
        if typ=='error' and kind=='item.completed':
            key=(typ,itemid);signal='warnings' if it.get('severity')=='warning' else 'item_errors'
            if key in seen:ok(seen[key]==signal);continue
            seen[key]=signal;health[signal]+=1;observed_health(signal);continue
        if typ not in KINDS:continue
        # Only count terminal item evidence; a start and completion denote one attempt, not two.
        if kind!='item.completed':continue
        identity=(typ,itemid)
        if typ!='collab_tool_call':
            if identity not in seen:seen[identity]=None;counts[typ]+=1
            continue
        tool=it.get('tool');sender=it.get('sender_thread_id'); receivers=it.get('receiver_thread_ids');states=it.get('agents_states')
        ok(isinstance(tool,str) and identifier(sender) and isinstance(receivers,list) and len(receivers)<=1024
           and all(identifier(w) for w in receivers) and len(set(receivers))==len(receivers) and isinstance(states,dict) and len(states)<=1024)
        status=it.get('status');ok(status in {'in_progress','completed','failed','interrupted'})
        signals={}
        for w,observed in states.items():
            ok(identifier(w) and isinstance(observed,dict) and isinstance(observed.get('status'),str))
            signals[w]=observed['status']
        signature=(tool,sender,tuple(sorted(receivers)),tuple(sorted(signals.items())),status)
        if identity in seen:ok(seen[identity]==signature);continue
        seen[identity]=signature;counts[typ]+=1
        if tool not in TOOLS or sender!=thread or status!='completed':continue
        if discover and tool=='spawn_agent':
            for w in receivers:
                ok(w!=thread)
                if w not in rows:
                    ok(len(rows)<64)
                    rows[w]={'worker_number':len(rows)+1,'last_observed':'unobserved','last_sequence':None,'running_observed':False}
        for w in rows:
            # list_agents can report a known worker by keyed state with no receiver list.
            if w not in receivers and not (tool=='list_agents' and not receivers and w in signals):continue
            old=rows[w].copy()
            row=rows[w]
            if tool=='spawn_agent' and row['last_observed']=='unobserved':
                row.update(last_observed='created',last_sequence=seq)
            # Only an attributable, successful status read is activity evidence. A completed
            # spawn may legitimately carry no agent state. Anonymous activity has no child ID.
            if tool in ('wait','list_agents') and w in signals and signals[w] in STATES:
                state=signals[w]
                row.update(last_observed=state,last_sequence=seq,running_observed=(row['running_observed'] or state=='running'))
            if row!=old:emit(row,seq)
    ok(started)
    return {'health':health,'observations':counts,'turn_started':turns,'turn_terminal':ended,'unknown_event_types':unknown,
            'workers':list(rows.values()),'assignment_verified':False,'receipt':'stream_summary','evidence':'historical observations in the supplied stream',
            'live_now_verified':False,'coverage_seconds':None,'acceptance_verified':False,'hook_execution_verified':False}

def skill(s):
    keyset(s,{'runner','skill','cli_version','observations'},{'expected_source'})
    name=s['skill'];host=s['runner'];obs=s['observations']; ver=version(s['cli_version'])
    ok(identifier(host) and isinstance(name,str) and 0<len(name)<=128 and name==name.strip()
       and all(c.isprintable() for c in name) and isinstance(obs,list) and len(obs)<=32)
    def source(x):
        keyset(x,{'package','authority'})
        ok(all(isinstance(v,str) and 0<len(v)<=512 and v==v.strip() and all(c.isprintable() for c in v) for v in x.values()))
    wanted=s.get('expected_source')
    if wanted is not None:source(wanted)
    action='read_exact_name'; transient=None; turn=0;held=False
    outcome={'not_listed','read_ok','denied','auth_required','disabled','not_found','http_startup_transient','next_turn'}
    for r in obs:
        keyset(r,{'runner','skill','result','turn'},{'resolved_source','phase','http_status'})
        state=r['result'];t=r['turn'];ok(state in outcome and type(t) is int and t>=turn and t>=1);turn=t
        if held:continue
        if (r['runner'],r['skill'])!=(host,name) or state in {'denied','auth_required','disabled','not_found'}:
            held=True;action='hold'
        elif state=='read_ok':
            actual=r.get('resolved_source')
            if actual is not None:source(actual)
            if wanted is None or actual is None:action='verify_resolved_source'
            elif actual!=wanted:held=True;action='hold'
            else:action='follow_read_skill'
        elif state=='http_startup_transient':
            if (transient is not None or ver<(0,179,0,1) or r.get('phase')!='mcp_http_startup'
                    or type(r.get('http_status')) is not int or r['http_status'] not in {408,429,500,502,503,504}):held=True;action='hold'
            else:transient=t;action='wait_for_next_turn'
        elif state=='next_turn':
            if transient is not None and t>transient and action=='wait_for_next_turn':action='retry_exact_name_once'
        elif state=='not_listed' and transient is None:action='read_exact_name'
    return {'action':action,'lookup_performed_by_reporter':False,'skill_execution_verified':False}

def recover(s):
    keyset(s,{'thread','mode','runner','saved'},{'observed','cli_version'})
    ok(identifier(s['runner']) and identifier(s['thread']) and s['mode'] in ('resume','fork'))
    def settings(x):
        keyset(x,{'model','provider','effort'});ok(all(identifier(v) for v in x.values()))
    settings(s['saved']); result='unverified'
    if 'observed' in s:
        r=s['observed'];keyset(r,{'runner','source_thread','thread','settings'})
        settings(r['settings']);ok(identifier(r['thread']))
        same=(r['thread']==s['thread']) if s['mode']=='resume' else (r['thread']!=s['thread'])
        result='matched' if (r['runner']==s['runner'] and r['source_thread']==s['thread'] and same and s['saved']==r['settings']) else 'mismatch'
    supported=s.get('cli_version') is not None and version(s['cli_version'])>=(0,178,0,1)
    return {'argv':['codex','exec',s['mode'],'--json',s['thread']] if supported and result!='mismatch' else None,
            'recovery_route':'native_saved_settings' if supported else 'hold_unverified_runtime','status':result,
            'settings_verified':result=='matched','basis':'supplied host observations, not an independent host query',
            'executed':False,'acceptance_verified':False}

def main():
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='cmd',required=True)
    e=sub.add_parser('events',help='inspect one approved exec --json stdout stream');bind=e.add_mutually_exclusive_group(required=True);bind.add_argument('--thread');bind.add_argument('--bind-first-thread',action='store_true',help='use the first thread.started from this approved pipe')
    e.add_argument('--worker',action='append',default=[]);e.add_argument('--discover-workers',action='store_true',help='track identified successful spawns on this exact parent');e.add_argument('--follow',action='store_true',help='emit each worker observation immediately, before EOF')
    sub.add_parser('skill',help='choose the next permitted lookup from scoped host observations on stdin')
    sub.add_parser('recover',help='compare saved/observed identities and render a no-override recovery command')
    a=p.parse_args()
    try: result=events(a.thread,a.worker,sys.stdin.buffer,a.discover_workers,a.follow) if a.cmd=='events' else (skill if a.cmd=='skill' else recover)(document())
    except (ValueError,UnicodeError,TypeError,RecursionError,KeyError):
        print('rumbo-codex-runner: invalid or out-of-scope input',file=sys.stderr);return 2
    print(json.dumps(result,sort_keys=True));return 0
if __name__=='__main__':raise SystemExit(main())
