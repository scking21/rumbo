"""Advisory replay of externally observed, normalized steering events.

This does not send updates, execute tools, or change Rumbo contract decisions.
A transport commit and evidence from work under that generation are distinct.
"""

MAX_EVENTS = 20_000


def inspect_trace(events):
    """Replay one project trace. Return observations, never action authority."""
    if not isinstance(events, list) or len(events) > MAX_EVENTS:
        raise ValueError("expected a list of at most %d events" % MAX_EVENTS)
    scopes, lanes, receipts, actions, commits = {}, {}, {}, {}, {}
    diagnoses = []
    counts = {}
    last_prior_finish, newest_verified_start = {}, {}
    limits = {
        "bind": ("scope", "lane", "parent"),
        "accepted": ("lane", "parent", "steer"),
        "pending": ("lane", "parent", "steer"),
        "committed": ("lane", "parent", "successor", "steers"),
        "failed": ("lane", "parent", "steer"),
        "resolved": ("lane", "parent", "steer", "evidence"),
        "disconnect": ("lane",),
        "started": ("scope", "action", "generation"),
        "finished": ("scope", "action", "generation", "result"),
    }

    def ident(x):
        return isinstance(x, str) and 0 < len(x) <= 256 and bool(x.strip())

    def pending(scope):
        return scope["queue"]

    action_started_at = {}
    open_actions = {}
    for index, event in enumerate(events):
        def flag(code):
            diagnoses.append({"index": index, "code": code})

        kind = event.get("type") if isinstance(event, dict) else None
        if not isinstance(kind, str) or kind not in limits:
            flag("unknown_event")
            continue
        valid = True
        for key in limits[kind]:
            value = event.get(key)
            if key == "generation":
                valid = valid and type(value) is int and 0 <= value <= MAX_EVENTS
            elif key == "steers":
                valid = valid and isinstance(value, list) and 0 < len(value) <= 256 and all(map(ident, value))
            else:
                valid = valid and ident(value)
        if not valid:
            flag("malformed_event")
            malformed_scope, malformed_lane = event.get("scope"), event.get("lane")
            if kind in ("started", "finished") and ident(malformed_scope) and malformed_scope in scopes:
                scopes[malformed_scope]["incomplete_trace"] = True
            elif kind not in ("bind", "started", "finished") and ident(malformed_lane) and malformed_lane in lanes:
                scopes[lanes[malformed_lane]]["incomplete_trace"] = True
            continue
        if kind == "bind":
            scope, lane, parent = (event[k] for k in ("scope", "lane", "parent"))
            if scope in scopes or lane in lanes:
                flag("duplicate_binding")
                continue
            scopes[scope] = {"lane": lane, "current": parent, "generation": 0,
                             "queue": {}, "unresolved": {}, "responses": {parent},
                             "uncertain": False, "incomplete_trace": False}
            lanes[lane] = scope
            continue
        if kind in ("started", "finished"):
            name, action, generation = (event[k] for k in ("scope", "action", "generation"))
            if name not in scopes:
                flag("unbound_scope")
                continue
            scope = scopes[name]
            key = (name, action)
            if kind == "started":
                if key in actions:
                    if actions[key]["generation"] != generation:
                        flag("conflicting_action_identity")
                        scope["incomplete_trace"] = True
                    else:
                        flag("duplicate_action")
                    continue
                eligible = not (generation != scope["generation"] or pending(scope)
                                or scope["uncertain"] or scope["unresolved"]
                                or scope["incomplete_trace"])
                if not eligible:
                    flag("fenced_start")
                    if generation > scope["generation"]:
                        scope["incomplete_trace"] = True
                if eligible:
                    tallies = counts.setdefault((name, generation), [0, 0])
                    tallies[0] += 1
                action_started_at[key] = index
                open_actions[name] = open_actions.get(name, 0) + 1
                actions[key] = {"scope": name, "action": action, "generation": generation,
                                "eligible": eligible, "result": None}
                continue
            row = actions.get(key)
            if (row is None or row["generation"] != generation or row["result"] is not None
                    or event["result"] not in ("verified", "failed", "unknown")):
                flag("unmatched_finish")
                duplicate = (row is not None and row["generation"] == generation
                             and row["result"] == event["result"])
                if not duplicate:
                    scope["incomplete_trace"] = True
                continue
            row["result"] = event["result"]
            # Keep historical late effects but never allow them to replace a
            # current-generation result.
            open_actions[name] -= 1
            if generation < scope["generation"] or not row["eligible"]:
                flag("late_prior_generation_finish" if generation < scope["generation"]
                     else "fenced_action_finish")
                last_prior_finish[(name, scope["generation"])] = index
            if row["eligible"] and row["result"] == "verified":
                epoch = (name, generation)
                counts[epoch][1] += 1
                newest_verified_start[epoch] = max(newest_verified_start.get(epoch, -1),
                                                   action_started_at[key])
            continue
        lane = event["lane"]
        if lane not in lanes:
            flag("unbound_lane")
            continue
        name = lanes[lane]
        scope = scopes[name]
        if kind == "disconnect":
            scope["uncertain"] = True
            continue
        parent = event["parent"]
        if kind == "resolved":
            key = (lane, parent, event["steer"])
            if key not in scope["unresolved"]:
                flag("unmatched_resolution")
                continue
            receipts[key]["resolution_evidence"] = event["evidence"]
            del scope["unresolved"][key]
            continue
        if parent != scope["current"]:
            if parent in scope["responses"]:
                flag("stale_parent")
                if kind == "committed":
                    prior = commits.get((lane, parent))
                    known = prior == (event["successor"], event["steers"])
                else:
                    receipt = receipts.get((lane, parent, event["steer"]))
                    known = receipt is not None
                    if known and kind == "failed" and receipt["status"] != "failed":
                        flag("contradictory_steer_terminal")
                        known = False
                if not known:
                    scope["incomplete_trace"] = True
            else:
                flag("unknown_parent")
                scope["incomplete_trace"] = True
            continue
        if kind == "committed":
            successor, steers = event["successor"], event["steers"]
            if successor in scope["responses"] or steers != list(pending(scope)):
                flag("unmatched_commit")
                scope["incomplete_trace"] = True
                continue
            # A proven continuation can resolve lost acknowledgment only
            # when it accounts for the complete known FIFO.
            for steering in steers:
                receipts[(lane, parent, steering)]["status"] = "committed"
            commits[(lane, parent)] = (successor, list(steers))
            pending(scope).clear()
            scope["current"] = successor
            scope["responses"].add(successor)
            scope["generation"] += 1
            scope["uncertain"] = False
            continue
        steer = event["steer"]
        key = (lane, parent, steer)
        if kind == "accepted":
            if key in receipts:
                flag("duplicate_steer")
                continue
            if len(pending(scope)) >= 256:
                flag("full_queue")
                scope["incomplete_trace"] = True
                continue
            receipts[key] = {"lane": lane, "parent": parent, "steer": steer, "status": "accepted"}
            pending(scope)[steer] = None
        elif steer not in pending(scope):
            flag("unmatched_steer")
            if key not in receipts:
                scope["incomplete_trace"] = True
        elif kind == "pending":
            receipts[key]["status"] = "pending"
        else:
            receipts[key]["status"] = "failed"
            scope["unresolved"][key] = None
            del pending(scope)[steer]
    def current_receipts_verified(name, state):
        epoch = (name, state["generation"])
        started, verified = counts.get(epoch, (0, 0))
        last = last_prior_finish.get(epoch, -1)
        fresh = last < 0 or newest_verified_start.get(epoch, -1) > last
        return bool(started and verified == started and fresh
                    and not open_actions.get(name) and not pending(state)
                    and not state["uncertain"] and not state["unresolved"]
                    and not state["incomplete_trace"])

    return {
        "scopes": {
            name: {
                "lane": state["lane"], "current": state["current"],
                "generation": state["generation"],
                "queued": list(pending(state)), "uncertain": state["uncertain"],
                "incomplete_trace": state["incomplete_trace"],
                "open_actions": open_actions.get(name, 0),
                "unresolved": [{"parent": parent, "steer": steer}
                               for _, parent, steer in state["unresolved"]],
                "current_receipts_verified": current_receipts_verified(name, state),
            } for name, state in scopes.items()
        },
        "steering": list(receipts.values()),
        "actions": list(actions.values()),
        "diagnoses": diagnoses,
    }
