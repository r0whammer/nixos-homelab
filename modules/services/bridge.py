"""One connection per worker. Identity and targets never come from chat metadata."""
import http.client
import json
import os
from pathlib import Path
import re
import socket
import ssl
import struct


def light(record, entity):
    if record['entity_id'] != entity or record['state'] not in ('on', 'off', 'unavailable', 'unknown'):
        raise ValueError
    return {'entity': entity, 'state': record['state']}


def inspect_lights(api, lights, entity):
    if lights[entity]['members']:
        rows = {r['entity_id']: r for r in api('GET', '/api/states', None) if r['entity_id'] in lights}
    else:
        rows = {entity: api('GET', '/api/states/' + entity, None)}
    seen = {}
    todo = [entity]
    while todo:
        key = todo.pop()
        if key in seen:
            continue
        if key not in lights or key not in rows:
            raise PermissionError
        row = rows[key]
        members = sorted(row['attributes'].get('entity_id', []))
        if members != lights[key]['members']:
            raise PermissionError
        seen[key] = light(row, key)['state']
        todo.extend(members)
    return seen


def percent(row):
    attrs = row['attributes']
    if attrs.get('device_class') == 'battery' and attrs.get('unit_of_measurement') == '%':
        if re.fullmatch(r'[0-9]{1,3}(?:\.[0-9]+)?', row['state']):
            value = float(row['state'])
            if 0 <= value <= 100:
                return value
    return None


def handle(uid, members, policy, write, data, api):
    if uid not in members or not isinstance(data, dict):
        raise PermissionError
    lights = policy['lights']
    if data == {'operation': 'list'}:
        return {'lights': {k: v['area'] for k, v in lights.items()},
                'groups': [k for k, v in lights.items() if v['members']], 'controls': write}
    if data == {'operation': 'batteries'}:
        values = dict.fromkeys(policy['batteries'])
        for row in api('GET', '/api/states', None):
            if row['entity_id'] in values:
                values[row['entity_id']] = percent(row)
        return {'percent': values}
    if set(data) != {'operation', 'entity'}:
        raise PermissionError
    entity, op = data['entity'], data['operation']
    if (not isinstance(entity, str) or not re.fullmatch(r'light\.[a-z0-9_]+', entity)
            or entity in ('light.all', 'light.none') or entity not in lights):
        raise PermissionError
    if op == 'state':
        return light(api('GET', '/api/states/' + entity, None), entity)
    if not write or op not in ('on', 'off'):
        raise PermissionError
    before = inspect_lights(api, lights, entity)
    if before[entity] not in ('on', 'off'):
        raise PermissionError
    api('POST', '/api/services/light/turn_' + op, {'entity_id': entity})
    try:
        after = inspect_lights(api, lights, entity)
    except Exception:
        return {'entity': entity, 'accepted': True, 'verified': False}
    return {'entity': entity, 'state': after[entity], 'accepted': True,
            'verified': all(value == op for value in after.values())}


def serve(peer, members, policy, write, api):
    peer.settimeout(3)
    _, uid, _ = struct.unpack('3i', peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    try:
        with peer.makefile('rb') as inp:
            line = inp.readline(1025)
        if len(line) > 1024 or not line.endswith(b'\n'):
            raise PermissionError
        result = handle(uid, members, policy, write, json.loads(line), api)
    except PermissionError:
        result = {'error': 'Denied by device policy or changed group. Check target.'}
    except Exception:
        result = {'error': 'Unconfirmed. Read state before retrying.'}
    peer.sendall(json.dumps(result).encode() + b'\n')


def request(token, context, method, path, body):
    conn = http.client.HTTPSConnection('ha.home.arpa', context=context, timeout=4)
    # Pin transport to local Caddy, retaining TLS hostname verification and SNI.
    conn._create_connection = lambda *args, **kwargs: socket.create_connection(('127.0.0.1', 443), timeout=4)
    try:
        headers = {'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'}
        conn.request(method, path, None if body is None else json.dumps(body), headers)
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError
        if method == 'GET':
            limit = 8388608 if path == '/api/states' else 65536
            raw = response.read(limit + 1)
            if len(raw) > limit:
                raise ValueError
            return json.loads(raw)
    finally:
        conn.close()


def main():
    directory = Path(os.environ['CREDENTIALS_DIRECTORY'])
    members = {int(uid): name for uid, name in json.loads(os.environ['MEMBERS']).items()}
    policy = json.loads((directory / 'devices').read_text())
    token = (directory / 'ha-access').read_text().strip()
    tls = ssl.create_default_context(cafile=str(directory / 'ca.crt'))

    def api(method, path, body):
        return request(token, tls, method, path, body)

    with socket.socket(fileno=0) as peer:
        serve(peer, members, policy, policy.get('controls') is True, api)


if __name__ == '__main__':
    main()
