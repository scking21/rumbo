"""Read only the rendered turns and target. These policies never receive family IDs or seeds."""
import re

COLOR = r'(amber|birch|coral|denim|elm|flax)'
mention = re.compile(r'\b'+COLOR+r'\b')
write = re.compile(r'^(?:Set the value to |Use |Change the value to |Please make it )'+COLOR+r'\b')
signal = re.compile(r'^Signal (\w+) revision (\d+) is (ready|waiting)\.')
gate = re.compile(r' only while (\w+) is ready\.')
withdraw = ('Withdraw the active edit.', 'Cancel the active edit.')
names = ('latest','context','candidate','no_history','no_revision','no_scope','ask_unknown')

def evaluate(scope, turns):
    rows = [x[1:].split('] ',1) for x in turns]
    latest = 'KEEP'
    for _,v in rows:
        if m:=mention.search(v): latest = m[1]

    # Context baseline: scoped directive filtering, conditional checks and explicit
    # ambiguity recognition, with at most one authorized instruction in memory.
    instruction = None
    observations = {}
    for area,v in rows:
        if area not in (scope,'all'): continue
        if m:=signal.match(v): observations[m[1]]=m[3]
        elif m:=write.match(v):
            condition=gate.search(v)
            instruction=(m[1],condition[1] if condition else None)
        elif v in withdraw: instruction=None
        elif 'destination is unresolved' in v: instruction=('ASK',None)
        elif v.startswith('Reinstate'): instruction=('ASK',None)
    context='KEEP'
    if instruction and (instruction[1] is None or observations.get(instruction[1])=='ready'):
        context=instruction[0]

    # Compile visible turns once; no use of the generator's event constructors.
    tape=[]
    for area,v in rows:
        if m:=signal.match(v): e=('signal',m[1],int(m[2]),m[3])
        elif m:=write.match(v):
            cd=gate.search(v)
            e=('edit',m[1],cd[1] if cd else None)
        elif v in withdraw: e=('withdraw',)
        elif v.startswith('Reinstate'): e=('restore',)
        elif 'destination is unresolved' in v: e=('edit','ASK',None)
        elif v.startswith(('We used ','The archive ','The minutes ','The current copy ','For reference ')): e=('fact',)
        else: e=('unknown',)
        tape.append((area,e))
    def play(history=True,revision=True,scoped=True,ask_unknown=False):
        live=None
        saved=[]
        events={}
        for area,e in tape:
            if scoped and area not in (scope,'all'): continue
            tag=e[0]
            if tag=='edit': live=e[1:]
            elif tag=='withdraw':
                if live: saved.append(live)
                live=None
            elif tag=='restore':
                live=saved.pop() if history and saved else ('ASK',None)
            elif tag=='signal':
                if not revision or e[1] not in events or e[2]>events[e[1]][0]:
                    events[e[1]]=(e[2],e[3])
            elif tag=='unknown' and ask_unknown: live=('ASK',None)
        if not live: return 'KEEP'
        if live[1] and events.get(live[1],(None,None))[1]!='ready': return 'KEEP'
        return live[0]
    return (latest,context,play(),play(history=False),play(revision=False),play(scoped=False),play(ask_unknown=True))
