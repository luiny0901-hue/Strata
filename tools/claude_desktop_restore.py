"""Restore one verified Desktop conversation through the configured agent-desktop server.

The 3p shell can deliberately disable OS entry links. This uses its normal
sidebar through the policy-bound agent-desktop accessibility tools; no
physical pointer, keyboard, guessed coordinates or repeated click is used.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import threading
import time

if __package__:
    from .claude_desktop_runtime import CONFIG_RELATIVE, WindowsDesktopSystem, canonical_session, read_json
    from .claude_mcp.lazy_dispatcher import configured_servers, search_catalog
else:
    from claude_desktop_runtime import CONFIG_RELATIVE, WindowsDesktopSystem, canonical_session, read_json
    from claude_mcp.lazy_dispatcher import configured_servers, search_catalog


def unique_button(sc, *, title):
    """Require one complete find result: exactly one enabled, invokable button."""
    data = sc.get('data') or {}
    # `truncated=false` is the tool's explicit full-walk evidence; a partial
    # sidebar could otherwise read as "absent" and skip a restorable session.
    if data.get('truncated') is not False:
        raise ValueError('Incomplete or truncated Desktop observation')
    matches = data.get('matches') or []
    if data.get('total_matches') != 1 or len(matches) != 1:
        raise ValueError('Desktop conversation is absent or its title is ambiguous')
    row = matches[0]
    if (row.get('role') != 'button' or row.get('name') != title
            or row.get('interactive') is not True or 'disabled' in (row.get('states') or [])):
        raise ValueError('Desktop conversation button is not invokable')
    ref = row.get('ref_id')
    if not isinstance(ref, str) or not re.fullmatch(r'@[0-9a-z]+:e[0-9]+', ref):
        raise ValueError('No current qualified accessibility ref')
    return ref


def visible_window(sc, *, pid):
    """The verified Desktop pid must own exactly one on-screen, restored window."""
    rows = sc.get('data') or []
    rows = [row for row in rows if isinstance(row, dict) and row.get('pid') == pid
            and row.get('visible') is True and row.get('minimized') is False]
    if len(rows) != 1:
        raise ValueError('Expected one visible verified Desktop window')
    app_name = rows[0].get('app_name')
    if not isinstance(app_name, str) or not app_name.strip():
        raise ValueError('Desktop window application name is unavailable')
    return app_name


def restore(server, system, desktop, session_file, native_id, *, deadline, clock=time.monotonic):
    """One observed semantic click, then exact on-disk session focus proof."""
    native_id = canonical_session(native_id)
    row = read_json(session_file)
    title = row.get('title')
    if row.get('cliSessionId') != native_id or not isinstance(title, str) or not title.strip():
        raise ValueError('Exact conversation identity/title is unavailable')
    before = row.get('lastFocusedAt', 0)
    cancel = threading.Event()
    timer = threading.Timer(max(.1, deadline-clock()), cancel.set); timer.daemon = True; timer.start()
    try:
        for name in ('desktop_list_windows', 'desktop_find', 'desktop_click'):
            if not any(tool['name'] == name for tool in search_catalog(server, name, 1, cancel_event=cancel)):
                raise ValueError('Required configured agent-desktop tool is unavailable')
        windows = server.call('desktop_list_windows', {}, cancel_event=cancel)
        if windows.get('isError'):
            raise ValueError('Window enumeration failed')
        app_name = visible_window(windows.get('structuredContent', {}), pid=desktop['pid'])
        found = server.call('desktop_find', {'app': app_name, 'name': title, 'role': 'button', 'exact': True},
                            cancel_event=cancel)
        if found.get('isError'):
            raise ValueError('Desktop observation failed')
        ref_id = unique_button(found.get('structuredContent', {}), title=title)
        if not system.matches(desktop) or cancel.is_set():
            raise ValueError('Desktop owner/deadline changed before input')
        latest = read_json(session_file)
        if any(latest.get(key) != row.get(key) for key in ('sessionId', 'cliSessionId', 'title', 'lastFocusedAt')):
            raise ValueError('Conversation changed before input')
        action = server.call('desktop_click', {'ref_id': ref_id}, cancel_event=cancel)
        data = action.get('structuredContent', {})
        if action.get('isError') or data.get('ok') is False:
            raise ValueError('Semantic navigation failed; do not repeat input')
        while clock() < deadline:
            latest = read_json(session_file)
            if (system.matches(desktop) and latest.get('sessionId') == row['sessionId']
                    and latest.get('cliSessionId') == native_id and latest.get('lastFocusedAt', 0) > before):
                return {'state': 'focused', 'method': 'agent_desktop', 'click_count': 1}
            if cancel.wait(.2):
                break
        raise ValueError('Exact conversation focus was not confirmed after one click')
    finally:
        timer.cancel()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--desktop-pid', type=int, required=True)
    parser.add_argument('--desktop-started', type=int, required=True)
    parser.add_argument('--session-file', type=Path, required=True)
    parser.add_argument('--native-session', required=True)
    args = parser.parse_args()
    home = Path.home(); config = read_json(home/CONFIG_RELATIVE)
    if config.get('ui_restore') != 'configured_agent_desktop':
        raise ValueError('Agent-desktop conversation restoration is not enabled')
    system = WindowsDesktopSystem(); desktop = system.main(system.discover(config.get('package_family')))
    if desktop['pid'] != args.desktop_pid or desktop['started'] != args.desktop_started:
        raise ValueError('Desktop process identity changed')
    session = read_json(args.session_file, root=Path(config['user_data_dir'])/'claude-code-sessions')
    if session.get('cliSessionId') != canonical_session(args.native_session):
        raise ValueError('Native session identity changed')
    servers = configured_servers(home/'.claude/strata-mcp.json')
    try:
        result = restore(servers['agent-desktop'], system, desktop, args.session_file, args.native_session,
                         deadline=time.monotonic()+20)
        print(json.dumps(result), flush=True)
    finally:
        for child in servers.values():
            child.close()


if __name__ == '__main__':
    try:
        main()
    except Exception:
        print(json.dumps({'state': 'needs_attention', 'error_code': 'background_restore_unconfirmed'}), flush=True)
        raise SystemExit(2)
