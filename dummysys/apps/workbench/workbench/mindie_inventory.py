"""Read-only MA v2 projection. Only explicitly selected fields cross the HTTP boundary."""
from datetime import datetime, timezone
import json
import math
import re
import threading

from dummysys_core import locations
from .platform_runtime import mindie_files


_login_lock = threading.Lock()


def _read(path, limit):
    if not path.is_file():
        raise FileNotFoundError
    with path.open('rb') as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError
    obj = json.loads(data.decode('utf-8-sig'))
    if not isinstance(obj, dict):
        raise ValueError
    return obj


def _text(value):
    return value.strip()[:128] if isinstance(value, str) else ''


def _number(value):
    if type(value) in (float, int) and 0 <= value <= 2 ** 53 and math.isfinite(value):
        return value
    return None


def _time(value):
    try:
        dt = datetime.fromisoformat(_text(value))
        if dt.tzinfo:
            return dt.astimezone(timezone.utc).isoformat()
    except (OverflowError, ValueError):
        pass
    return ''


def _devices(probe):
    result = []
    rows = probe.get('devices')
    if not isinstance(rows, list):
        return result
    for row in rows:
        if not isinstance(row, dict) or type(row.get('phy_id')) is not int or row['phy_id'] < 0:
            continue
        used, total = _number(row.get('hbm_used_mb')), _number(row.get('hbm_total_mb'))
        observed = row.get('vram_free_observed') is True and not row.get('hbm_probe_error')
        util = _number(row.get('aicore_util_pct'))
        result.append(dict(id=row['phy_id'], health=_text(row.get('health')),
                           busy=row.get('busy_exclusive') if type(row.get('busy_exclusive')) is bool else None,
                           total=total or None, used=used if observed and total and (used or 0) <= total else None,
                           util=util if util is not None and util <= 100 else None,
                           temperature=_number(row.get('temp_c')), power=_number(row.get('power_w'))))
    return sorted(result, key=lambda d: d['id'])


def _machine(alias, item, cached):
    address = _text(item.get('ssh_host'))
    port = item.get('ssh_port', 22)
    if not address or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}', alias):
        raise ValueError
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError
    raw = item.get('tags', [])
    tags = [_text(t) for t in raw if _text(t)] if isinstance(raw, list) else []
    probe = cached.get('result') if isinstance(cached, dict) else None
    registered = _time(item.get('last_probed_at'))
    # Cache entries are keyed by alias. Reject older samples, renamed hosts and changed ports.
    if (not isinstance(probe, dict) or probe.get('alias') != alias
            or probe.get('canonical_host_id') != f'alias:{alias.lower()}:{port}'
            or not _time(probe.get('probed_at')) or _time(probe.get('probed_at')) < registered):
        probe = {}
    checked = _time(probe.get('probed_at')) or registered
    reachable = probe.get('reachable', item.get('reachable')) if checked else None
    hw = probe.get('hardware') or item.get('hardware')
    hw = hw if isinstance(hw, dict) else {}
    chip = _text(hw.get('soc_name')) or _text(item.get('soc_name'))
    if not chip:
        chip = next((t.upper() for t in tags if re.fullmatch(r'9[0-9]{2}[a-z]{1,3}', t, re.I)), '')
    count = _number(hw.get('npu_count')) or next((int(t[10:]) for t in tags
                                                 if re.fullmatch(r'npu-count:[1-9][0-9]{0,2}', t)), None)
    devices = _devices(probe) if reachable is True else []
    return dict(alias=alias, address=address, port=port, tags=tags, checked=checked,
                reachable=reachable if type(reachable) is bool else None,
                family=_text(hw.get('machine_type')) or _text(item.get('machine_type')),
                chip=chip.removeprefix('Ascend'), devices=devices,
                count=count, cores=_number(hw.get('cpu_cores')),
                memory=_number(hw.get('memory_total_mb')), cann=_text(probe.get('cann_version') or item.get('cann_version')))


def mindie_inventory(workspace):
    """Local opt-in. No paths, commands or target names are accepted from the client."""
    marker = locations.runtime(workspace) / 'servers/mindie.json'
    try:
        if not marker.exists():
            return None
        settings = _read(marker, 4096)
        if settings.get('schema_version') != 1 or settings.get('enabled') is not True:
            return None
        registry, cache = mindie_files()
        document = _read(registry, 4 << 20)
        records = document.get('machines')
        if document.get('schema_version') != 'mindie-machines/2' or not isinstance(records, dict):
            raise ValueError
    except (OSError, ValueError, RecursionError):
        return dict(machines=[], warning='无法读取 MA 主机表，请检查本机安装和登记格式后刷新。')
    entries, warnings = {}, []
    try:
        data = _read(cache, 16 << 20)
        if data.get('version') != 2 or not isinstance(data.get('entries'), dict):
            raise ValueError
        entries = data['entries']
    except FileNotFoundError:
        pass
    except (OSError, ValueError, RecursionError):
        warnings.append('探测缓存不可读，显示主机登记信息。')
    rows = []
    for alias, record in records.items():
        try:
            if not isinstance(record, dict):
                raise ValueError
            row = _machine(alias, record, entries.get(alias))
            if settings.get('show_login') is True and 'needs-review' not in row['tags']:
                user = record.get('ssh_user')
                if isinstance(user, str) and re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_.@-]{0,127}', user):
                    row['login'] = dict(user=user, bound=bool(record.get('auth_ref') or record.get('identity_file')))
            rows.append(row)
        except ValueError:
            continue
    if len(records) != len(rows):
        warnings.append(f'已跳过 {len(records) - len(rows)} 条无效登记。')
    return dict(machines=rows, warning=' '.join(warnings))


def login_action(workspace, request):
    """Check the visible registration and match it again in MA before acting."""
    from .mindie_login import invoke

    action = request.get('action')
    if action not in ('status', 'add', 'show', 'update', 'account') or type(request.get('port')) is not int:
        raise ValueError
    fields = {'alias', 'address', 'port', 'user', 'action'}
    if action in ('add', 'update'):
        fields.add('password')
        value = request.get('password')
        if not isinstance(value, str) or not 1 <= len(value) <= 4096 or any(c in value for c in '\x00\r\n'):
            raise ValueError
    if action == 'account':
        fields.add('new_user')
        user = request.get('new_user')
        if not isinstance(user, str) or not re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_.@-]{0,127}', user):
            raise ValueError
    if set(request) != fields:
        raise ValueError
    data = mindie_inventory(workspace)
    for m in (data or {}).get('machines', []):
        login = m.get('login')
        if not login or m['alias'] != request['alias']:
            continue
        if (m['address'] != request['address'] or m['port'] != request['port']
                or login['user'] != request['user']):
            break
        with _login_lock:
            return invoke(request)
    raise LookupError
