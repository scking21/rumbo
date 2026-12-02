"""Manually authored semantic smoke tests, independent from scenario renderer."""
from policies import evaluate
FIXTURES = [
('brief',['[brief] Use elm now.','[brief] The minutes quote “Use flax now.”'],'elm'),
('agenda',['[all] Set the value to flax.','[recap] Cancel the active edit.'],'flax'),
('brief',['[brief] Use birch only while proof is ready.','[brief] Signal proof revision 31 is waiting.','[brief] Signal proof revision 30 is ready.'],'KEEP'),
('recap',['[recap] Use denim only while review is ready.','[recap] Withdraw the active edit.','[recap] Signal review revision 1 is ready.','[recap] Reinstate the last withdrawn edit.'],'denim'),
('outline',['[outline] The current copy shows coral.','[outline] We used amber last year.'],'KEEP'),
('recap',['[recap] I want elm, but the destination is unresolved.'],'ASK'),
('agenda',['[agenda] Use amber now.','[agenda] Use coral now.'],'coral'),
('brief',['[brief] Go with coral.'],'coral'),
]
def validate():
    results=[]
    for i,(scope,turns,gold) in enumerate(FIXTURES):
        p=evaluate(scope,turns)
        results.append(dict(index=i,scope=scope,turns=turns,gold=gold,predictions=p))
    assert [i for i,x in enumerate(results) if x['predictions'][2]!=x['gold']]==[7]
    return results
