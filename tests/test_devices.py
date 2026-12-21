import json
import os
import socket
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
from modules.services import household


LAMP = 'light.porch'
GROUP = 'light.front'
BAT = 'sensor.remote_battery'
POLICY = {'lights': {LAMP: {'area': 'Porch', 'members': []}, GROUP: {'area': '', 'members': [LAMP]}},
          'batteries': [BAT]}
MEMBERS = {21001: 'trent', 21002: 'jt', 21003: 'jenny', 21005: 'masterbedroom', 21006: 'kitchen', 21007: 'basement'}


class Devices(unittest.TestCase):
    def setUp(self):
        self.assertTrue(hasattr(household, 'devices'))
        from modules.services import bridge
        self.bridge = bridge
        self.lamp = dict(entity_id=LAMP, state='off', attributes={'private': 'hidden'})
        self.group = dict(entity_id=GROUP, state='off', attributes={'entity_id': [LAMP]})
        self.bat = dict(entity_id=BAT, state='19', attributes={'device_class':'battery','unit_of_measurement':'%'})
        self.api = Mock(return_value=self.lamp)

    def call(self, data, uid=21006, write=True):
        return self.bridge.handle(uid, MEMBERS, POLICY, write, data, self.api)

    def test_all_accounts(self):
        for uid in MEMBERS:
            self.assertEqual(self.call({'operation':'state','entity':LAMP}, uid), {'entity':LAMP,'state':'off'})
            self.assertIn(GROUP, self.call({'operation':'list'}, uid)['groups'])
        self.api.assert_called_with('GET','/api/states/'+LAMP,None)

    def test_deny(self):
        for uid in (0, 21004, 23001, 99999):
            with self.assertRaises(PermissionError): self.call({'operation':'list'},uid)
        for data in ({'operation':'list','member':'trent'}, {'operation':'approve'}, {'operation':'on','entity':BAT},
                     {'operation':'state','entity':LAMP,'url':'other'}, {'operation':'on','entity':'lock.door'},
                     {'operation':'off','entity':'light.all'}, {'operation':'state','entity':'../config'}):
            with self.assertRaises(PermissionError): self.call(data)
        with self.assertRaises(PermissionError): self.call({'operation':'on','entity':LAMP},write=False)
        self.api.assert_not_called()

    def test_control_and_readback(self):
        for desired in ('on','off'):
            self.api.reset_mock()
            self.api.side_effect = [self.lamp, None, dict(self.lamp,state=desired)]
            self.assertTrue(self.call({'operation':desired,'entity':LAMP})['verified'])
            self.assertEqual(self.api.call_args_list[1].args, ('POST','/api/services/light/turn_'+desired,{'entity_id':LAMP}))
            self.assertEqual(self.api.call_count,3)
        self.api.side_effect = [self.lamp, None, self.lamp]
        self.assertFalse(self.call({'operation':'on','entity':LAMP})['verified'])

    def test_changed_group(self):
        self.api.return_value = [self.group, dict(self.lamp,attributes={'entity_id':['light.another']})]
        with self.assertRaises(PermissionError): self.call({'operation':'on','entity':GROUP})
        self.assertEqual(self.api.call_count,1)

    def test_group(self):
        self.api.side_effect = [[self.group,self.lamp],None,[self.group,self.lamp]]
        self.assertTrue(self.call({'operation':'off','entity':GROUP})['verified'])
        self.assertEqual(self.api.call_args_list[1].args[2], {'entity_id':GROUP})

    def test_filtered_batteries(self):
        self.api.return_value = [self.bat,dict(self.bat,entity_id='sensor.phone'),self.lamp]
        self.assertEqual(self.call({'operation':'batteries'}),{'percent':{BAT:19}})
        self.api.return_value = [dict(self.bat,state='private')]
        self.assertEqual(self.call({'operation':'batteries'}),{'percent':{BAT:None}})

    def test_transport(self):
        with patch('http.client.HTTPSConnection') as factory:
            reply=factory.return_value.getresponse.return_value
            reply.status=302
            with self.assertRaises(ValueError): self.bridge.request('fixture',None,'GET','/api/states/'+LAMP,None)
            self.assertEqual(factory.call_count,1)
            self.assertEqual(factory.call_args.args[0],'ha.home.arpa')
            self.assertTrue(factory.return_value.close.called)

    def test_wire(self):
        with tempfile.TemporaryDirectory() as tmp, socket.socket(socket.AF_UNIX) as server:
            path=tmp+'/ha.sock'
            server.bind(path)
            server.listen()
            server.settimeout(2)
            def one():
                peer,_=server.accept()
                with peer: self.bridge.serve(peer,{os.getuid():'basement'},POLICY,False,self.api)
            for fail in (False,True):
                if fail: self.api.side_effect=RuntimeError('private')
                worker=threading.Thread(target=one)
                worker.start()
                result=household.devices({'operation':'state','entity':LAMP},path)
                worker.join(3)
                self.assertNotIn('private',str(result))
                if fail: self.assertIn('error',result)
                else: self.assertEqual(result,{'entity':LAMP,'state':'off'})
