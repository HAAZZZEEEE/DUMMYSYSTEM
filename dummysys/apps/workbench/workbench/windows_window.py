"""Windows WebView2 desktop host."""
from .windows_identity import set_workbench_app_id

ALLOW_INSTANCE_REBIND = True

def prepare():
    set_workbench_app_id()
    import clr  # Select .NET Framework before pywebview's CoreCLR fallback.

def run(webview, window, lifecycle, record, icon):
    webview.start(gui='edgechromium', icon=icon,
                  storage_path=str(lifecycle.instance.state / 'webview'))


def test_view(tmp):
    """Create handles without Show/Activate. Use only a worker-owned profile."""
    import json
    import time
    import pythoncom
    pythoncom.CoInitializeEx(pythoncom.COINIT_APARTMENTTHREADED)
    from webview.platforms.edgechromium import (
        WinForms, WebView2, CoreWebView2CreationProperties, Uri)

    class BackgroundView:
        def __enter__(self):
            self.form = WinForms.Form()
            self.web = WebView2()
            props = CoreWebView2CreationProperties()
            props.UserDataFolder = str(tmp/'webview')
            self.web.CreationProperties = props
            self.form.Controls.Add(self.web)
            self.form.Handle.ToInt64()
            self.web.Handle.ToInt64()
            self.wait(self.web.EnsureCoreWebView2Async(None))
            return self

        def pump(self, seconds):
            until = time.monotonic()+seconds
            while time.monotonic() < until:
                WinForms.Application.DoEvents()
                time.sleep(.01)

        def wait(self, task):
            deadline = time.monotonic()+12
            while not task.IsCompleted and time.monotonic() < deadline:
                self.pump(.02)
            if not task.IsCompleted or task.IsFaulted or task.IsCanceled:
                raise RuntimeError('WebView2 did not respond')

        def load(self, url):
            self.web.Source = Uri(url)

        def evaluate(self, script):
            task = self.web.ExecuteScriptAsync(script)
            self.wait(task)
            return json.loads(task.Result)

        def __exit__(self, *args):
            if self.form.Visible:
                raise RuntimeError('test window became visible')
            self.web.Dispose()
            self.form.Dispose()
            pythoncom.CoUninitialize()

    return BackgroundView()
