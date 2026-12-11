#!/usr/bin/env python3
"""Installed worker-only launcher with one-use, explicitly supersedable observations."""
from copy import deepcopy
import os
from pathlib import Path
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rumbo.core import Engine, RumboError
from rumbo.installed import InstalledProtocol, _verify_checks
from rumbo.protocol import Protocol, prop, serve_protocol_stdio


PRESERVE = 'preserve_approval'
OVERRIDE = 'record_after_verification'
SUPERSEDE = 'supersede_observation_id'
SUPERSEDED = 'STALE_CHECK_OBSERVATION'
VERIFY = 'rumbo_verify_checks'
REPLACE = 'rumbo_replace_check_observation'
RECORD = 'rumbo_run_checks'
PROTECTED = 'APPROVAL_PRESERVED'


def rejection(request_id, code, message):
    return dict(jsonrpc='2.0', id=request_id, result=dict(isError=True,
        content=[dict(type='text', text=code + ': ' + message)],
        structuredContent=dict(code=code, recorded=False, recovery=dict(tool='rumbo_state', arguments={}))))


class _OneUseCheckRecorder:
    """One authorized run_checks call, entered only after the shared protocol validates it."""

    role = 'worker'

    def __init__(self, engine, protected, target, observation_id):
        self.engine = engine
        self.protected = protected
        self.target = target
        self.observation_id = observation_id

    def execute(self, action, arguments):
        if action != 'run_checks':
            raise ValueError('Expected a check recording')
        # The engine may commit before a reply arrives. Never restore a spent observation.
        self.protected[self.target] = None
        return self.engine.execute(action, arguments, check_observation_id=self.observation_id)


