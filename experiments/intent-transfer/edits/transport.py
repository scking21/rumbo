"""Offline JSON Pointer and the RFC 6902 test/replace operations used by the editors."""
from copy import deepcopy
import re


class PatchError(ValueError):
    pass


def equal(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(equal(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(equal(x, y) for x, y in zip(a, b))
    if type(a) is bool or type(b) is bool:
        return type(a) is type(b) and a == b
    return a == b


def tokens(path):
    if path == '':
        return []
    if not isinstance(path, str) or not path.startswith('/'):
        raise PatchError('invalid pointer')
    parts = path[1:].split('/')
    if any(re.search(r'~(?![01])', part) for part in parts):
        raise PatchError('invalid escape')
    return [part.replace('~1', '/').replace('~0', '~') for part in parts]


def pointer(*segments):
    return ''.join('/' + str(part).replace('~', '~0').replace('/', '~1') for part in segments)


def index(obj, token):
    if isinstance(obj, list):
        if not re.fullmatch(r'0|[1-9][0-9]*', token) or int(token) >= len(obj):
            raise PatchError('invalid array index')
        return int(token)
    if not isinstance(obj, dict) or token not in obj:
        raise PatchError('missing member')
    return token


def read(doc, path):
    for token in tokens(path):
        doc = doc[index(doc, token)]
    return doc


def apply(doc, ops):
    result = deepcopy(doc)
    for op in ops:
        if not isinstance(op, dict) or not {'op', 'path', 'value'} <= op.keys():
            raise PatchError('missing operation property')
        path = op['path']
        actual = read(result, path)
        if op['op'] == 'test':
            if not equal(actual, op['value']):
                raise PatchError('test failed')
        elif op['op'] == 'replace':
            parts = tokens(path)
            if not parts:
                result = deepcopy(op['value'])
            else:
                parent = read(result, pointer(*parts[:-1]))
                parent[index(parent, parts[-1])] = deepcopy(op['value'])
        else:
            raise PatchError('unsupported operation')
    return result
