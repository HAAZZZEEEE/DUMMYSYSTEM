"""The single platform selection boundary. No unsupported-platform fallback."""
import sys
from .ports import Opener
from .identity import identity_matches

if sys.platform == 'win32':
    from .windows_identity import process_identity, current_user_sid, process_alive
    from .instance_control import InstanceMutex, PipeControl
    from .windows import WindowsOpener as PlatformOpener
    from .shortcuts import install_shortcuts, uninstall_shortcuts
elif sys.platform == 'darwin':
    from .macos_identity import process_identity, current_user_sid, process_alive
    from .macos_control import InstanceMutex, PipeControl
    from .macos import MacOpener as PlatformOpener
    def install_shortcuts(*args, **kwargs):
        raise RuntimeError('macOS 应用入口由 build_macos_app.py 安装；请参阅 INSTALL.md')
    def uninstall_shortcuts(*args, **kwargs):
        raise RuntimeError('macOS 不使用 Windows 快捷方式；请管理已安装的 .app')
else:
    raise RuntimeError('Workbench supports Windows and macOS')


def create_opener(config) -> Opener:
    return PlatformOpener(config)


def mindie_files():
    """Resolve MA's two local data files without starting MA or opening a connection."""
    import os
    from pathlib import Path

    home = Path.home()
    config = Path(os.environ.get('MINDIE_CONFIG_HOME') or home / '.mindie')
    data = os.environ.get('MINDIE_DATA_HOME')
    if not data:
        if sys.platform == 'win32':
            base = os.environ.get('LOCALAPPDATA') or home / 'AppData' / 'Local'
        else:
            base = os.environ.get('XDG_DATA_HOME') or home / '.local' / 'share'
        data = Path(base) / 'mindie-agent'
    return config.expanduser() / 'machines.json', Path(data).expanduser() / 'state' / 'probe_cache.json'


def machine_password(action, address, port, user):
    """Only metadata crosses the native boundary. Never start an external command from PATH."""
    import json
    from pathlib import Path
    import subprocess

    if sys.platform != 'darwin' or not getattr(sys, 'frozen', False):
        return 'unsupported'
    helper = Path(sys.executable).resolve().parents[1] / 'Helpers/MachineLogin.app/Contents/MacOS/MachineLogin'
    if not helper.is_file():
        return 'unsupported'
    payload = json.dumps([dict(address=address, port=port, user=user)]).encode()
    try:
        rc = subprocess.run([str(helper), action], input=payload,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            timeout=5 if action == 'status' else 150).returncode
    except subprocess.TimeoutExpired:
        raise OSError from None
    if rc == 0:
        return 'saved'
    if rc == 2 and action == 'status':
        return 'empty'
    if rc == 3:
        return 'cancelled'
    if rc == 5:
        raise LookupError
    raise OSError
