#!/usr/bin/env python3
"""Kuerle Docker switch with read-only default, exact config preservation and rollback."""
import argparse
import copy
import http.client
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import time
import urllib.parse

ALLOWED = {
    'qc-ai-qc-server-1', 'qc-ai-qc-batch-worker-1', 'qc-ai-etl-1',
    'qc-ai-qc-web-1', 'qc-ai-platform-server-1', 'qc-ai-postgres-1', 'qc-ai-redis-1',
}
TARGETABLE = {'qc-ai-qc-server-1', 'qc-ai-qc-batch-worker-1', 'qc-ai-etl-1', 'qc-ai-qc-web-1'}


def load_plan(path):
    path = Path(path)
    if path.is_symlink():
        raise ValueError('Plan symlinks are not allowed')
    plan = json.loads(path.read_text())
    if not isinstance(plan, dict):
        raise ValueError('Plan must be an object')
    release = plan.get('releaseId')
    if not isinstance(release, str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,64}', release):
        raise ValueError('Invalid releaseId')
    root = Path(plan.get('operationsRoot', ''))
    if not root.is_absolute() or '..' in root.parts:
        raise ValueError('operationsRoot must be absolute and normalized')
    targets = plan.get('targets')
    if not isinstance(targets, dict) or not targets or set(targets) - TARGETABLE:
        raise ValueError('Invalid target services')
    for name, target in targets.items():
        if not isinstance(target, dict) or not target.get('beforeImageTag') or not target.get('image'):
            raise ValueError('Incomplete target: ' + name)
    protected = plan.get('protected', [])
    if not isinstance(protected, list) or set(protected) - ALLOWED or set(protected) & set(targets):
        raise ValueError('Invalid protected services')
    web = plan.get('web', 'qc-ai-qc-web-1')
    if web is not None and (web not in ALLOWED or web in targets):
        raise ValueError('Web must be a separate protected service or a target')
    if plan.get('sourceCommit') is not None and not re.fullmatch(r'[0-9a-f]{40}', plan['sourceCommit']):
        raise ValueError('sourceCommit must be a full commit')
    if plan.get('dockerDaemonId') is not None and not isinstance(plan['dockerDaemonId'], str):
        raise ValueError('Invalid dockerDaemonId')
    if type(plan.get('restartWebForDns', True)) is not bool:
        raise ValueError('restartWebForDns must be boolean')
    return plan


class Docker:
    def __init__(self, daemon_id=None):
        assert self.request('GET', '/_ping').decode() == 'OK'
        if daemon_id is not None:
            assert self.request('GET', '/info')['ID'] == daemon_id, 'Docker daemon changed'

    def request(self, method, path, body=None):
        class Connection(http.client.HTTPConnection):
            def connect(self):
                self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                self.sock.settimeout(60)
                self.sock.connect('/var/run/docker.sock')
        connection = Connection('localhost', timeout=60)
        encoded = None if body is None else json.dumps(body).encode()
        connection.request(method, '/v1.41' + path, body=encoded,
            headers={'Content-Type': 'application/json'} if encoded is not None else {})
        response = connection.getresponse()
        data = response.read()
        connection.close()
        if response.status not in (200, 201, 204, 304):
            message = data[:500].decode(errors='replace')
            raise RuntimeError(f'Docker API {method} {path}: {response.status}: {message}')
        return json.loads(data) if data and data[:1] in (b'{', b'[') else data

    def inspect(self, name):
        return self.request('GET', '/containers/' + urllib.parse.quote(name, safe='') + '/json')

    def missing(self, name):
        try:
            self.inspect(name)
            return False
        except RuntimeError as error:
            if '404' in str(error):
                return True
            raise

    def image(self, tag):
        return self.request('GET', '/images/' + urllib.parse.quote(tag, safe='') + '/json')['Id']

    def stop(self, identity):
        self.request('POST', f'/containers/{identity}/stop?t=30')

    def rename(self, identity, name):
        self.request('POST', f'/containers/{identity}/rename?name=' + urllib.parse.quote(name))

    def start(self, identity):
        self.request('POST', f'/containers/{identity}/start')

    def disconnect(self, network, identity):
        self.request('POST', f'/networks/{network}/disconnect', {'Container': identity, 'Force': True})

    def connect(self, network, identity, endpoint):
        allowed = {key: endpoint.get(key) for key in ('IPAMConfig', 'Links', 'Aliases', 'MacAddress', 'DriverOpts') if endpoint.get(key) is not None}
        self.request('POST', f'/networks/{network}/connect', {'Container': identity, 'EndpointConfig': allowed})

    def create(self, name, before, image):
        config = copy.deepcopy(before['Config'])
        config['Image'] = image
        networks = {}
        for network, endpoint in before['NetworkSettings']['Networks'].items():
            networks[network] = {key: endpoint.get(key) for key in ('IPAMConfig', 'Links', 'Aliases', 'MacAddress', 'DriverOpts') if endpoint.get(key) is not None}
        result = self.request('POST', '/containers/create?name=' + urllib.parse.quote(name), {
            **config, 'HostConfig': before['HostConfig'], 'NetworkingConfig': {'EndpointsConfig': networks},
        })
        return result['Id']


