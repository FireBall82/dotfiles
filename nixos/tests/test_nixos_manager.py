"""Run with python3 -m unittest discover -s tests -v. No real system mutations."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('manager', ROOT / 'scripts/nixos-manager.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='manager-test-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.config = self.root / 'config with spaces'
        self.config.mkdir()
        self.state = self.root / 'state'
        self.env = patch.dict(os.environ, {'NIXOS_CONFIG_DIR': str(self.config),
                                         'NIXOS_HOST': 'test-host', 'XDG_STATE_HOME': str(self.state)})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.messages = patch.object(m, 'message')
        self.message = self.messages.start()
        self.addCleanup(self.messages.stop)
        (self.config / 'flake.nix').write_text('old configuration\n')


class ManagerTests(Fixture):
    def test_backup_is_private_unique_and_does_not_follow_symlinks(self):
        (self.config / 'overlays').mkdir()
        (self.config / 'overlays/a.nix').write_text('overlay')
        outside = self.root / 'external'
        outside.mkdir()
        (outside / 'source').write_text('not copied')
        (self.config / 'external').symlink_to(outside, target_is_directory=True)
        for name in ('.git', 'result', 'result-old', '__pycache__'):
            (self.config / name).mkdir()
            (self.config / name / 'ignore').write_text('ignore')
        (self.config / '.packages.nix.swp').write_text('ignore')
        first, second = m.backup(), m.backup()
        self.assertNotEqual(first, second)
        self.assertEqual(first.stat().st_mode & 0o777, 0o700)
        self.assertEqual(m.backup_root().stat().st_mode & 0o777, 0o700)
        self.assertTrue((first / 'external').is_symlink())
        self.assertEqual(m.files(first), ['external', 'flake.nix', 'overlays/a.nix'])

    def test_incomplete_backup_removed_and_nested_destination_rejected(self):
        with patch.object(m.shutil, 'copytree', side_effect=PermissionError('unreadable')):
            with self.assertRaises(PermissionError):
                m.backup()
        self.assertEqual(list(m.backup_root().iterdir()), [])
        with patch.object(m, 'backup_root', return_value=self.config / 'backups'):
            with self.assertRaisesRegex(RuntimeError, 'outside'):
                m.backup()

    def test_restore_selected_files_only_with_pre_restore_snapshot(self):
        (self.config / 'missing.nix').write_text('restore me\n')
        snapshot = m.backup()
        (self.config / 'flake.nix').write_text('new configuration\n')
        (self.config / 'missing.nix').unlink()
        (self.config / 'untouched.nix').write_text('keep\n')
        with patch.object(m, 'choose', side_effect=[snapshot.name, ['flake.nix', 'missing.nix']]), \
             patch.object(m, 'pager') as pager, patch.object(m, 'confirm'):
            m.restore()
        self.assertEqual((self.config / 'flake.nix').read_text(), 'old configuration\n')
        self.assertEqual((self.config / 'missing.nix').read_text(), 'restore me\n')
        self.assertEqual((self.config / 'untouched.nix').read_text(), 'keep\n')
        self.assertIn('-new configuration', pager.call_args.args[0])
        self.assertIn('(File does not exist)', pager.call_args.args[0])
        snapshots = list(m.backup_root().iterdir())
        self.assertEqual(len(snapshots), 2)
        before = next(p for p in snapshots if p != snapshot)
        self.assertEqual((before / 'flake.nix').read_text(), 'new configuration\n')

    def test_restore_cancellation_and_backup_failure_do_not_write(self):
        snapshot = m.backup()
        (self.config / 'flake.nix').write_text('current')
        for error in (m.Cancelled(), RuntimeError('backup failed')):
            with patch.object(m, 'choose', side_effect=[snapshot.name, ['flake.nix']]), \
                 patch.object(m, 'pager'), patch.object(m, 'confirm', side_effect=error if isinstance(error, m.Cancelled) else None), \
                 patch.object(m, 'backup', side_effect=error):
                with self.assertRaises(type(error)):
                    m.restore()
            self.assertEqual((self.config / 'flake.nix').read_text(), 'current')

    def test_restore_link_replaces_link_without_writing_target(self):
        outside = self.root / 'external-file'
        outside.write_text('keep')
        (self.config / 'link.nix').symlink_to(outside)
        snapshot = m.backup()
        (self.config / 'link.nix').unlink()
        (self.config / 'link.nix').write_text('local')
        with patch.object(m, 'choose', side_effect=[snapshot.name, ['link.nix']]), \
             patch.object(m, 'pager'), patch.object(m, 'confirm'):
            m.restore()
        self.assertTrue((self.config / 'link.nix').is_symlink())
        self.assertEqual(outside.read_text(), 'keep')
        (self.config / 'parent').symlink_to(self.root)
        with self.assertRaises(RuntimeError):
            m.destination('parent/outside.nix')
        with self.assertRaises(RuntimeError):
            m.destination('../outside.nix')

    def test_build_modes_and_changes_never_activate_during_comparison(self):
        with patch.object(m, 'command') as cmd:
            m.build_mode('test')
            self.assertEqual(cmd.call_args.args[:3], ('sudo', 'nixos-rebuild', 'test'))
            m.build_mode('boot')
            self.assertEqual(cmd.call_args.args[:3], ('sudo', 'nixos-rebuild', 'boot'))
            self.assertEqual(cmd.call_args.args[-1], f'{self.config}#test-host')
        with patch.object(m.shutil, 'which', return_value='/bin/nvd'), \
             patch.object(m, 'command', side_effect=[None, 'package diff']) as cmd, patch.object(m, 'pager') as pager:
            m.changes()
        build, compare = cmd.call_args_list
        self.assertEqual(build.args[:2], ('nix', 'build'))
        self.assertIn('--no-write-lock-file', build.args)
        self.assertEqual(compare.args[:3], ('nvd', 'diff', '/run/current-system'))
        self.assertFalse(Path(build.args[4]).parent.exists())
        pager.assert_called_once_with('package diff')
        with patch.object(m.shutil, 'which', return_value='/bin/nvd'), \
             patch.object(m, 'command', side_effect=RuntimeError('build failed')) as cmd, patch.object(m, 'pager') as pager:
            with self.assertRaises(RuntimeError):
                m.changes()
            self.assertEqual(cmd.call_count, 1)
            pager.assert_not_called()

    def test_rollback_requires_previous_generation_and_confirmation(self):
        with patch.object(m, 'command', side_effect=[' 1 old\n 2 date (current)\n', None]) as cmd, \
             patch.object(m, 'confirm'):
            m.rollback()
            self.assertEqual(cmd.call_args.args, ('sudo', 'nixos-rebuild', 'switch', '--rollback'))
        for generations in ('', ' 1 date (current)\n', ' 1 date\n'):
            with patch.object(m, 'command', return_value=generations) as cmd:
                with self.assertRaises(RuntimeError):
                    m.rollback()
                self.assertEqual(cmd.call_count, 1)
        with patch.object(m, 'command', return_value='1 old\n2 current (current)\n') as cmd, \
             patch.object(m, 'confirm', side_effect=m.Cancelled):
            with self.assertRaises(m.Cancelled):
                m.rollback()
            self.assertEqual(cmd.call_count, 1)

    def test_run_shell_and_why_preserve_arguments(self):
        with patch.object(m, 'command') as cmd:
            m.run_package('hello', 'argument with spaces', '$(touch /tmp/never)', '--flag')
            self.assertEqual(cmd.call_args.args, ('nix', 'run', 'nixpkgs#hello', '--',
                                                  'argument with spaces', '$(touch /tmp/never)', '--flag'))
            m.shell('git', 'github:owner/repo#tool', './local flake#tool')
            self.assertEqual(cmd.call_args.args, ('nix', 'shell', 'nixpkgs#git',
                                                  'github:owner/repo#tool', './local flake#tool'))
        for invalid in ('--command', 'bad;name', 'two packages'):
            with self.assertRaises(RuntimeError):
                m.installable(invalid)
        with patch.object(m, 'command', side_effect=['/nix/store/a\n/nix/store/b\n', 'dependency tree']) as cmd, \
             patch.object(m, 'choose', return_value='/nix/store/b'), patch.object(m, 'pager') as pager:
            m.why('b')
            self.assertEqual(cmd.call_args.args, ('nix', 'why-depends', '/run/current-system', '/nix/store/b'))
            pager.assert_called_once_with('dependency tree')

    def test_edit_and_find_backup_and_preserve_paths(self):
        with patch.dict(os.environ, {'VISUAL': 'hx --health', 'EDITOR': 'nano'}), \
             patch.object(m, 'command') as cmd:
            m.open_editor('flake.nix', 42)
            self.assertEqual(cmd.call_args.args, ('hx', '--health', '+42', str(self.config / 'flake.nix')))
            self.assertEqual(len(list(m.backup_root().iterdir())), 1)
        with patch.dict(os.environ, {'VISUAL': 'nano'}), patch.object(m.os, 'access', return_value=False), \
             patch.object(m, 'command') as cmd:
            m.open_editor('flake.nix', 3)
            self.assertEqual(cmd.call_args.args, ('sudoedit', '--', self.config / 'flake.nix'))
            self.assertEqual(cmd.call_args.kwargs['env']['SUDO_EDITOR'], 'nano +3')
        match = {'type': 'match', 'data': {'path': {'text': './a:b file.nix'},
                 'line_number': 7, 'lines': {'text': 'needle\n'}}}
        with patch.object(m.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, json.dumps(match), '')) as run, \
             patch.object(m, 'choose', side_effect=lambda opts, *a, **k: next(iter(opts))), patch.object(m, 'open_editor') as editor:
            m.find('literal.*')
            editor.assert_called_once_with('./a:b file.nix', 7)
            self.assertIn('--fixed-strings', run.call_args.args[0])
            self.assertEqual(run.call_args.args[0][-2], 'literal.*')

    def test_wifi_escaped_network_names_and_cancellation(self):
        rows = 'wlan0:wifi\neth0:ethernet\n'
        networks = r'AA\:BB\:CC\:DD\:EE\:FF:cafe\: room\\name:80:WPA2' + '\n'
        picks = ['wlan0', 'Scan / connect', '1. cafe: room\\name · 80% · WPA2 · AA:BB:CC:DD:EE:FF', 'Back']
        with patch.object(m, 'command', side_effect=[rows, networks, None]) as cmd, \
             patch.object(m, 'choose', side_effect=picks):
            m.wifi()
            self.assertEqual(cmd.call_args.args, ('nmcli', '--ask', '--wait', '30', 'device', 'wifi',
                                                  'connect', 'AA:BB:CC:DD:EE:FF', 'ifname', 'wlan0'))
        with patch.object(m, 'command', return_value=rows) as cmd, \
             patch.object(m, 'choose', side_effect=['wlan0', 'Scan / connect', m.Cancelled(), m.Cancelled()]):
            m.wifi()
            self.assertEqual(cmd.call_count, 2)
        with patch.object(m, 'command', return_value=rows), \
             patch.object(m, 'choose', side_effect=['wlan0', 'Disconnect', 'Back']) as choices:
            m.wifi()
            self.assertEqual(choices.call_count, 3)

    def test_wifi_connection_failure_and_missing_adapters(self):
        rows = 'wlan0:wifi\n'
        networks = r'AA\:BB\:CC\:DD\:EE\:FF:Guest:50:WPA2' + '\n'
        with patch.object(m, 'command', side_effect=[rows, networks, RuntimeError('authentication failed')]), \
             patch.object(m, 'choose', side_effect=['wlan0', 'Scan / connect',
                 '1. Guest · 50% · WPA2 · AA:BB:CC:DD:EE:FF', 'Back']):
            m.wifi()
            self.assertFalse(any(call.args == ('Wi-Fi connected.',) for call in self.message.call_args_list))
            self.assertTrue(any('authentication failed' in call.args[0] for call in self.message.call_args_list))
        with patch.object(m, 'command', return_value='eth0:ethernet\n'), \
             patch.object(m.subprocess, 'run') as run:
            with self.assertRaises(m.Cancelled):
                m.wifi()
            run.assert_not_called()

    def test_bluetooth_pairing_failure_no_success_and_empty_controllers(self):
        address = 'AA:BB:CC:DD:EE:FF'
        session = Mock()
        session.devices.return_value = {'Headphones': '11:22:33:44:55:66'}
        session.perform.side_effect = RuntimeError('AuthenticationFailed')
        with patch.object(m, 'command', return_value=f'Controller {address} Adapter\n'), \
             patch.object(m, 'BluetoothSession', return_value=session), \
             patch.object(m, 'choose', side_effect=[f'Adapter · {address}', 'Pair', 'Headphones', 'Back']):
            m.bluetooth()
            self.assertFalse(any(call.args == ('Pair completed.',) for call in self.message.call_args_list))
            session.close.assert_called_once()
        with patch.object(m, 'command', return_value=''), patch.object(m, 'BluetoothSession') as create:
            with self.assertRaises(m.Cancelled):
                m.bluetooth()
            create.assert_not_called()

    def test_empty_picker_does_not_invoke_gum(self):
        with patch.object(m.subprocess, 'run') as run:
            with self.assertRaises(m.Cancelled):
                m.choose([], 'Empty')
            run.assert_not_called()

    def test_bluetooth_scan_cleanup_pairing_failure_and_controller_selection(self):
        address = 'AA:BB:CC:DD:EE:FF'
        device = '11:22:33:44:55:66'
        session = Mock()
        session.devices.return_value = {'Headphones · ' + device: device}
        with patch.object(m, 'command', return_value=f'Controller {address} Adapter\n'), \
             patch.object(m, 'BluetoothSession', return_value=session) as create, \
             patch.object(m, 'choose', side_effect=[f'Adapter · {address}', 'Scan', 'Pair',
                                                     f'Headphones · {device}', 'Back']), \
             patch.object(m, 'pager'), patch.object(m.time, 'sleep'):
            m.bluetooth()
            create.assert_called_once_with(address)
            self.assertEqual(session.perform.call_args_list[0].args[0], 'scan on')
            self.assertEqual(session.perform.call_args_list[1].args[0], 'scan off')
            self.assertEqual(session.perform.call_args_list[2].args[0], f'pair {device}')
            self.assertTrue(session.perform.call_args_list[2].kwargs['interactive'])
            session.close.assert_called_once()
        session.reset_mock()
        with patch.object(m, 'command', return_value=f'Controller {address} Adapter\n'), \
             patch.object(m, 'BluetoothSession', return_value=session), \
             patch.object(m, 'choose', side_effect=[f'Adapter · {address}', 'Scan']), \
             patch.object(m.time, 'sleep', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                m.bluetooth()
            self.assertEqual(session.perform.call_args_list[-1].args[0], 'scan off')
            session.close.assert_called_once()

    def test_bluetooth_session_protocol_uses_one_client(self):
        binary = self.root / 'bluetoothctl'
        binary.write_text('''#!/usr/bin/env python3
import sys
print('Agent registered', flush=True)
for line in sys.stdin:
    value=line.strip()
    if value == 'version': print('Version 5.87', flush=True)
    elif value == 'devices': print('Device 11:22:33:44:55:66 Headphones', flush=True)
    elif value == 'power on': print('Changing power on succeeded', flush=True)
    elif value == 'scan on': print('Discovery started', flush=True)
    elif value == 'scan off': print('Discovery stopped', flush=True)
    elif value.startswith('pair '): print('Failed to pair: AuthenticationFailed', flush=True)
    elif value == 'quit': break
''')
        binary.chmod(0o755)
        with patch.dict(os.environ, {'PATH': str(self.root) + ':' + os.environ['PATH']}):
            session = m.BluetoothSession('AA:BB:CC:DD:EE:FF')
            try:
                self.assertEqual(session.devices(), {'Headphones · 11:22:33:44:55:66': '11:22:33:44:55:66'})
                session.perform('power on', r'Changing power on succeeded')
                session.scanning = True
                session.perform('scan on', r'Discovery started')
                with self.assertRaisesRegex(RuntimeError, 'AuthenticationFailed'):
                    session.perform('pair 11:22:33:44:55:66', 'Pairing successful')
            finally:
                session.close()
            self.assertIsNotNone(session.process.poll())

    def test_doctor_reports_all_checks_and_no_repairs(self):
        def answer(*args, **kwargs):
            if args[0] == 'systemctl': return 'bad.service failed\n'
            if args[0] == 'nmcli': return 'limited'
            if args[0] == 'getent': raise subprocess.TimeoutExpired('getent', 5)
        with patch.object(m, 'command', side_effect=answer) as cmd, \
             patch.object(m.shutil, 'which', return_value='/bin/tool'):
            with self.assertRaisesRegex(RuntimeError, '3 check'):
                m.doctor()
            self.assertEqual([call.args[0] for call in cmd.call_args_list], ['systemctl', 'nmcli', 'getent'])
            self.assertEqual(cmd.call_args.kwargs['timeout'], 5)



PACKAGES = """{ pkgs, stable, ... }:
{
  nixpkgs.config.allowUnfree = true;
  environment.systemPackages = with pkgs; [
    vim
    firefox-esr # browser
    firefox
    imv # image viewer
    stable.vlc
    a b
    inputs.calc.packages.${pkgs.system}.default
    (pkgs.foo.override { x = 1; })
  ];
  fonts.packages = [ pkgs.noto ];
}
"""


class PackageTests(Fixture):
    def setUp(self):
        super().setUp()
        self.packages = self.config / 'packages.nix'
        self.packages.write_text(PACKAGES)
        os.environ['NIXOS_PKGS_FILE'] = str(self.packages)

    def test_entries_ignore_complex_expressions_and_other_lists(self):
        self.assertEqual(m.entries(), ['vim', 'firefox-esr', 'firefox', 'imv', 'stable.vlc', 'a', 'b'])

    def test_references_use_locked_configuration_inputs(self):
        self.assertEqual(m.reference('ripgrep'),
                         f'{self.config}#nixosConfigurations.test-host.pkgs.ripgrep')
        self.assertEqual(m.reference('pkgs.kdePackages.dolphin'),
                         f'{self.config}#nixosConfigurations.test-host.pkgs.kdePackages.dolphin')
        self.assertEqual(m.reference('stable.vlc'), 'stable#vlc')
        self.assertIsNone(m.reference('inputs.calc'))
        for invalid in ('', 'bad;name', '$(x)', 'a..b', '-flag'):
            with self.assertRaises(RuntimeError):
                m.reference(invalid)

    def test_add_inserts_once_into_the_package_list_and_skips_unknown(self):
        def nix(*args, **kwargs):
            if 'missing' in args[-1]:
                raise RuntimeError('not found')
            return 'x'
        with patch.object(m, 'command', side_effect=nix) as cmd:
            m.add('ripgrep', 'missing', 'vim', 'stable.sl')
        text = self.packages.read_text()
        self.assertIn('    (pkgs.foo.override { x = 1; })\n    ripgrep\n    stable.sl\n  ];\n  fonts', text)
        self.assertEqual(text.count('ripgrep'), 1)
        self.assertNotIn('missing', text)
        self.assertIn('[ pkgs.noto ]', text)
        self.assertEqual(cmd.call_args.args[:3], ('sudo', 'nixos-rebuild', 'switch'))
        self.assertEqual(len(list(m.backup_root().iterdir())), 1)
        with patch.object(m, 'command', side_effect=RuntimeError('not found')):
            with self.assertRaisesRegex(RuntimeError, 'No packages'):
                m.add('missing')

    def test_remove_matches_exact_names_only(self):
        with patch.object(m, 'command') as cmd:
            m.remove('firefox', 'imv', 'a')
        text = self.packages.read_text()
        self.assertIn('    firefox-esr # browser\n', text)
        self.assertNotIn('    firefox\n', text)
        self.assertNotIn('imv', text)
        self.assertIn('    b\n', text)
        cmd.assert_called_once()
        before = text
        with patch.object(m, 'command') as cmd:
            with self.assertRaisesRegex(RuntimeError, 'No packages'):
                m.remove('nothere')
            cmd.assert_not_called()
        self.assertEqual(self.packages.read_text(), before)

    def test_overlay_and_pin_names_are_validated(self):
        for invalid in ('stable.vlc', 'kdePackages.dolphin', '../etc', ''):
            with self.assertRaises(RuntimeError):
                m.overlay_name(invalid)

    def test_pin_records_locked_nixpkgs_and_unpin_removes_it(self):
        lock = {'root': 'root', 'nodes': {'root': {'inputs': {'nixpkgs': 'nixpkgs_2'}},
                'nixpkgs_2': {'locked': {'type': 'github', 'owner': 'NixOS', 'repo': 'nixpkgs',
                                         'rev': 'abc123', 'narHash': 'sha256-x', 'lastModified': 1}}}}
        (self.config / 'flake.lock').write_text(json.dumps(lock))
        (self.config / 'overlays').mkdir()
        with patch.object(m, 'command', return_value='1.8.2') as cmd:
            m.pin('jq')
        pins = json.loads((self.config / 'overlays/pins.json').read_text())
        self.assertEqual(pins, {'jq': {'type': 'github', 'owner': 'NixOS', 'repo': 'nixpkgs',
                                       'rev': 'abc123', 'narHash': 'sha256-x', 'version': '1.8.2'}})
        self.assertEqual(cmd.call_args.args[:3], ('sudo', 'nixos-rebuild', 'switch'))
        with patch.object(m, 'command'):
            m.unpin('jq')
            with self.assertRaises(RuntimeError):
                m.unpin('jq')
        self.assertEqual(json.loads((self.config / 'overlays/pins.json').read_text()), {})

    def test_unoverlay_only_removes_that_directory(self):
        for name in ('git', 'gitui'):
            (self.config / 'overlays' / name).mkdir(parents=True)
            (self.config / 'overlays' / name / 'package.nix').write_text('{}')
        with patch.object(m, 'command'):
            m.unoverlay('git')
            with self.assertRaises(RuntimeError):
                m.unoverlay('git')
        self.assertTrue((self.config / 'overlays/gitui/package.nix').exists())
        self.assertFalse((self.config / 'overlays/git').exists())

    def test_backups_are_pruned_to_the_configured_limit(self):
        with patch.dict(os.environ, {'NIXOS_BACKUP_KEEP': '2'}):
            snapshots = [m.backup() for _ in range(4)]
        self.assertEqual(sorted(m.backup_root().iterdir()), snapshots[-2:])

    def test_run_prompts_when_package_is_empty(self):
        with patch.object(m, 'prompt', return_value='cowsay hello world'), \
             patch.object(m, 'command') as cmd:
            m.run_package('')
        self.assertEqual(cmd.call_args.args, ('nix', 'run', 'nixpkgs#cowsay', '--', 'hello', 'world'))

class JustIntegrationTests(Fixture):
    def test_recipe_syntax_and_nix_package_syntax(self):
        dump = json.loads(subprocess.check_output(['just', '--justfile', str(ROOT / 'justfile'),
                                                  '--dump', '--dump-format', 'json'], text=True))
        for name, recipe in dump['recipes'].items():
            arguments = [name] + ['firefox' for param in recipe['parameters']]
            rendered = subprocess.run(['just', '--justfile', str(ROOT / 'justfile'), '--dry-run',
                                       *arguments], text=True, capture_output=True, check=True)
            subprocess.run(['bash', '-n'], input=rendered.stderr, text=True, check=True)
        subprocess.run(['just', '--justfile', str(ROOT / 'justfile'), '--fmt', '--check'],
                       text=True, capture_output=True, check=True)
        subprocess.run(['nix-instantiate', '--parse', str(ROOT / 'packages.nix')],
                       stdout=subprocess.DEVNULL, check=True)

    def test_just_backup_hooks_build_modes_and_literal_args(self):
        bindir = self.root / 'bin'
        bindir.mkdir()
        log = self.root / 'calls'
        script = '''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
with open(os.environ['CALL_LOG'], 'a') as f: f.write(json.dumps(sys.argv)+'\\n')
name=Path(sys.argv[0]).name
if name == 'sudo':
    if sys.argv[1] == 'cp': os.execvp('cp', sys.argv[1:])
if name == 'nix' and len(sys.argv)>1 and sys.argv[1]=='flake':
    (Path(os.environ['NIXOS_CONFIG_DIR'])/'flake.lock').write_text('updated')
'''
        for name in ('nix', 'sudo', 'gum'):
            path = bindir / name
            path.write_text(script)
            path.chmod(0o755)
        packages = self.config / 'packages.nix'
        packages.write_text('{ pkgs, ... }: {\n  environment.systemPackages = with pkgs; [\n    firefox\n    firefox-esr\n  ];\n}\n')
        env = dict(os.environ, PATH=str(bindir) + ':' + os.environ['PATH'], CALL_LOG=str(log),
                   XDG_RUNTIME_DIR=str(self.root))
        def just(*args, success=True, extra=None):
            result = subprocess.run(['just', '--justfile', str(ROOT / 'justfile'), *args],
                                    env=env | (extra or {}), text=True, capture_output=True, timeout=10)
            self.assertEqual(result.returncode == 0, success, (args, result.stdout, result.stderr))
            return result
        just('remove', 'firefox')
        self.assertNotIn('    firefox\n', packages.read_text())
        self.assertIn('firefox-esr', packages.read_text())
        self.assertEqual(len(list(m.backup_root().iterdir())), 1)
        snapshot = next(m.backup_root().iterdir())
        self.assertIn('    firefox\n', (snapshot / 'packages.nix').read_text())
        just('add', 'firefox')
        self.assertEqual(len(list(m.backup_root().iterdir())), 2)
        just('up')
        self.assertEqual((self.config / 'flake.lock').read_text(), 'updated')
        self.assertEqual(len(list(m.backup_root().iterdir())), 3)
        just('try'); just('boot')
        just('run', 'hello', 'with spaces', '$(touch never)', '--version')
        just('shell', 'git', 'jq')
        calls = [json.loads(line) for line in log.read_text().splitlines()]
        nix = [call[1:] for call in calls if Path(call[0]).name == 'nix']
        self.assertIn(['run', 'nixpkgs#hello', '--', 'with spaces', '$(touch never)', '--version'], nix)
        self.assertIn(['shell', 'nixpkgs#git', 'nixpkgs#jq'], nix)
        sudo = [call[1:] for call in calls if Path(call[0]).name == 'sudo']
        self.assertIn(['nixos-rebuild', 'test', '--flake', f'{self.config}#test-host'], sudo)
        self.assertIn(['nixos-rebuild', 'boot', '--flake', f'{self.config}#test-host'], sudo)
        before = packages.read_text()
        blocked = self.root / 'blocked-state'
        blocked.write_text('not a directory')
        just('remove', 'firefox', success=False, extra={'XDG_STATE_HOME': str(blocked)})
        self.assertEqual(packages.read_text(), before)
        just('up', success=False, extra={'XDG_STATE_HOME': str(blocked)})


if __name__ == '__main__':
    unittest.main()
