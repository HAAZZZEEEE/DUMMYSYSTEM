"""Workspace opt-in, MA file boundaries and the authenticated projection."""
import json
from unittest.mock import patch

from tests.helpers import write_json
from tests.test_web import WebTestBase
from workbench.mindie_inventory import mindie_inventory


def sample(root, size=5):
    registry = root / 'machines.json'
    cache = root / 'probe_cache.json'
    machines, entries = {}, {}
    for n in range(size):
        name = ['lab-01', 'lab-02', 'lab-03'][n] if n < 3 else f'node-{n+1:02d}'
        tags = ['blue', 'pool' if n else 'independent', '950pr' if n else '950dt']
        if n < 3:
            tags.append('long-term-preferred')
        machines[name] = dict(ssh_host=f'192.0.2.{n+1}', ssh_port=22, tags=tags, machine_type='A5',
                              ssh_user='PRIVATE', auth_ref='PRIVATE', identity_file='PRIVATE')
        if n == 2:
            continue
        devices = [dict(phy_id=i, health='Warning' if i == 3 and n == 0 else 'OK', temp_c=50+i,
                        aicore_util_pct=i*8, hbm_used_mb=used*1024, hbm_total_mb=96*1024,
                        busy_exclusive=used>8, vram_free_observed=i != 7, power_w=220+i,
                        processes=[dict(process_name='PRIVATE')])
                   for i, used in enumerate([62, 43, 82, 48, 5, 22, 31, 6])]
        entries[name] = dict(result=dict(alias=name, canonical_host_id=f'alias:{name}:22',
            reachable=n!=3, probed_at='2026-12-28T03:43:00Z', docker_stderr='PRIVATE',
            devices=devices, hardware=dict(npu_count=8, cpu_cores=384, memory_total_mb=1536*1024),
            cann_version='9.2.1', mounts=[dict(path='PRIVATE')]))
    write_json(registry, dict(schema_version='mindie-machines/2', machines=machines))
    write_json(cache, dict(version=2, entries=entries))
    return registry, cache


class MindieTests(WebTestBase):
    def setUp(self):
        super().setUp()
        self.marker = self.ws / 'runtime/servers/mindie.json'
        self.files = sample(self.root)
        files = patch('workbench.mindie_inventory.mindie_files', return_value=self.files)
        self.paths = files.start()
        self.addCleanup(files.stop)

    def enable(self):
        write_json(self.marker, dict(schema_version=1, enabled=True))

    def test_opt_in_and_private_fields(self):
        self.assertIsNone(mindie_inventory(self.ws))
        self.paths.assert_not_called()
        self.enable()
        self.assertEqual(self.client.get('/api/v1/overview').status_code, 401)
        self._session()
        result = self.client.get('/api/v1/overview').get_json()['data']['mindie']
        self.assertNotIn('PRIVATE', json.dumps(result))
        self.assertFalse(result['warning'])
        first, _, unknown, failed, _ = result['machines']
        self.assertEqual(len(first['devices']), 8)
        self.assertEqual(first['devices'][3]['health'], 'Warning')
        self.assertIsNone(first['devices'][7]['used'])
        self.assertIsNone(unknown['reachable'])
        self.assertFalse(failed['reachable'])
        self.assertEqual(failed['devices'], [])

    def test_unavailable_sources_are_isolated(self):
        self.enable()
        reg, cache = self.files
        cache.write_text('bad')
        result = mindie_inventory(self.ws)
        self.assertTrue(result['warning'])
        self.assertEqual(len(result['machines']), 5)
        reg.write_text('{}')
        self.assertTrue(mindie_inventory(self.ws)['warning'])
        reg.unlink()
        self.assertTrue(mindie_inventory(self.ws)['warning'])

    def test_reject_wrong_cache_and_skip_broken_record(self):
        self.enable()
        reg, cache = self.files
        data = json.loads(reg.read_text())
        data['machines']['lab-01']['ssh_port'] = 2222
        data['machines']['lab-02']['last_probed_at'] = '2027-01-05T00:00:00Z'
        data['machines']['bad'] = []
        write_json(reg, data)
        result = mindie_inventory(self.ws)
        self.assertTrue(result['warning'])
        self.assertEqual(len(result['machines']), 5)
        self.assertTrue(all(not row['devices'] for row in result['machines'][:2]))