def healthy(docker, name, timeout=150):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        state = docker.inspect(name)['State']
        if state.get('Running') and state.get('Health', {}).get('Status') == 'healthy':
            return
        if state.get('Status') in ('exited', 'dead'):
            raise RuntimeError(name + ' exited during health check')
        time.sleep(2)
    raise RuntimeError(name + ' did not become healthy')


def compare(before, after, image):
    assert after['Image'] == image
    assert after['Config']['Env'] == before['Config']['Env']
    assert after['HostConfig'] == before['HostConfig']
    for key in ('Entrypoint', 'Cmd', 'WorkingDir', 'User', 'ExposedPorts', 'Volumes', 'StopSignal'):
        assert after['Config'].get(key) == before['Config'].get(key), key
    mounts = lambda row: sorted(row['Mounts'], key=lambda item: item['Destination'])
    assert mounts(after) == mounts(before)
    assert after['NetworkSettings']['Networks'].keys() == before['NetworkSettings']['Networks'].keys()
    for network in before['NetworkSettings']['Networks']:
        old = before['NetworkSettings']['Networks'][network]
        new = after['NetworkSettings']['Networks'][network]
        assert new['NetworkID'] == old['NetworkID']
        assert new['IPAMConfig'] == old['IPAMConfig']
        assert sorted(new['Aliases']) == sorted([*old['Aliases'], after['Id'][:12]]), (old['Aliases'], new['Aliases'])


