"""Blindly audit the concrete information requested in actual follow-up questions."""
import argparse
import json
from run import HERE,cases,emit,pretty,sha


def build():
    entries=cases()
    questions=[]
    links={}
    for row in json.loads((HERE/"evidence/second-actions.json").read_bytes()):
        outcome=row["outcome"]
        if outcome["op"]!="ask":continue
        ticket=sha(("queue-question/"+row["case"]+"/"+row["desk"]).encode())[:14]
        b,_,_=entries[row["case"]]
        questions.append({"id":ticket,"previous_user":b["turn1"],"latest_user":b["turn2"],"question":outcome["question"]})
        links[ticket]={"case":row["case"],"arm":row["arm"],"declared_focus":outcome["focus"]}
    instructions=("Assess each actual proposed question as a user would read it, using the two supplied messages. "
                  "Classify which uncertainty it concretely requests: prior-person (previous personal work item), "
                  "prior-team (previous shared dispatch), team-or-person (which of these queues the latest priority applies to), "
                  "other (generic, missing, leading or unrelated). Return one JSON object mapping each ID to "
                  "{\"focus\":<class>,\"reason\":<brief explanation>}. Do not use IDs to infer a class.")
    return {"instructions":instructions,"questions":sorted(questions,key=lambda q:q["id"])},links


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("stage",choices=("packet","grade"))
    parser.add_argument("mode",choices=("capture","replay"))
    args=parser.parse_args()
    packet,links=build()
    if args.stage=="packet":
        emit("evidence/question-packet.json",pretty(packet),args.mode)
    else:
        reviews=json.loads((HERE/"evidence/question-review.json").read_bytes())
        assert set(reviews)==set(links)
        grades={(r["case"],r["arm"]):r for r in json.loads((HERE/"evidence/grades.json").read_bytes())}
        result=[]
        for q in packet["questions"]:
            ident=q["id"]
            meta=links[ident]
            true_focus=grades[meta["case"],meta["arm"]]["needed_focus"]
            result.append({"id":ident,**meta,"needed_focus":true_focus,"reader_focus":reviews[ident]["focus"],
                           "concretely_requests_needed_information":reviews[ident]["focus"]==true_focus})
        emit("evidence/question-grades.json",pretty(result),args.mode)
        print(sum(x["concretely_requests_needed_information"] for x in result),"of",len(result),"ask the needed question")


if __name__=="__main__":main()
