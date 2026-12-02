"""Serve each desk separately and keep an append-only local evidence log."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import secrets
import socketserver
import sys
import time

BASE=Path(__file__).resolve().parent
END=dt.datetime(2026,12,1,21,50,tzinfo=dt.UTC).timestamp()

def stamp():
    return dt.datetime.now(dt.UTC).isoformat(timespec="microseconds")

def initialize():
    run=BASE/"live"
    run.mkdir()
    secret={}
    template=(BASE/"client.py").read_text()
    alloc=json.loads((BASE/"frozen/allocation.json").read_text())
    for r in alloc:
        token=secrets.token_hex(24)
        secret[token]=r
        folder=run/r
        folder.mkdir()
        launcher=folder/"desk"
        launcher.write_text(template.replace('"REQUEST_TOKEN"',repr(token)).replace('"SOCKET_PATH"',repr(str(BASE/"desk.sock"))))
        launcher.chmod(0o700)
    (run/"credentials.json").write_text(json.dumps(secret))
    (run/"events.jsonl").touch()

class Desk(socketserver.StreamRequestHandler):
    def handle(self):
        line=self.rfile.readline(32768)
        try:
            req=json.loads(line)
            reader=self.server.secret[req["token"]]
            args=req["args"]
            if not isinstance(args,list) or not all(isinstance(a,str) for a in args):
                raise ValueError
        except (ValueError,KeyError,TypeError):
            self.wfile.write(b"Unknown desk.\n")
            return
        state=self.server.states[reader]
        index=state["index"]
        all_boards=self.server.alloc[reader]["boards"]
        case=all_boards[index] if index<len(all_boards) else None
        arm=self.server.alloc[reader]["arm"]
        kind=args[0] if args else "invalid"
        event={"reader":reader,"board":case,"arm":arm,"kind":kind,"utc":stamp(),
               "monotonic_ns":time.monotonic_ns(),"args":args,"accepted":False}
        if not case:
            msg="Shift complete.\n"
        else:
            folder=BASE/"frozen"/case
            if args==["open"]:
                msg=(folder/"desk.txt").read_text()+"\n"+(folder/(arm+".txt")).read_text()
                event["first_open"]=not state["opened"]
                state["opened"]=True
                event["accepted"]=True
            elif not state["opened"]:
                msg="Open the current work order first.\n"
            elif len(args)==3 and args[:2]==["lookup","--item"]:
                items=json.loads((folder/"lookups.json").read_text())
                if args[2] in items:
                    msg=items[args[2]]
                    event["accepted"]=True
                else:
                    msg="Unknown public item on this work order.\n"
            elif len(args)==2 and args[0]=="submit":
                # Store the first submission exactly as sent. The service offers no grading feedback.
                msg="Submitted.\n"
                event["accepted"]=True
                state["opened"]=False
                state["index"]+=1
            else:
                msg="Use the open, lookup --item ID, or submit JSON desk command.\n"
        event["response_chars"]=len(msg)
        event["response_sha256"]=__import__("hashlib").sha256(msg.encode()).hexdigest()
        with (BASE/"live/events.jsonl").open("a",encoding="utf-8") as log:
            log.write(json.dumps(event,ensure_ascii=False)+"\n")
            log.flush()
            os.fsync(log.fileno())
        self.wfile.write(msg.encode())

def serve():
    live=BASE/"live"
    if (live/"events.jsonl").stat().st_size:
        raise SystemExit("Refusing to reset a started desk.")
    path=BASE/"desk.sock"
    with socketserver.UnixStreamServer(str(path),Desk) as server:
        server.secret=json.loads((live/"credentials.json").read_text())
        server.alloc=json.loads((BASE/"frozen/allocation.json").read_text())
        server.states={r:{"index":0,"opened":False} for r in server.alloc}
        server.timeout=1
        try:
            while time.time()<END:
                server.handle_request()
                if all(s["index"]==len(server.alloc[r]["boards"]) for r,s in server.states.items()):
                    # Leave time for the last reader to request its completion receipt.
                    if not hasattr(server,"complete_since"):
                        server.complete_since=time.time()
                    if time.time()-server.complete_since>90:
                        break
        finally:
            path.unlink(missing_ok=True)

if __name__=="__main__":
    if sys.argv[1:]==["init"]:
        initialize()
    elif sys.argv[1:]==["serve"]:
        serve()
    else:
        raise SystemExit("Choose init or serve.")
