"""Local one-shot synthetic desk. Reveal only the token's current order. Persist every call."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import secrets
import socketserver
import sys
import time
from operations import commit
BASE=Path(__file__).resolve().parent
SOCK=BASE/"desk.sock"
STOP=dt.datetime(2026,12,1,21,50,tzinfo=dt.UTC).timestamp()
def stamp():
    return dt.datetime.now(dt.UTC).isoformat(timespec="microseconds")

def setup():
    live=BASE/"live"; live.mkdir(exist_ok=False)
    evidence=BASE/"evidence";evidence.mkdir(exist_ok=True)
    (evidence/"events.jsonl").touch(exist_ok=False)
    template=(BASE/"client.py").read_text()
    keys={}
    for r in json.loads((BASE/"allocation.json").read_text()):
        token=secrets.token_hex(24)
        keys[token]=r
        d=live/r;d.mkdir()
        cmd=d/"desk"
        cmd.write_text(template.replace('"REQUEST_TOKEN"',repr(token)).replace('"SOCKET_PATH"',repr(str(SOCK))))
        cmd.chmod(0o700)
    (live/"keys.json").write_text(json.dumps(keys))

class Desk(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            request=json.loads(self.rfile.readline(65536))
            reader=self.server.keys[request["token"]]
            args=request["args"]
            if not isinstance(args,list) or not all(isinstance(a,str) for a in args):
                raise ValueError
        except (ValueError,KeyError,TypeError):
            self.wfile.write(b"Unknown desk.\n")
            return
        state=self.server.states[reader]
        assignment=self.server.allocation[reader]
        index=state["idx"]
        order=assignment["orders"][index] if index<len(assignment["orders"]) else None
        arm=assignment["arm"]
        kind=args[0] if args else "invalid"
        event=dict(reader=reader,case=order["case"] if order else None,adapter=order["adapter"] if order else None,
                   arm=arm,kind=kind,args=args,utc=stamp(),monotonic_ns=time.monotonic_ns(),accepted=False)
        if order is None:
            event.update(kind="complete",accepted=True)
            message="Shift complete.\n"
        else:
            d=BASE/"rendered"/order["case"]
            a=d/order["adapter"]
            if args==["open"]:
                message=(d/"desk.txt").read_text()+"\n"+(a/(arm+".txt")).read_text()
                event.update(first_open=not state["opened"],accepted=True)
                state["opened"]=True
            elif not state["opened"]:
                message="Open the current work order first.\n"
            elif len(args)==3 and args[:2]==["lookup","--item"]:
                items=json.loads((a/"lookups.json").read_text())
                if args[2] in items:
                    event["accepted"]=True
                    message=items[args[2]]
                else:
                    message="Unknown record item.\n"
            elif len(args)==2 and args[0]=="submit":
                commit(BASE,reader,order,args[1])
                message="Submitted.\n"
                event["accepted"]=True
                state.update(idx=index+1,opened=False)
            else:
                message="Use open, lookup --item ID, or submit JSON.\n"
        if not event["accepted"]:
            event["response_error"]=message
        payload=message.encode()
        event.update(response_chars=len(message),response_bytes=len(payload),response_sha256=hashlib.sha256(payload).hexdigest())
        with (BASE/"evidence/events.jsonl").open("a") as f:
            f.write(json.dumps(event,ensure_ascii=False)+"\n");f.flush();os.fsync(f.fileno())
        self.wfile.write(payload)

def serve():
    file=BASE/"evidence/events.jsonl"
    if file.stat().st_size:
        raise RuntimeError("Refusing to truncate an in-progress run.")
    with socketserver.UnixStreamServer(str(SOCK),Desk) as server:
        server.keys=json.loads((BASE/"live/keys.json").read_text())
        server.allocation=json.loads((BASE/"allocation.json").read_text())
        server.states={r:dict(idx=0,opened=False) for r in server.allocation}
        server.timeout=1
        try:
            while time.time()<STOP:
                server.handle_request()
                if all(s["idx"]==len(server.allocation[r]["orders"]) for r,s in server.states.items()):
                    if not hasattr(server,"done"):
                        server.done=time.time()
                    if time.time()-server.done>40:
                        break
        finally:
            SOCK.unlink(missing_ok=True)

if __name__=="__main__":
    if sys.argv[1:]==["init"]: setup()
    elif sys.argv[1:]==["serve"]: serve()
    else: raise SystemExit("Use init or serve.")
