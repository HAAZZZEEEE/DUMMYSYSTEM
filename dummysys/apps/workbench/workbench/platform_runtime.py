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


def mindie_python():
    """Use the runtime selected by MA's installer, never one specified by a client."""
    import json
    import re

    _, cache = mindie_files()
    root = cache.parents[1] / 'runtime'
    manifest = json.loads((root / 'pointers.json').read_text(encoding='utf-8-sig'))
    slot = manifest.get('current') if isinstance(manifest, dict) else None
    if not isinstance(slot, str) or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]*', slot):
        raise OSError
    exe = 'Scripts/python.exe' if sys.platform == 'win32' else 'bin/python'
    return root / 'runtimes' / slot / '.venv' / exe
