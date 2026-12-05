"""Hook launcher: run record.py's command line from its cached bytecode.

Python compiles a script it runs directly on every start and caches only the
modules it imports. record.py is large, so compiling it took about half of each
hook's run. Importing it lets Python reuse __pycache__/record.*.pyc; this file
stays small enough that compiling it costs nothing. When the plugin directory
is not writable, Python compiles record.py in memory as before.
"""
import sys

import record

sys.exit(record.main())
