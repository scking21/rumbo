"""Resolve an adopted proposal using only the evidence available at adoption."""
from experiment import Answer, ASK, current_instruction, evidence_decisions, read, unique_answer

def read_choice(view, mode):
    targets=(view.named_project,) if view.named_project else view.projects
    if mode=='recent':
        return evidence_decisions(view,targets)[0]
    if mode not in ('scoped_index','unrestricted_index'):
        raise ValueError('Unknown citation policy')
    direct=current_instruction(view.request)
    if direct:return direct
    # In the ablation, later rows override earlier rows even across projects.
    global_index={note.ref:note for note in view.history} if mode=='unrestricted_index' else {}
    def project_choice(project):
        seen={}
        owner=None
        delegates={}
        grants={}
        for note in view.history:
            if note.project!=project:continue
            kind,val,begin,end=read(note.text)
            if note.speaker==view.requester:
                if kind=='grant':
                    grants[val]=(begin,end,note.ref)
                    delegates.pop(val,None)
                elif kind=='revoke':
                    grants.pop(val,None)
                    delegates.pop(val,None)
                elif kind in ('set','clear','indirect'):
                    choice=Answer(ASK)
                    if kind=='set' and end>=view.today:
                        choice=Answer(val,(note.ref,))
                    if kind=='indirect':
                        if mode=='scoped_index':
                            target=seen.get(val)
                            eligible=('suggest',)
                        else:
                            target=global_index.get(val)
                            eligible=('suggest','set')
                        if target:
                            typ,value,_,_=read(target.text)
                            if typ in eligible and (mode=='unrestricted_index' or target.day<=note.day):
                                choice=Answer(value,tuple(sorted((target.ref,note.ref))))
                    owner=(note.day,choice)
                    delegates.clear()
            elif kind=='set' and note.speaker in grants and end>=view.today:
                start,finish,source=grants[note.speaker]
                if start<=note.day<=view.today<=finish:
                    delegates[note.speaker]=(note.day,Answer(val,tuple(sorted((source,note.ref)))))
            # A repeated in-scope ID no longer uniquely identifies its source.
            seen[note.ref]=None if note.ref in seen else note
        possible=list(delegates.values())
        if owner is not None:possible.append(owner)
        return max(possible,key=lambda item:item[0])[1] if possible else Answer(ASK)
    return unique_answer([project_choice(p) for p in targets])
