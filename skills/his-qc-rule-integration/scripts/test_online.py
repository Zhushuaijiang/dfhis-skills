import copy
from decimal import Decimal
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import online_transport as transport
import online

SCOPE = {'hospital_id':'synthetic-hospital', 'source_instance_id':'synthetic-source',
    'source_generation':1, 'adapter_code':'dfhis-native-rules', 'adapter_version':'1'}


class FakeClient:
    def __init__(self):
        self.posts = []
        self.lookup = []
        self.drop = False

    def call(self, method, path, **kwargs):
        if method == 'GET':
            if not self.lookup:
                raise transport.OnlineError('OPERATION_NOT_FOUND')
            return {'request_id':'same-request', 'operations':copy.deepcopy(self.lookup)}
        self.posts.append((method, path, kwargs))
        body = json.loads(kwargs['body_json'])
        value = {'operation_id':'a'*32, 'request_id':body['request_id'], 'action':'capture', 'scope':SCOPE,
            'intent':{'expected_binding_epoch':1, 'requested_types':[{'scene':1,'quality_type':'Q'}]},
            'status':'succeeded', 'generation':1, 'lease_expires_at':None,
            'result':{'snapshot_id':'b'*32}, 'error_code':None}
        self.lookup = [value]
        if self.drop:
            raise transport.OnlineError('HTTP_OUTCOME_UNKNOWN', uncertain=True)
        return value


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.output = Path(self.temp.name)
        self.state = {'hospital_id':SCOPE['hospital_id'], 'operations':{}}
        self.client = FakeClient()
        self.before = []
        self.body = {'request_id':'same-request', 'expected_scope':SCOPE,
            'expected_binding_epoch':1, 'requested_types':[{'scene':1,'quality_type':'Q'}]}
        self.intent = {k:v for k,v in self.body.items() if k not in ('request_id','expected_scope')}

    def journal(self):
        return transport.Journal(self.output, self.state, self.client,
            lambda:transport.save(self.output/'state.json', self.state),
            lambda *args:self.before.append(args), wait_seconds=0)

    def invoke(self):
        return self.journal().invoke('capture', 'POST', '/captures', self.body, self.intent,
            action='capture', scope=SCOPE)

    def test_lost_ack_recovers_exact_operation_without_second_post(self):
        self.client.drop = True
        with self.assertRaisesRegex(transport.OnlineError, 'HTTP_OUTCOME_UNKNOWN'):
            self.invoke()
        self.assertEqual(self.state['operations']['capture']['status'], 'outcome_unknown')
        original = copy.deepcopy(self.client.posts)
        wrong = {**self.client.lookup[0], 'action':'draft'}
        self.client.lookup.insert(0, wrong)
        self.state = transport.load(self.output/'state.json')  # Simulate restart.
        self.assertEqual(self.invoke()['status'], 'succeeded')
        self.assertEqual(self.client.posts, original)
        self.assertEqual(len(self.before), 1)

    def test_changed_body_rejected_before_network(self):
        self.invoke()
        self.body['expected_binding_epoch'] = 2
        with self.assertRaisesRegex(transport.OnlineError, 'CHECKPOINT_INTENT_CHANGED'):
            self.invoke()
        self.assertEqual(len(self.client.posts), 1)

    def test_wrong_intent_and_duplicate_receipts_are_not_adopted(self):
        self.client.drop = True
        with self.assertRaises(transport.OnlineError):
            self.invoke()
        original = copy.deepcopy(self.client.lookup)
        self.client.lookup[0]['intent']['expected_binding_epoch'] = 2
        with self.assertRaisesRegex(transport.OnlineError, 'OPERATION_INTENT_MISMATCH'):
            self.invoke()
        self.client.lookup = original + copy.deepcopy(original)
        with self.assertRaisesRegex(transport.OnlineError, 'OPERATION_LOOKUP_AMBIGUOUS'):
            self.invoke()
        self.assertEqual(len(self.client.posts), 1)

    def test_queued_operation_resumes_only_original_id_and_bytes(self):
        self.client.drop = True
        with self.assertRaises(transport.OnlineError):
            self.invoke()
        self.client.lookup[0]['status'] = 'queued'
        self.client.drop = False
        self.invoke()
        self.assertEqual(len(self.client.posts), 2)
        self.assertEqual(self.client.posts[0], self.client.posts[1])

    def test_http_200_refusal_is_not_success(self):
        self.client.drop = True
        with self.assertRaises(transport.OnlineError):
            self.invoke()
        self.client.lookup[0].update(status='refused', error_code='SOURCE_CONFIGURATION_CHANGED')
        with self.assertRaisesRegex(transport.OnlineError, 'SOURCE_CONFIGURATION_CHANGED'):
            self.invoke()
        self.assertEqual(len(self.client.posts), 1)

    def test_scope_guard_precedes_mutation(self):
        journal = self.journal()
        def denied(*_):
            raise transport.OnlineError('SOURCE_BINDING_CHANGED')
        journal.before_write = denied
        with self.assertRaisesRegex(transport.OnlineError, 'SOURCE_BINDING_CHANGED'):
            journal.invoke('capture','POST','/captures',self.body,self.intent,action='capture',scope=SCOPE)
        self.assertEqual(self.client.posts, [])
        self.assertEqual(transport.load(self.output/'operations/capture.json')['status'], 'prepared')

    def test_explicit_http_refusal_is_not_unknown_or_retried(self):
        original = self.client.call
        def refused(method, path, **kwargs):
            if method != 'GET':
                self.client.posts.append((method,path,kwargs))
                raise transport.OnlineError('REQUEST_INVALID')
            return original(method,path,**kwargs)
        self.client.call = refused
        for _ in range(2):
            with self.assertRaisesRegex(transport.OnlineError, 'REQUEST_INVALID'):
                self.invoke()
        self.assertEqual(len(self.client.posts), 1)
        self.assertEqual(self.state['operations']['capture']['status'], 'rejected')

    def test_invalid_success_receipt_stays_unknown_until_original_lookup(self):
        original = self.client.call
        def wrong_scope(method,path,**kwargs):
            value = original(method,path,**kwargs)
            return {**value, 'scope': {**SCOPE,'source_generation':999}} if method != 'GET' else value
        self.client.call = wrong_scope
        with self.assertRaises(transport.OnlineError) as caught:
            self.invoke()
        self.assertTrue(caught.exception.uncertain)
        self.assertEqual(self.state['operations']['capture']['status'], 'outcome_unknown')
        self.assertEqual(self.invoke()['status'], 'succeeded')
        self.assertEqual(len(self.client.posts),1)