class ApprovalProtocol(InstalledProtocol):
    def __init__(self, plugin_data):
        super().__init__(plugin_data)
        # Entries belong to this single bound worker. None means the one-use override was spent.
        self.protected = {}
        self._supersede_observation_id = None

    def _verify_observation(self, arguments):
        return _verify_checks(self.engine, arguments, supersede_observation_id=self._supersede_observation_id)

    def dispatch(self, request):
        if (not isinstance(request, dict) or request.get('jsonrpc') != '2.0'
                or type(request.get('id')) not in (int, str)):
            return super().dispatch(request)
        if request.get('method') == 'tools/list':
            response = super().dispatch(request)
            tools = response.get('result', {}).get('tools', [])
            replacement = None
            for tool in tools:
                properties = tool['inputSchema']['properties']
                if tool['name'] == VERIFY:
                    replacement = deepcopy(tool)
                    replacement.update(
                        name=REPLACE, title='Replace One Protected Check Observation',
                        description='Retire just one earlier protected observation named by the person and obtain a new verification of the same accepted task and exact revisions. Does not record evidence, change acceptance, retire peers, or grant recording authority.',
                        annotations=dict(readOnlyHint=False, destructiveHint=True, openWorldHint=False, idempotentHint=False))
                    schema = replacement['inputSchema']
                    schema['properties'][SUPERSEDE] = prop(
                        'string', 'Prior observation_id explicitly replaced by the person. Not the one-use record_after_verification token.',
                        pattern='^[a-f0-9]{64}-[a-f0-9]{32}$')
                    schema['required'].append(SUPERSEDE)
                    properties[PRESERVE] = prop('boolean', 'Set true when rechecking while retaining current acceptance. Protects this approved task and exact revisions from inadvertent check recording on this connection only. Other tasks can still record.')
                if tool['name'] == RECORD:
                    properties[OVERRIDE] = prop('string', 'One-use override from a protected verification of these exact revisions. Use only when new evidence on this target was explicitly requested. After an uncertain delivery read current state first.')
            if replacement is not None:
                tools.append(replacement)
            return response

        params = request.get('params')
        if (request.get('method') != 'tools/call' or not isinstance(params, dict)
                or set(params) - {'name', 'arguments', '_meta'}):
            return super().dispatch(request)
        name = params.get('name')
        args = params.get('arguments')
        if name not in (VERIFY, REPLACE, RECORD) or not isinstance(args, dict):
            return super().dispatch(request)
        if name == VERIFY and (PRESERVE not in args or SUPERSEDE in args):
            return super().dispatch(request)

        # Validate identity before indexing connection state. Leave ordinary malformed calls
        # to the stock validator, including notifications, missing revisions and unbound calls.
        target = (args.get('task_id'), args.get('contract_revision'), args.get('artifact_revision'))
        if (type(target[0]) is not str or type(target[1]) is not int or type(target[2]) is not int
                or self.alias is None):
            if name == REPLACE:
                if self.alias is None:
                    return rejection(request['id'], 'PROJECT_UNBOUND', 'Connect a registered project first.')
                return rejection(request['id'], 'BAD_INPUT', 'Supply the exact task and both revisions.')
            return super().dispatch(request)

        if name in (VERIFY, REPLACE):
            if name == REPLACE:
                supersede = args.get(SUPERSEDE)
                preserve = True
                if type(supersede) is not str or set(args) != {'task_id', 'contract_revision', 'artifact_revision', SUPERSEDE}:
                    return rejection(request['id'], 'BAD_INPUT',
                                     'Supply the exact task revisions and the explicitly replaced observation ID.')
                clean_args = {key:value for key,value in args.items() if key != SUPERSEDE}
            else:
                preserve, supersede = args[PRESERVE], None
                if type(preserve) is not bool:
                    return rejection(request['id'], 'BAD_INPUT', PRESERVE + ' must be boolean')
                clean_args = {key:value for key,value in args.items() if key != PRESERVE}
            self._supersede_observation_id = supersede
            try:
                response = super().dispatch(dict(request, params=dict(params, name=VERIFY, arguments=clean_args)))
            finally:
                self._supersede_observation_id = None
            result = response.get('result', {})
            if preserve and result.get('isError') is False:
                data = result['structuredContent']
                if data['status'] == 'accepted' or target in self.protected:
                    token = uuid.uuid4().hex
                    observation_id = Engine._check_observation_prefix(data['project_id'], target) + '-' + uuid.uuid4().hex
                    self.protected[target] = (token, observation_id)
                    data['approval_preservation'] = dict(active=True, scope='connection_and_exact_revisions',
                        record_after_verification=token, observation_id=observation_id)
                    if supersede is not None:
                        data['approval_preservation']['retired_observation_id'] = supersede
                    result['content'][0]['text'] += ' Check recording is held for these revisions on this connection.'
                else:
                    data['approval_preservation'] = dict(active=False, reason='No current acceptance to preserve')
            return response

        if target not in self.protected and OVERRIDE not in args:
            return super().dispatch(request)
        try:
            self.engine.verify()
        except RumboError as error:
            return rejection(request['id'], error.code, error.message)
        local = self.protected.get(target)
        if not local or args.get(OVERRIDE) != local[0]:
            return rejection(request['id'], PROTECTED,
                'No new evidence recorded. Use the verification for the handoff and continue other authorized tasks. '
                'If new receipts for these exact revisions were requested, verify with preserve_approval=true '
                'and supply that observation\'s one-use record_after_verification.')
        clean_args = {key:value for key,value in args.items() if key != OVERRIDE}
        # Use the same protocol validation and receipt formatting as ordinary check recording.
        # A transport option rejected before execute() leaves this exact observation available.
        recorder = _OneUseCheckRecorder(self.engine, self.protected, target, local[1])
        response = Protocol(recorder, check_keys=True).dispatch(dict(request, params=dict(params, arguments=clean_args)))
        result = response.get('result', {})
        if result.get('isError') and result['content'][0]['text'].startswith(SUPERSEDED + ':'):
            return rejection(request['id'], SUPERSEDED,
                             'This protected check was explicitly superseded. Read current state; do not retry the old recording.')
        return response


def main():
    plugin_data = os.environ.get('PLUGIN_DATA')
    if not plugin_data:
        print('PLUGIN_DATA must identify the host-provided private plugin data directory. Ask the owner to register initialized project aliases; no legacy project or role environment fallback is supported.', file=sys.stderr)
        return 2
    try:
        serve_protocol_stdio(ApprovalProtocol(plugin_data))
        return 0
    except (RumboError, OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
