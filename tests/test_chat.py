import asyncio
import types
import unittest

from dashboard import g2 as bridge


class FakeRpcClient:
    def __init__(self, handlers, frames=()):
        self.handlers = handlers
        self.calls = []
        self.events = asyncio.Queue()
        for frame in frames:
            self.events.put_nowait(frame)

    async def rpc(self, method, **params):
        self.calls.append((method, params))
        handler = self.handlers[method]
        return handler(params) if callable(handler) else handler


def make_protocol_handlers(profile='sample', instance='inst-a', epoch=7,
                           root_id='root-1', leaf_id='leaf-2', source='gui',
                           last_seq=10, gen=3, replay='rp-1', admission='adm-1',
                           seq=42, text='최종 답변'):
    ref = {'profile_id': profile, 'session_id': leaf_id}
    return {
        'runtime.describe': {
            'instance_id': instance,
            'profile_id': profile,
            'authority_epoch': epoch,
        },
        'session.list': {
            'sessions': [{
                'id': root_id,
                'session_id': leaf_id,
                'resolved_id': leaf_id,
                'root_title': 'Bot Chat',
                'source': source,
            }],
        },
        'session.resume': {
            'session_id': leaf_id,
            'stored_session_id': leaf_id,
            'authority_epoch': epoch,
            'subscription_id': 'sub-1',
            'replay_epoch': replay,
            'last_sequence': last_seq,
            'execution_generation': gen,
            'prompts': [],
            'open_requests': [],
            'pending_connection': None,
            'queue_held': False,
            'pending': [],
            'running': False,
        },
        'prompt.submit': {
            'admission_id': admission,
            'ref': ref,
            'authority_epoch': epoch,
            'status': 'started',
            'sequence': seq,
        },
        'prompt.receipt': {
            'ref': ref,
            'admission_id': admission,
            'sequence': seq,
            'authority_epoch': epoch,
            'execution_generation': gen + 1,
            'status': 'terminal',
            'outcome': 'completed',
            'result': {
                'final_response': text,
                'completed': True,
                'failed': False,
                'partial': False,
                'interrupted': False,
                'error': None,
            },
        },
    }


def complete_frame(sid='leaf-2', admission='adm-1', epoch=7, replay='rp-1',
                   seq=11, gen=4, text='최종 답변', **payload_extra):
    payload = {
        'admission_id': admission,
        'status': 'complete',
        'outcome': 'completed',
        'text': text,
        **payload_extra,
    }
    return {
        'method': 'event',
        'params': {
            'type': 'message.complete',
            'session_id': sid,
            'admission_id': admission,
            'authority_epoch': epoch,
            'replay_epoch': replay,
            'seq': seq,
            'execution_generation': gen,
            'payload': payload,
        },
    }


