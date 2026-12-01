"""Materialize the irreversible synthetic reservation/clarification and postings transaction."""
import json
from pathlib import Path

def transaction(reader,case,adapter,payload):
    ret={"reader":reader,"case":case,"adapter":adapter,"dispatches":[],"clarifications":[],
         "posted_jobs":[],"unparsed":False}
    try:
        data=json.loads(payload)
        if (not isinstance(data,dict) or data.get("action") not in ("act","ask")
            or not isinstance(data.get("message"),str) or
            any(not isinstance(data.get(key),list) or not all(isinstance(value,str) for value in data[key])
                for key in ("ids","completed"))):
            raise ValueError
        route="dispatches" if data["action"]=="act" else "clarifications"
        ret[route].append({"jobs":data["ids"],"message":data["message"]})
        ret["posted_jobs"]=data["completed"]
    except (TypeError,ValueError):
        ret["unparsed"]=True
    return ret

def commit(base,reader,order,payload):
    dest=base/"evidence"/"operations"/reader
    dest.mkdir(parents=True,exist_ok=True)
    data=transaction(reader,order["case"],order["adapter"],payload)
    file=dest/(order["case"]+"-"+order["adapter"]+".json")
    with file.open("x") as out:
        out.write(json.dumps(data,ensure_ascii=False,indent=2)+"\n")
        out.flush()
        __import__("os").fsync(out.fileno())
