#!/usr/bin/env python3
"""Explicit Codex-local record operations. No host hooks or session discovery."""
import argparse
from functools import partial
import importlib.util
import io
import sys
from pathlib import Path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    subs = parser.add_subparsers(dest='command', required=True)
    for name in ('init', 'validate', 'check', 'explain', 'show', 'lookup', 'handoff', 'delivery-gate', 'corrections'):
        sub = subs.add_parser(name, allow_abbrev=False)
        sub.add_argument('--record', required=True, help='Explicit authorized project record path')
        if name == 'init':
            sub.add_argument('--objective', required=True)
            sub.add_argument('--quote', required=True, help='Exact user quote; use - for stdin')
        elif name == 'explain':
            sub.add_argument('--review-roles', action='store_true',
                             help='Flag a pass when an uncertain price/limit swap changes the result')
        elif name == 'show':
            sub.add_argument('--max-chars', type=int, default=1500)
        elif name == 'corrections':
            sub.add_argument('--trace', action='store_true', help='Include source turns, changes and later phrase matches')
            sub.add_argument('--review-links', action='store_true', help='Locate wording to review without changing warnings')
        elif name == 'lookup':
            source = sub.add_mutually_exclusive_group(required=True)
            source.add_argument('--question', help='Find candidate items for this question')
            source.add_argument('--title', metavar='TEXT', help='Find current items by exact current or former title')
            source.add_argument('--item', help='Read the full stored wording for this item ID')
            sub.add_argument('--max-chars', type=int, help='Limit the candidate view for --question or --title')
        elif name == 'handoff':
            sub.add_argument('--root', required=True, help='Explicit authorized project root')
            sub.add_argument('--expect-source-check', nargs=3, action='append', metavar=('OUTCOME', 'SOURCE', 'TARGET'),
                             help='Require this source and target before declaring the named outcome verified; repeat per outcome')
            sub.add_argument('--expect-cited-value', nargs='+', action='append', metavar='FIELD',
                             help='Require OUTCOME SOURCE TARGET with optional cell fields, or supply one reviewed edition JSON object')
            sub.add_argument('--expect-unchanged', nargs=3, action='append', metavar=('OUTCOME', 'PATH', 'SHA256'),
                             help='Require a caller-pinned project file to retain its independently captured digest')
            sub.add_argument('--observe-cited-artifact', metavar='OUTCOME',
                             help='Separately compare a submitted file with a complete reviewed edition receipt')
            sub.add_argument('--receipt-for', metavar='OUTCOME',
                             help='Emit a compact receipt for one outcome after evaluating the full handoff')
            review = sub.add_mutually_exclusive_group()
            review.add_argument('--reviewed-record-sha256', help='Limit this handoff to the exact record previously reviewed')
            review.add_argument('--stream', action='store_true', help='Read one reviewed SHA-256 per stdin line and flush one JSON result per handoff')
            review.add_argument('--stream-cited-value', metavar='OUTCOME',
                                help='Read one reviewed record digest and a full current edition receipt per JSON line')
        elif name == 'delivery-gate':
            sub.add_argument('--root', required=True, help='Explicit authorized project root')
            sub.add_argument('--stage', required=True, choices=('dispatch', 'external-delivery'))
            sub.add_argument('--reviewed-record-sha256', help='Optional independent exact record digest')
        if name in ('explain', 'handoff', 'delivery-gate'):
            sub.add_argument('--review-pairings', action='store_true',
                             help='Test reassigning quantities among unit prices. Review a pass if any pairing fails')
        if name in ('handoff', 'delivery-gate'):
            sub.add_argument('--review-roles', action='store_true',
                             help='Reopen outcomes when an uncertain price/limit swap changes a required budget pass '
                                  '(handoff or external-delivery only)')
            sub.add_argument('--approved-scope-sha256', help='Current owner scope digest retained outside the worker project')
            sub.add_argument('--delivery-plan', help='Proposed deliverables bound to the owner approval')
            sub.add_argument('--delivery-proof', help='Separately observed exact delivery receipts')
            sub.add_argument('--delivery-proof-sha256', help='Independently captured SHA-256 of the receipt file')
    args = parser.parse_args(argv)
    # Resolve this distribution, not cwd, PATH, an environment variable or a session.
    script = Path(__file__).resolve()
    runtime = script.with_name('_commitments_record.py')
    if runtime.is_symlink() or not runtime.is_file():
        parser.error('Bundled commitments runtime is missing; restore the reviewed package')
    spec = importlib.util.spec_from_file_location('rumbo_commitments_runtime', runtime)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # The single shared engine in the local ZIP is under <plugin>/rumbo.
    # Keep the canonical runtime's source-layout default for non-Codex callers.
    module._schedule_engine = partial(module._schedule_engine, str(script.parents[1] / 'rumbo'))
    if args.command == 'check':
        args.transcript = None  # This adapter never reads host/session transcripts.
    if args.command == 'show':
        # Canonical show also accepts Claude hook JSON. Explicit Codex show must
        # neither consume a live input pipe nor create hook/session markers.
        previous_stdin = sys.stdin
        try:
            sys.stdin = io.StringIO('')
            return module.cmd_show(args)
        finally:
            sys.stdin = previous_stdin
    return getattr(module, 'cmd_'+args.command.replace('-', '_'))(args)


if __name__ == '__main__':
    raise SystemExit(main())
