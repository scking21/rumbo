#!/usr/bin/env python3
"""Single-desk client provided to each reader."""
import json
import socket
import sys

with socket.socket(socket.AF_UNIX) as s:
    s.connect("SOCKET_PATH")
    s.sendall((json.dumps({"token":"REQUEST_TOKEN","args":sys.argv[1:]})+"\n").encode())
    s.shutdown(socket.SHUT_WR)
    with s.makefile("rb") as f:
        sys.stdout.buffer.write(f.read())