class JsonAndTransportTests(unittest.TestCase):
    def test_bounded_exact_numbers_and_type_identity(self):
        raw = b'{"a":0.10,"b":0,"c":null,"d":false}'
        value = transport.decode(raw)
        self.assertEqual(value['a'], Decimal('0.10'))
        self.assertIn('0.10', transport.encode(value))
        self.assertNotEqual(transport.digest(1), transport.digest(Decimal('1.0')))
        self.assertNotEqual(transport.digest(False), transport.digest(0))
        for raw in (b'{"a":1,"a":2}', b'NaN', b'1e100000000', b'"\\ud800"', b'['*100+b'0'+b']'*100):
            with self.assertRaises(transport.OnlineError):
                transport.decode(raw)

    def test_credentials_are_env_references_and_urls_are_closed(self):
        for root in ('http://user:secret@host', 'http://@host', 'http://host?key=secret',
                'http://host/#fragment', 'http://host:999999', 'http://host/\npath'):
            with self.assertRaises(transport.OnlineError):
                transport.Client(root, {'operator':'env:SYNTHETIC_OPERATOR'})
        with self.assertRaises(transport.OnlineError):
            transport.Client('http://localhost', {'operator':'plain-secret'})
        client = transport.Client('http://localhost', {'operator':'env:SYNTHETIC_MISSING'})
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(transport.OnlineError, 'CREDENTIAL_UNAVAILABLE'):
                client.call('GET','/capabilities')

    def test_redirect_does_not_forward_authorization(self):
        calls = []
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_GET(self):
                calls.append((self.path, self.headers.get('Authorization')))
                self.send_response(302)
                self.send_header('Location', '/must-not-follow')
                self.end_headers()
        server = ThreadingHTTPServer(('127.0.0.1',0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with patch.dict(os.environ, {'SYNTHETIC_OPERATOR':'SYNTHETIC-SECRET'}):
                client = transport.Client('http://127.0.0.1:'+str(server.server_port), {'operator':'env:SYNTHETIC_OPERATOR'})
                with self.assertRaisesRegex(transport.OnlineError, 'HTTP_REDIRECT_REFUSED'):
                    client.call('GET','/capabilities')
            self.assertEqual(calls, [('/capabilities','Bearer SYNTHETIC-SECRET')])
        finally:
            server.shutdown();server.server_close();thread.join(2)

    def test_run_lock_is_released_after_exception(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(RuntimeError, 'synthetic'):
                with transport.exclusive_run(folder):
                    with self.assertRaisesRegex(transport.OnlineError,'ONLINE_RUN_ALREADY_ACTIVE'):
                        with transport.exclusive_run(folder): pass
                    raise RuntimeError('synthetic')
            with transport.exclusive_run(folder): pass

    def test_credentials_cannot_change_between_capability_and_mutation(self):
        captured = []
        class Response:
            status = 200
            def __enter__(self): return self
            def __exit__(self,*_): pass
            def read(self,*_): return b'{}'
        class Opener:
            def open(self,req,**_):
                captured.append(req.get_header('Authorization'))
                return Response()
        with patch.dict(os.environ, {'SYNTHETIC_OPERATOR':'SYNTHETIC-A'}):
            first = transport.Client('http://node.invalid', {'operator':'env:SYNTHETIC_OPERATOR'})
            first.opener = Opener()
            os.environ['SYNTHETIC_OPERATOR'] = 'SYNTHETIC-B'
            first.call('GET','/capabilities')
            first.call('POST','/captures',body_json='{}')
            second = transport.Client('http://node.invalid', {'operator':'env:SYNTHETIC_OPERATOR'})
            second.opener = Opener()
            second.call('GET','/capabilities')
        self.assertEqual(captured,['Bearer SYNTHETIC-A','Bearer SYNTHETIC-A','Bearer SYNTHETIC-B'])

    def test_incomplete_publish_profile_fails_before_any_network(self):
        with tempfile.TemporaryDirectory() as folder:
            profile = {'contract_version':online.PROFILE, 'hospital_id':'synthetic',
                'requested_types':[{'scene':1,'quality_type':'Q'}], 'allowed_actions':['publish'],
                'version_label':'synthetic'}
            path = Path(folder)/'profile.json'
            transport.save(path,profile)
            with self.assertRaisesRegex(transport.OnlineError,'PUBLISH_REQUIRES_READBACK'):
                online.read_profile(path)


if __name__ == '__main__':
    unittest.main()