class BotChatTest(unittest.TestCase):
    def test_bot_chat_turn_compacted_session_ignores_other_events_and_verifies_receipt(self):
        endpoint = types.SimpleNamespace(profile_id='sample', instance_id='inst-a')
        handlers = make_protocol_handlers(root_id='root-1', leaf_id='leaf-2', source='gui', text='압축 답변')
        noise_and_ok = [
            {'method': 'ping', 'params': {}},
            complete_frame(sid='other-sid', text='타 세션'),
            complete_frame(admission='other-adm', text='타 요청'),
            complete_frame(epoch=99, text='타 에폭'),
            complete_frame(replay='other-rp', text='타 리플레이'),
            complete_frame(seq=10, text='과거 시퀀스'),
            {'method': 'event', 'params': {
                'type': 'message.delta', 'session_id': 'leaf-2', 'admission_id': 'adm-1',
                'authority_epoch': 7, 'replay_epoch': 'rp-1', 'seq': 11, 'payload': {'text': '중간'},
            }},
            complete_frame(seq=12, gen=4, text='압축 답변'),
        ]
        client = FakeRpcClient(handlers, noise_and_ok)
        out = asyncio.run(bridge.bot_chat_turn(client, endpoint, '오늘 할 일?'))
        self.assertEqual(out, '압축 답변')
        self.assertEqual([m for m, _ in client.calls], [
            'runtime.describe', 'session.list', 'session.resume', 'prompt.submit', 'prompt.receipt',
        ])
        self.assertEqual(client.calls[1][1], {'title': 'Bot Chat', 'include_hidden': True})
        self.assertEqual(client.calls[2][1], {'session_id': 'leaf-2', 'omit_messages': True})
        submit_params = client.calls[3][1]
        self.assertEqual(submit_params['session_id'], 'leaf-2')
        self.assertEqual(submit_params['text'], '오늘 할 일?')
        self.assertTrue(isinstance(submit_params['input_id'], str) and submit_params['input_id'])
        self.assertEqual(client.calls[4][1], {
            'session_id': 'leaf-2', 'admission_id': 'adm-1', 'include_result': True,
        })

        # Uncompacted local session (id == session_id == resolved_id) also works.
        local_handlers = make_protocol_handlers(root_id='sess-1', leaf_id='sess-1', source='local', text='일반 답변')
        local_client = FakeRpcClient(local_handlers, [complete_frame(sid='sess-1', text='일반 답변')])
        self.assertEqual(asyncio.run(bridge.bot_chat_turn(local_client, endpoint, '안녕')), '일반 답변')

    def test_bot_chat_turn_rejects_mismatch_pending_and_bad_receipt_without_create_or_retry(self):
        endpoint = types.SimpleNamespace(profile_id='sample', instance_id='inst-a')

        def case(mutate, frames=None, expected_submits=0):
            handlers = make_protocol_handlers()
            mutate(handlers)
            client = FakeRpcClient(handlers, [complete_frame()] if frames is None else frames)
            with self.assertRaises(RuntimeError):
                asyncio.run(bridge.bot_chat_turn(client, endpoint, '질문'))
            methods = [m for m, _ in client.calls]
            self.assertNotIn('session.create', methods)
            self.assertEqual(methods.count('prompt.submit'), expected_submits)

        pre_submit_mutations = [
            ('profile-mismatch', lambda h: h['runtime.describe'].update(profile_id='other')),
            ('instance-mismatch', lambda h: h['runtime.describe'].update(instance_id='other')),
            ('bad-epoch-zero', lambda h: h['runtime.describe'].update(authority_epoch=0)),
            ('bad-epoch-bool', lambda h: h['runtime.describe'].update(authority_epoch=True)),
            ('missing-session', lambda h: h['session.list'].update(sessions=[])),
            ('duplicate-sessions', lambda h: h['session.list'].update(sessions=h['session.list']['sessions'] * 2)),
            ('resolved-mismatch', lambda h: h['session.list']['sessions'][0].update(resolved_id='other')),
            ('wrong-root-title', lambda h: h['session.list']['sessions'][0].update(root_title='General')),
            ('wrong-source', lambda h: h['session.list']['sessions'][0].update(source='api')),
            ('resume-stored-mismatch', lambda h: h['session.resume'].update(stored_session_id='other')),
            ('resume-epoch-mismatch', lambda h: h['session.resume'].update(authority_epoch=9)),
            ('resume-prompts-pending', lambda h: h['session.resume'].update(prompts=[{'id': 'p1'}])),
            ('resume-open-requests', lambda h: h['session.resume'].update(open_requests=[{'id': 'r1'}])),
            ('resume-pending-conn', lambda h: h['session.resume'].update(pending_connection={'id': 'c1'})),
            ('resume-queue-held', lambda h: h['session.resume'].update(queue_held=True)),
            ('resume-pending-items', lambda h: h['session.resume'].update(pending=['x'])),
            ('resume-running', lambda h: h['session.resume'].update(running=True)),
        ]
        for label, mutate in pre_submit_mutations:
            with self.subTest(pre=label):
                case(mutate, expected_submits=0)

        post_submit_cases = [
            ('ack-bad-ref', lambda h: h['prompt.submit'].update(ref={'profile_id': 'other', 'session_id': 'leaf-2'}), None),
            ('ack-bad-status', lambda h: h['prompt.submit'].update(status='rejected'), None),
            ('replay-gap', lambda h: None, [{'method': 'event', 'params': {'type': 'session.replay_gap', 'session_id': 'leaf-2'}}]),
            ('approval-req', lambda h: None, [{'method': 'event', 'params': {
                'type': 'approval.request', 'session_id': 'leaf-2', 'admission_id': 'adm-1',
                'authority_epoch': 7, 'replay_epoch': 'rp-1', 'seq': 11,
            }}]),
            ('clarify-req', lambda h: None, [{'method': 'event', 'params': {
                'type': 'clarify.request', 'session_id': 'leaf-2', 'admission_id': 'adm-1',
                'authority_epoch': 7, 'replay_epoch': 'rp-1', 'seq': 11,
            }}]),
            ('complete-unsaved', lambda h: None, [complete_frame(unsaved=True)]),
            ('complete-stale-gen', lambda h: None, [complete_frame(gen=3)]),
            ('receipt-text-mismatch', lambda h: h['prompt.receipt']['result'].update(final_response='다른 답'), None),
            ('receipt-failed', lambda h: h['prompt.receipt']['result'].update(failed=True), None),
            ('receipt-partial', lambda h: h['prompt.receipt']['result'].update(partial=True), None),
            ('receipt-interrupted', lambda h: h['prompt.receipt']['result'].update(interrupted=True), None),
            ('receipt-error', lambda h: h['prompt.receipt']['result'].update(error='err'), None),
            ('receipt-not-completed', lambda h: h['prompt.receipt']['result'].update(completed=False), None),
            ('receipt-seq-mismatch', lambda h: h['prompt.receipt'].update(sequence=999), None),
            ('receipt-gen-mismatch', lambda h: h['prompt.receipt'].update(execution_generation=99), None),
            ('receipt-ref-mismatch', lambda h: h['prompt.receipt'].update(ref={'profile_id': 'other', 'session_id': 'leaf-2'}), None),
            ('receipt-non-terminal', lambda h: h['prompt.receipt'].update(status='running'), None),
        ]
        for label, mutate, frames in post_submit_cases:
            with self.subTest(post=label):
                case(mutate, frames=frames, expected_submits=1)
