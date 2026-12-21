"""The former operator account must not regain a privileged command channel."""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from modules.services import household


class ServerAccess(unittest.TestCase):
    def test_old_settings_cannot_register_an_executor(self):
        ctx = Mock()
        with patch.dict(os.environ, dict(WORK_SOCKET='/unused', SERVER_REQUESTS='1',
                                         HA_ENROLL_HOME='/test'), clear=True):
            household.register(ctx)
        tools = {call.kwargs['name'] for call in ctx.register_tool.call_args_list}
        self.assertNotIn('server_request', tools)
        self.assertIn('ha_enrollment', tools)
        self.assertFalse(hasattr(household, 'host_call'))
        for op in ('execute', 'propose', 'status', 'permissions'):
            with self.assertRaises(ValueError):
                household.ha_enrollment(dict(operation=op))

    def test_native_guard_precedes_workspace_dispatch(self):
        gate = Mock()
        worker = Mock(return_value={'exit_code': 0})
        self.enterContext(patch.dict(sys.modules, {
            'approval.gate': gate,
            'project_space': SimpleNamespace(enter=lambda folder: 'cd general\n', worker=worker),
        }))
        self.enterContext(patch.dict(os.environ, dict(WORK_SOCKET='/unused'), clear=True))
        gate.check_all_command_guards.return_value = {'approved': False, 'message': 'denied'}
        self.assertIsNone(household.workspace({'command': 'pwd'})['exit_code'])
        gate.check_all_command_guards.assert_called_once_with('pwd', 'local')
        gate.check_execute_code_guard.return_value = {'approved': False}
        self.assertIsNone(household.run_python({'source': 'print(1)'})['exit_code'])
        gate.check_execute_code_guard.assert_called_once_with('print(1)', 'local')
        worker.assert_not_called()
        gate.check_all_command_guards.return_value = {'approved': True}
        self.assertEqual(household.workspace({'command': 'pwd'})['exit_code'], 0)
        worker.assert_called_once_with('cd general\npwd', 305)
