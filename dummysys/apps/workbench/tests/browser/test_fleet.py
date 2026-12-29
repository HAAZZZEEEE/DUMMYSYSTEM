"""Authenticated MA dashboard with synthetic machines only."""
from unittest.mock import patch

from playwright.sync_api import expect
from tests.browser.browser_fixture import BrowserCase
from tests.helpers import write_json
from tests.test_mindie import sample


class FleetBrowserTests(BrowserCase):
    def setUp(self):
        super().setUp()
        self.files = sample(self.ws, 36)
        import json
        registry = json.loads(self.files[0].read_text())
        registry['machines']['node-36']['tags'] = ['needs-review']
        registry['machines']['lab-03']['tags'].append('npu-count:8')
        write_json(self.files[0], registry)
        paths = patch('workbench.mindie_inventory.mindie_files', return_value=self.files)
        paths.start()
        self.addCleanup(paths.stop)
        write_json(self.ws / 'runtime/servers/mindie.json', dict(schema_version=1, enabled=True))
        self.page.get_by_role('button', name='回到首页', exact=True).click()
        self.panel = self.page.get_by_role('region', name='服务器档案', exact=True)
        expect(self.panel.locator('.ma-host')).to_have_count(3)

    def test_select_filter_and_refresh(self):
        p = self.panel
        expect(p).not_to_contain_text('PRIVATE')
        expect(p.locator('.ma-device')).to_have_count(8)
        expect(p.locator('.ma-readout')).to_contain_text('Warning')
        p.get_by_role('button', name='AI Core', exact=True).click()
        p.locator('.ma-device').nth(2).click()
        expect(p.locator('.ma-readout')).to_contain_text('AI Core 16%')
        p.get_by_label('全部芯片').select_option('950PR')
        expect(p.locator('.ma-host')).to_have_count(2)
        p.get_by_label('全部分组').select_option('独立')
        p.get_by_role('button', name='查看全部').click()
        expect(p.locator('.ma-host')).to_have_count(35)
        search = p.get_by_label('搜索 MA 机器')
        search.fill('192.0.2.3 ')
        expect(p.locator('.ma-host')).to_have_count(7)
        search.fill('lab-03')
        expect(p.locator('.ma-host')).to_have_count(1)
        expect(p.locator('.ma-info')).to_contain_text('尚无 MA 探测记录')
        expect(p.locator('.ma-title')).to_contain_text('950PR × 8')
        self.files[1].write_text('invalid')
        p.get_by_role('button', name='刷新快照').click()
        expect(p).to_contain_text('探测缓存不可读')
        expect(p.get_by_label('搜索 MA 机器')).to_have_value('lab-03')
        expect(p.locator('.ma-host')).to_have_count(1)

    def test_viewports(self):
        self.page.screenshot(path=str(self.output / 'ma-light.png'))
        self.page.screenshot(clip=self.panel.bounding_box(), path=str(self.output / 'ma-panel.png'))
        self.page.get_by_role('button', name='设置', exact=True).click()
        self.page.get_by_role('radio', name='深色', exact=True).click()
        self.page.get_by_role('button', name='关闭设置', exact=True).click()
        expect(self.page.locator('html')).to_have_attribute('data-theme', 'dark')
        self.page.screenshot(clip=self.panel.bounding_box(), path=str(self.output / 'ma-dark.png'))
        for width in (1800, 1160, 740, 420):
            self.page.set_viewport_size(dict(width=width, height=950))
            self.page.screenshot(clip=self.panel.bounding_box(), path=str(self.output / f'ma-{width}.png'))
            self.assertTrue(self.panel.evaluate('(el) => el.scrollWidth <= el.clientWidth + 1'), width)
        self.panel.locator('.ma-host').last.focus()
        self.page.keyboard.press('Enter')
        expect(self.panel.locator('.ma-info')).to_contain_text('尚无 MA 探测记录')

    def test_compare_and_return(self):
        p = self.panel
        p.get_by_role('button', name='多机对比').click()
        expect(p.get_by_role('table', name='机器对比').locator('tbody tr')).to_have_count(3)
        self.page.screenshot(path=str(self.output / 'ma-compare.png'))
        p.get_by_role('button', name='已登记 35').click()
        expect(p.locator('tbody tr')).to_have_count(35)
        p.get_by_label('搜索 MA 机器').fill('node-34')
        p.get_by_role('button', name='node-34').click()
        expect(p.locator('.ma-host[aria-pressed=true]')).to_have_attribute('data-alias', 'node-34')
        expect(p.locator('.ma-info')).to_contain_text('192.0.2.34')
        self.page.evaluate("Object.defineProperty(navigator, 'clipboard', {value: undefined, configurable:true})")
        p.get_by_role('button', name='复制检查请求').click()
        expect(p.get_by_label('手动复制')).to_be_visible()
        self.assertIn('node-34', p.get_by_label('手动复制').input_value())
        self.assertNotIn('PRIVATE', p.get_by_label('手动复制').input_value())

    def test_suffix_and_scope(self):
        p = self.panel
        search = p.get_by_label('搜索 MA 机器')
        search.fill('.3')
        expect(p.locator('.ma-host')).to_have_count(1)
        search.fill('2.34')
        expect(p.locator('.ma-host')).to_have_count(0)
        p.get_by_role('button', name='查看已登记中的 1 台').click()
        expect(search).to_have_value('2.34')
        expect(p.locator('.ma-info')).to_contain_text('192.0.2.34')
        expect(p.locator('.ma-host')).to_have_count(1)

    def test_pending_is_separate(self):
        p = self.panel
        p.get_by_role('button', name='已登记 35').click()
        expect(p.locator('.ma-host')).to_have_count(35)
        expect(p.locator('.ma-list')).not_to_contain_text('node-36')
        p.get_by_role('button', name='待核 1').click()
        expect(p.locator('.ma-host')).to_have_count(1)
        expect(p.locator('.ma-info')).to_contain_text('暂不用于自动选机或探测')
        expect(p.get_by_role('button', name='复制检查请求')).to_have_count(0)

    def test_login_mask_edit_and_reveal(self):
        from json import loads

        registry = self.files[0]
        data = loads(registry.read_text())
        data['machines']['lab-01']['ssh_user'] = 'demo'
        write_json(registry, data)
        write_json(self.ws / 'runtime/servers/mindie.json', dict(schema_version=1, enabled=True, show_login=True))
        p = self.panel
        with patch('workbench.mindie_login.invoke', return_value=dict(status='empty')) as bridge:
            p.get_by_role('button', name='刷新快照').click()
            expect(p.locator('.ma-login')).to_contain_text('密码未保存')
            expect(p.locator('.ma-login')).to_contain_text('demo')
            p.get_by_role('button', name='保存密码').click()
            p.get_by_label('输入系统登录密码').fill('SYNTHETIC')
            bridge.return_value = dict(status='saved')
            p.get_by_role('button', name='保存到 MA').click()
            expect(p.locator('.ma-login')).to_contain_text('密码已保存')
            self.assertEqual(bridge.call_args.args[0]['action'], 'add')
            self.assertEqual(bridge.call_args.args[0]['password'], 'SYNTHETIC')
            expect(p.locator('input[type=password]')).to_have_count(0)
            bridge.return_value = dict(status='saved', password='SYNTHETIC')
            p.get_by_role('button', name='查看密码').click()
            expect(p.get_by_label('当前机器密码')).to_have_value('SYNTHETIC')
            self.assertEqual(bridge.call_args.args[0]['action'], 'show')
            p.get_by_role('button', name='隐藏密码').click()
            expect(p.get_by_label('当前机器密码')).to_have_count(0)
            p.get_by_role('button', name='修改密码').click()
            expect(p.get_by_label('输入系统登录密码')).to_have_value('')
            bridge.return_value = dict(status='saved')
            p.get_by_label('输入系统登录密码').fill('CHANGED')
            p.get_by_role('button', name='保存到 MA').click()
            expect(p.locator('.ma-login')).to_contain_text('密码已保存')
            self.assertEqual(bridge.call_args.args[0]['action'], 'update')
            p.get_by_role('button', name='修改账号').click()
            expect(p.get_by_label('新的 SSH 账号')).to_have_value('demo')
            p.get_by_role('button', name='取消', exact=True).click()
            self.page.screenshot(path=str(self.output / 'ma-login.png'))
            p.get_by_role('button', name='待核 1').click()
            expect(p.locator('.ma-login')).to_have_count(0)
