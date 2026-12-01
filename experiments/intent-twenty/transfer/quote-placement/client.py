#!/usr/bin/env python3
import json
import socket
import sys
with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as sock:
    sock.connect("SOCKET_PATH")
    sock.sendall((json.dumps(dict(token="REQUEST_TOKEN",args=sys.argv[1:]))+"\n").encode())
    with sock.makefile("rb") as source:
        sys.stdout.buffer.write(source.read())
