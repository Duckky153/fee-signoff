"""A small MCP server loop over stdio, standard library only, shared by the books server and the calculator.

Messages are JSON-RPC 2.0, one per line, UTF-8. Nothing but MCP messages is written to stdout; logs go to a file.
The protocol version is the one the command line 2.1.322 offers (2025-11-25). A tool result carries its JSON both as text
content (what the model reads) and as structuredContent.
"""
import hashlib
import json
import os
import re
import sys
import time

PROTOCOL = '2025-11-25'


def validate(value, schema, path='arguments'):
    """A small JSON Schema check: type, properties, required, additionalProperties false, enum, pattern, items,
    minItems, maxItems, minimum, maximum. Returns a list of plain problems."""
    problems = []
    t = schema.get('type')
    types = t if isinstance(t, list) else [t] if t else []
    ok = {'object': lambda v: isinstance(v, dict), 'string': lambda v: isinstance(v, str),
          'integer': lambda v: isinstance(v, int) and not isinstance(v, bool),
          'number': lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
          'boolean': lambda v: isinstance(v, bool), 'array': lambda v: isinstance(v, list), 'null': lambda v: v is None}
    if types and not any(ok[x](value) for x in types):
        return [f'{path} must be {" or ".join(types)}']
    if 'enum' in schema and value not in schema['enum']:
        problems.append(f'{path} must be one of {schema["enum"]}')
    if isinstance(value, str) and 'pattern' in schema and not re.fullmatch(schema['pattern'], value):
        problems.append(f'{path} is not in the expected form')
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if 'minimum' in schema and value < schema['minimum']:
            problems.append(f'{path} is below {schema["minimum"]}')
        if 'maximum' in schema and value > schema['maximum']:
            problems.append(f'{path} is above {schema["maximum"]}')
    if isinstance(value, dict):
        props = schema.get('properties', {})
        for r in schema.get('required', []):
            if r not in value:
                problems.append(f'{path}.{r} is missing')
        if schema.get('additionalProperties') is False:
            for k in value:
                if k not in props:
                    problems.append(f'{path}.{k} is not a known field')
        for k, v in value.items():
            if k in props:
                problems += validate(v, props[k], f'{path}.{k}')
    if isinstance(value, list):
        if 'minItems' in schema and len(value) < schema['minItems']:
            problems.append(f'{path} needs at least {schema["minItems"]} items')
        if 'maxItems' in schema and len(value) > schema['maxItems']:
            problems.append(f'{path} takes at most {schema["maxItems"]} items')
        for i, v in enumerate(value):
            if 'items' in schema:
                problems += validate(v, schema['items'], f'{path}[{i}]')
    return problems


def _send(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, separators=(',', ':')) + '\n')
    sys.stdout.flush()


def _log(path, entry):
    if not path:
        return
    with open(path, 'a') as f:
        f.write(json.dumps(entry, ensure_ascii=False) + '\n')


class Tool:
    def __init__(self, name, title, description, input_schema, output_schema, handler, annotations, log_args=()):
        self.name, self.title, self.description = name, title, description
        self.input_schema, self.output_schema, self.handler = input_schema, output_schema, handler
        self.annotations, self.log_args = annotations, log_args

    def listing(self):
        return {'name': self.name, 'title': self.title, 'description': self.description,
                'inputSchema': self.input_schema, 'outputSchema': self.output_schema, 'annotations': self.annotations}


class Refusal(Exception):
    """A refusal the model should read: a typed reason and one plain sentence."""
    def __init__(self, reason, sentence, **extra):
        super().__init__(sentence)
        self.reason, self.sentence, self.extra = reason, sentence, extra


def serve(name, version, instructions, tools, log_path=None):
    by_name = {t.name: t for t in tools}
    if '--list-tools' in sys.argv[1:]:
        print(json.dumps([t.listing() for t in tools], indent=1))
        return
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            _send({'jsonrpc': '2.0', 'id': None, 'error': {'code': -32700, 'message': 'not JSON'}})
            continue
        mid, method = msg.get('id'), msg.get('method')
        if mid is None:  # a notification: nothing to answer
            continue
        if method == 'initialize':
            _send({'jsonrpc': '2.0', 'id': mid, 'result': {
                'protocolVersion': PROTOCOL, 'capabilities': {'tools': {'listChanged': False}},
                'serverInfo': {'name': name, 'version': version}, 'instructions': instructions}})
        elif method == 'ping':
            _send({'jsonrpc': '2.0', 'id': mid, 'result': {}})
        elif method == 'tools/list':
            _send({'jsonrpc': '2.0', 'id': mid, 'result': {'tools': [t.listing() for t in tools]}})
        elif method == 'tools/call':
            params = msg.get('params') or {}
            tool = by_name.get(params.get('name'))
            args = params.get('arguments') or {}
            if not tool:
                _send({'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32602, 'message': 'unknown tool'}})
                continue
            entry = {'time': round(time.time(), 3), 'tool': tool.name,
                     'args_sha256': hashlib.sha256(json.dumps(args, sort_keys=True).encode()).hexdigest()[:16]}
            for k in tool.log_args:
                entry[k] = args.get(k)
            problems = validate(args, tool.input_schema)
            if problems:
                result, is_error = {'reason': 'bad_arguments', 'message': '; '.join(problems[:6])}, True
            else:
                try:
                    result, is_error = tool.handler(args), False
                except Refusal as r:
                    result, is_error = {'reason': r.reason, 'message': r.sentence, **r.extra}, True
                except Exception:  # never a traceback: it could carry a local path
                    result, is_error = {'reason': 'tool_failed', 'message': 'The tool failed on this input.'}, True
            entry['outcome'] = result.get('reason', 'error') if is_error else 'ok'
            if not is_error and isinstance(result, dict) and result.get('result_id'):
                entry['result_id'] = result['result_id']
            _log(log_path, entry)
            body = {'content': [{'type': 'text', 'text': json.dumps(result, ensure_ascii=False)}], 'isError': is_error}
            if not is_error:
                body['structuredContent'] = result
            _send({'jsonrpc': '2.0', 'id': mid, 'result': body})
        else:
            _send({'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32601, 'message': 'unknown method'}})


def env(name, default=None):
    return os.environ.get(name, default)
