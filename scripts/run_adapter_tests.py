#!/usr/bin/env python3
"""Run the Claude adapter's tests (rumbo/tests) side by side, in one process per group of tests.

They start hundreds of short processes, so one after another they mostly wait. Every test runs: the count is
compared with what unittest finds. A group that fails runs once more by itself, since a test that measures time can
fail on a busy machine; that is printed, and a group that fails again fails the run.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import unittest

GROUP = 12  # tests per process, all of one class


def names(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from names(item)
        else:
            yield item.id()


def groups(found):
    classes = {}
    for name in found:
        classes.setdefault(name.rsplit('.', 1)[0], []).append(name)
    parts = [tests[start:start + GROUP] for tests in classes.values() for start in range(0, len(tests), GROUP)]
    return sorted(parts, key=len, reverse=True)


def run(tests, env):
    done = subprocess.run([sys.executable, '-m', 'unittest', *tests], capture_output=True, text=True, env=env)
    ran, skipped = re.search(r'^Ran (\d+) test', done.stderr, re.M), re.search(r'skipped=(\d+)', done.stderr)
    return done, int(ran.group(1)) if ran else 0, int(skipped.group(1)) if skipped else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1] / 'rumbo',
                        help='the folder that holds tests/ (default: rumbo)')
    parser.add_argument('--jobs', type=int, default=os.cpu_count() or 2, help='processes at once (default: one per CPU)')
    args = parser.parse_args()
    os.chdir(args.root)
    sys.path.insert(0, 'tests')
    found = list(names(unittest.defaultTestLoader.discover('tests')))
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, ['tests', os.environ.get('PYTHONPATH')])))
    start, total, skips, again = time.monotonic(), 0, 0, []
    with ThreadPoolExecutor(max(1, args.jobs)) as pool:
        for tests, (done, ran, skipped) in ((tests, future.result()) for tests, future in [
                (tests, pool.submit(run, tests, env)) for tests in groups(found)]):
            if done.returncode:
                again.append((tests, done))
            else:
                total, skips = total + ran, skips + skipped
    failed = 0
    for tests, first in again:
        done, ran, skipped = run(tests, env)
        total, skips = total + ran, skips + skipped
        label = tests[0].rsplit('.', 1)[0]
        if done.returncode:
            failed += 1
            print('FAILED %s\n%s%s' % (label, done.stdout, done.stderr))
        else:
            print('PASSED ALONE %s, after failing beside the others:\n%s' % (label, first.stderr))
    print('Ran %d of %d tests in %.0f s, %d at once: %d skipped, %d groups failed' % (
        total, len(found), time.monotonic() - start, max(1, args.jobs), skips, failed))
    if not found or total != len(found):
        print('Not every test ran.', file=sys.stderr)
        return 1
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
