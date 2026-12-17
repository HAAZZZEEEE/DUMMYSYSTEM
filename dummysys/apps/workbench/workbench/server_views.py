"""只允许编辑标签和保存查询条件，沿用工作台会话及来源校验。"""
import json
import os
from pathlib import Path
import tempfile
import threading

from dummysys_core import locations as loc

_LOCK = threading.Lock()
BUILTINS = {'dev': {'all': ['scope:dev']}, 'ops': {'all': ['scope:ops']},
            'all': {}, 'unclassified': {'none': ['scope:dev', 'scope:ops']}}


def revision(path):
    try:
        info = path.stat()
        return f'{info.st_ino}-{info.st_mtime_ns}-{info.st_size}'
    except FileNotFoundError:
        return 'absent'


def strings(values):
    return isinstance(values, list) and all(isinstance(x, str) and x.strip() for x in values)


def valid_rule(rule):
    return (isinstance(rule, dict) and not set(rule) - {'all', 'any', 'none'}
            and any(rule.values()) and all(strings(v) for v in rule.values()))


def read_views(path):
    rules = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    if not isinstance(rules, dict) or any(
            key in BUILTINS or not key.strip() or not valid_rule(rule) for key, rule in rules.items()):
        raise ValueError
    return rules


def replace_json(path, data, expected):
    fd, name = tempfile.mkstemp(dir=path.parent, prefix='.inventory-')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        if revision(path) != expected:
            raise FileExistsError
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def edit_inventory(workspace, payload):
    root = loc.runtime(workspace) / 'servers'
    action = payload.get('action')
    with _LOCK:
        if action == 'save':
            path = root / 'views.json'
            rules = read_views(path)
            name, rule = payload.get('name'), payload.get('rule')
            if (not isinstance(name, str) or not name.strip() or name in BUILTINS
                    or name in rules or not valid_rule(rule)):
                raise ValueError
            rules[name] = rule
            replace_json(path, rules, payload.get('version'))
            return
        aliases, tag = payload.get('aliases'), payload.get('tag')
        if (action not in ('add', 'remove') or not strings(aliases) or not aliases
                or not isinstance(tag, str) or not tag.strip() or tag != tag.strip()):
            raise ValueError
        path = root / 'profiles.json'
        doc = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(doc, dict) or doc.get('schema_version') != 1:
            raise ValueError
        targets = set(aliases)
        for row in doc['profiles']:
            if row['alias'] not in targets:
                continue
            targets.remove(row['alias'])
            tags = row.setdefault('tags', [])
            if not strings(tags):
                raise ValueError
            if action == 'add' and tag not in tags:
                tags.append(tag)
            elif action == 'remove' and tag in tags:
                tags.remove(tag)
        if targets:
            raise ValueError
        replace_json(path, doc, payload.get('version'))
