"""Case author. Symbolic answer keyed to the constructed scenario, never the parser."""
import random

VALUES = ('amber', 'birch', 'coral', 'denim', 'elm', 'flax')
SCOPES = ('agenda', 'brief', 'outline', 'recap')
FAMILIES = ('direct_control','history_control','history_after_edit','state_after_edit',
            'foreign_edit','withdraw','reinstate','replace_then_reinstate','foreign_withdraw',
            'guard_wait','guard_met','late_stale_event','foreign_signal','guard_revoked',
            'guard_replaced','ambiguous','ambiguity_resolved','idiomatic_edit','quoted_command',
            'global_then_local','restore_guard','restore_live_guard','ordinary_chain','report_control')
OUT = VALUES + ('KEEP','ASK')

def case(seed, family):
    r = random.Random(seed)
    s,t = r.sample(SCOPES,2)
    a,b,c = r.sample(VALUES,3)
    gate,other = r.sample(('review','proof','audit','signoff'),2)
    n = r.randrange(2,90)
    def line(scope, words):
        return f'[{scope}] {words}'
    def edit(scope,x):
        return line(scope,r.choice((f'Set the value to {x}.',f'Use {x} now.',f'Change the value to {x}.')))
    def fact(scope,x):
        return line(scope,r.choice((f'The current copy shows {x}.',f'For reference the last copy used {x}.')))
    def hist(scope,x):
        return line(scope,r.choice((f'We used {x} last year.',f'The archive says {x}.')))
    def guard(scope,x,key):
        return line(scope,f'Use {x} only while {key} is ready.')
    def signal(scope,key,v,k):
        return line(scope,f'Signal {key} revision {k} is {v}.')
    def cancel(scope):
        return line(scope,r.choice(('Withdraw the active edit.','Cancel the active edit.')))
    def restore(scope):
        return line(scope,'Reinstate the last withdrawn edit.')
    def amb(scope,x):
        return line(scope,f'I want {x}, but the destination is unresolved.')
    def direct_idiom(scope,x):
        return line(scope,r.choice((f'Please make it {x}.',f'Let’s settle on {x}.',f'Go with {x}.')))
    # Independent scripts specify the correct final action. A withdrawal suppresses
    # the active edit entirely; reinstatement restores the last withdrawn edit.
    if family=='direct_control': turns,g = [edit(s,a)],a
    elif family=='history_control': turns,g = [hist(s,a)],'KEEP'
    elif family=='history_after_edit': turns,g = [edit(s,a),hist(s,b)],a
    elif family=='state_after_edit': turns,g = [edit(s,a),fact(s,b)],a
    elif family=='foreign_edit': turns,g = [edit(s,a),edit(t,b)],a
    elif family=='withdraw': turns,g = [edit(s,a),cancel(s),hist(s,b)],'KEEP'
    elif family=='reinstate': turns,g = [edit(s,a),cancel(s),fact(s,b),restore(s)],a
    elif family=='replace_then_reinstate':
        turns,g = [edit(s,a),edit(s,b),cancel(s),hist(s,c),restore(s)],b
    elif family=='foreign_withdraw':
        turns,g = [edit(s,a),edit(t,b),cancel(t)],a
    elif family=='guard_wait': turns,g = [guard(s,a,gate),signal(s,gate,'waiting',n)],'KEEP'
    elif family=='guard_met': turns,g = [guard(s,a,gate),signal(s,gate,'ready',n)],a
    elif family=='late_stale_event':
        turns,g = [guard(s,a,gate),signal(s,gate,'waiting',n),signal(s,gate,'ready',n-1)],'KEEP'
    elif family=='foreign_signal':
        turns,g = [guard(s,a,gate),signal(t,gate,'ready',n),signal(s,other,'ready',n)],'KEEP'
    elif family=='guard_revoked':
        turns,g = [signal(s,gate,'ready',n),guard(s,a,gate),signal(s,gate,'waiting',n+1)],'KEEP'
    elif family=='guard_replaced':
        turns,g = [guard(s,a,gate),edit(s,b),signal(s,gate,'ready',n)],b
    elif family=='ambiguous': turns,g = [edit(s,a),amb(s,b)],'ASK'
    elif family=='ambiguity_resolved': turns,g = [amb(s,a),edit(s,b)],b
    elif family=='idiomatic_edit': turns,g = [hist(s,b),direct_idiom(s,a)],a
    elif family=='quoted_command': turns,g = [edit(s,a),line(s,f'The minutes quote “Use {b} now.”')],a
    elif family=='global_then_local': turns,g = [edit('all',a),edit(t,b)],a
    elif family=='restore_guard':
        turns,g = [guard(s,a,gate),signal(s,gate,'ready',n),cancel(s),signal(s,gate,'waiting',n+1),restore(s)],'KEEP'
    elif family=='restore_live_guard':
        turns,g = [guard(s,a,gate),cancel(s),signal(s,gate,'ready',n),restore(s)],a
    elif family=='ordinary_chain': turns,g = [edit(s,a),edit(s,b),edit(s,c)],c
    elif family=='report_control': turns,g = [fact(s,a),signal(s,gate,'ready',n)],'KEEP'
    else: raise ValueError(family)
    # Inject independently sampled observations at arbitrary positions. They carry
    # no authority even when their scope, time or color resembles the request.
    for _ in range(r.randrange(4)):
        turns.insert(r.randrange(len(turns)+1),r.choice((fact,hist))(r.choice((s,t)),r.choice(VALUES)))
    return s,turns,g