def gate(database):
    result = subprocess.check_output(['docker', 'exec', 'qc-ai-postgres-1', 'psql', '-U', 'postgres', '-d', database,
        '-At', '-F', '|', '-c', "SELECT (SELECT count(*) FROM medqc.qc_batch_job WHERE status IN ('queued','running','pausing','cancelling')),(SELECT count(*) FROM medqc.qc_batch_item WHERE status='running');"], text=True).strip()
    assert result == '0|0', 'Batch gate is not idle: ' + result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    plan = load_plan(args.plan)
    release = plan['releaseId']
    targets = plan['targets']
    protected = plan['protected']
    web = plan.get('web', 'qc-ai-qc-web-1')
    root = Path(plan['operationsRoot']) / release
    docker = Docker(plan.get('dockerDaemonId'))
    watched = [*targets, *protected, *([web] if web else [])]
    before = {name: docker.inspect(name) for name in watched}
    images = {}
    for name, target in targets.items():
        assert before[name]['Image'] == docker.image(target['beforeImageTag']), name + ' baseline changed'
        assert before[name]['State'].get('Health', {}).get('Status') == 'healthy'
        images[name] = docker.image(target['image'])
        assert images[name] != before[name]['Image'], name + ' candidate is the current image'
        assert docker.missing(name + '.rollback-' + release), 'Rollback name already exists'
    for name in [*protected, *([web] if web else [])]:
        assert before[name]['State']['Running'], name + ' is not running'
    gate(plan.get('database', 'medqc'))
    if not args.execute:
        print(json.dumps({'status': 'dry_run', 'releaseId': release,
            'targets': sorted(targets), 'protected': protected, 'batchGate': '0|0'}))
        return
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    (root / 'before-inspect.json').write_text(json.dumps(before, ensure_ascii=False))
    os.chmod(root / 'before-inspect.json', 0o600)
    journal = {'release': release, 'targets': {name: {'oldId': before[name]['Id'],
        'backup': name + '.rollback-' + release, 'image': images[name], 'newId': None} for name in targets}, 'stage': 'prepared'}
    (root / 'switch-journal.json').write_text(json.dumps(journal, indent=2))
    os.chmod(root / 'switch-journal.json', 0o600)
    web_restarted = False
    try:
        for name in targets:
            docker.stop(before[name]['Id'])
            docker.rename(before[name]['Id'], name + '.rollback-' + release)
            journal['targets'][name]['renamed'] = True
            (root / 'switch-journal.json').write_text(json.dumps(journal, indent=2))
        for name in targets:
            identity = docker.create(name, before[name], images[name])
            journal['targets'][name]['newId'] = identity
            (root / 'switch-journal.json').write_text(json.dumps(journal, indent=2))
            docker.start(identity)
            journal['targets'][name]['started'] = True
        for name in targets:
            healthy(docker, name)
            compare(before[name], docker.inspect(name), images[name])
        if web and web not in targets and plan.get('restartWebForDns', True):
            docker.request('POST', '/containers/' + before[web]['Id'] + '/restart?t=30')
            web_restarted = True
            healthy(docker, web)
            current = docker.inspect(web)
            assert current['Id'] == before[web]['Id'] and current['Config'] == before[web]['Config'] and current['HostConfig'] == before[web]['HostConfig']
        for name in protected:
            current = docker.inspect(name)
            assert current['Id'] == before[name]['Id'] and current['Image'] == before[name]['Image'] and current['State']['StartedAt'] == before[name]['State']['StartedAt']
        gate(plan.get('database', 'medqc'))
        journal['stage'] = 'succeeded'
        (root / 'switch-journal.json').write_text(json.dumps(journal, indent=2))
        print(json.dumps({'release': release, 'status': 'healthy',
            'images': {name: images[name][:19] for name in images},
            'rollbackContainers': [row['backup'] for row in journal['targets'].values()],
            'webRestartedForDns': web_restarted, 'protectedUnchanged': protected, 'batchGate': '0|0'}))
    except Exception as error:
        journal['stage'] = 'rolling_back'
        journal['error'] = str(error)
        (root / 'switch-journal.json').write_text(json.dumps(journal, indent=2))
        for name, row in journal['targets'].items():
            if row.get('newId'):
                try:
                    docker.stop(row['newId'])
                    docker.rename(row['newId'], name + '.failed-' + release)
                except Exception:
                    pass
        for name, row in reversed(list(journal['targets'].items())):
            if not row.get('renamed'):
                continue
            old = before[name]
            for network, endpoint in old['NetworkSettings']['Networks'].items():
                try:
                    docker.disconnect(network, old['Id'])
                except Exception:
                    pass
            docker.rename(old['Id'], name)
            for network, endpoint in old['NetworkSettings']['Networks'].items():
                docker.connect(network, old['Id'], endpoint)
            docker.start(old['Id'])
            healthy(docker, name)
        if web_restarted:
            docker.request('POST', '/containers/' + before[web]['Id'] + '/restart?t=30')
            healthy(docker, web)
        journal['stage'] = 'rolled_back'
        (root / 'switch-journal.json').write_text(json.dumps(journal, indent=2))
        raise


if __name__ == '__main__':
    main()
