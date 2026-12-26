#!/usr/bin/env python3
"""Gum interfaces for the accompanying NixOS justfile. Python standard library only."""

import difflib
import fnmatch
import json
import os
from pathlib import Path
import re
import select
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime


class Cancelled(Exception):
    pass


def command(*args, capture=False, **kwargs):
    """Execute argv directly; never interpret user input as shell code."""
    result = subprocess.run([str(arg) for arg in args], text=True,
                            capture_output=capture, **kwargs)
    if result.returncode:
        details = (result.stderr or result.stdout or '').strip() if capture else ''
        raise RuntimeError(f'{args[0]} failed ({result.returncode})' +
                           (f': {details}' if details else ''))
    return result.stdout if capture else None


def message(text, error=False):
    if shutil.which('gum'):
        subprocess.run(['gum', 'style', *(['--bold'] if error else []), '--', text],
                       check=False, stdout=sys.stderr if error else None)
    else:
        print(text, file=sys.stderr if error else sys.stdout)


def choose(options, header, multiple=False, searchable=True, value=''):
    options = list(options)
    if not options:
        message('Nothing available to select.')
        raise Cancelled
    args = ['gum', 'filter' if searchable else 'choose', '--height', '15', '--header', header]
    if searchable:
        args += ['--strict']
        if value:
            args += ['--value', value]
    if multiple:
        args += ['--no-limit']
    result = subprocess.run(args, input='\n'.join(options) + '\n', text=True,
                            stdout=subprocess.PIPE)
    if result.returncode or not result.stdout.strip():
        raise Cancelled
    selected = result.stdout.rstrip('\n').split('\n')
    if any(item not in options for item in selected):
        raise RuntimeError('The selection is no longer available.')
    return selected if multiple else selected[0]


def prompt(label):
    result = subprocess.run(['gum', 'input', '--header', label], text=True,
                            stdout=subprocess.PIPE)
    if result.returncode or not result.stdout.strip():
        raise Cancelled
    return result.stdout.strip()


def confirm(label):
    if subprocess.run(['gum', 'confirm', label]).returncode:
        raise Cancelled


def pager(text):
    command('gum', 'pager', input=text)


def config_dir():
    return Path(os.environ.get('NIXOS_CONFIG_DIR', '/etc/nixos')).expanduser().resolve()


def flake():
    return f'{config_dir()}#{os.environ.get("NIXOS_HOST", "diller")}'


def backup_root():
    state = Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local/state')
    return state.expanduser().resolve() / 'nixos-manager/backups'


def excluded(name):
    return any(fnmatch.fnmatch(name, pattern) for pattern in
               ('.git', '__pycache__', '*.swp', '*.swo', '*~', 'result', 'result-*'))


def files(root):
    """Enumerate files and links without following links into external projects."""
    found = []
    for directory, dirs, names in os.walk(root, followlinks=False):
        for name in list(dirs):
            path = Path(directory) / name
            if excluded(name):
                dirs.remove(name)
            elif path.is_symlink():
                found.append(path.relative_to(root).as_posix())
                dirs.remove(name)
        for name in names:
            if not excluded(name):
                found.append((Path(directory) / name).relative_to(root).as_posix())
    return sorted(found)


def backup():
    source, root = config_dir(), backup_root()
    if not source.is_dir():
        raise RuntimeError(f'Configuration directory does not exist: {source}')
    if root.is_relative_to(source):
        raise RuntimeError('The backup directory must be outside the configuration directory.')
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    root.chmod(0o700)
    staging = Path(tempfile.mkdtemp(prefix='.incomplete-', dir=root))
    try:
        shutil.copytree(source, staging, symlinks=True, dirs_exist_ok=True,
                        ignore=lambda directory, names: [name for name in names if excluded(name)])
        staging.chmod(0o700)
        snapshot = root / datetime.now().strftime('%Y-%m-%d_%H-%M-%S_%f')
        staging.rename(snapshot)
    except BaseException:
        shutil.rmtree(staging)
        raise
    prune_backups(root)
    message(f'Backup saved: {snapshot}')
    return snapshot


def prune_backups(root):
    """Keep the newest NIXOS_BACKUP_KEEP snapshots (default 50; 0 keeps everything)."""
    try:
        keep = int(os.environ.get('NIXOS_BACKUP_KEEP', '50'))
    except ValueError:
        raise RuntimeError('NIXOS_BACKUP_KEEP must be a whole number.') from None
    if keep <= 0:
        return
    snapshots = sorted(p for p in root.iterdir()
                       if p.is_dir() and not p.is_symlink() and not p.name.startswith('.'))
    for old in snapshots[:-keep]:
        shutil.rmtree(old)


def destination(relative):
    """Do not restore/edit through a symlinked parent outside the config tree."""
    root = config_dir()
    path = root / relative
    if Path(relative).is_absolute() or '..' in Path(relative).parts:
        raise RuntimeError('Invalid configuration path.')
    if not path.parent.resolve().is_relative_to(root):
        raise RuntimeError(f'Parent directory points outside the configuration: {relative}')
    return path


def file_text(path):
    if path.is_symlink():
        return [f'Symlink -> {os.readlink(path)}\n']
    if not path.exists():
        return ['(File does not exist)\n']
    if not path.is_file():
        raise RuntimeError(f'Cannot replace a directory with a file: {path}')
    return path.read_text(errors='replace').splitlines(keepends=True)


def restore():
    root = backup_root()
    snapshots = sorted((p.name for p in root.iterdir()
                        if p.is_dir() and not p.is_symlink() and not p.name.startswith('.')),
                       reverse=True) if root.exists() else []
    selected = root / choose(snapshots, 'Choose a backup · Ctrl+C to exit')
    choices = choose(files(selected), 'Select files to restore · Tab selects · Enter previews',
                     multiple=True)
    previews = []
    for relative in choices:
        current, saved = destination(relative), selected / relative
        previews.append(f'\n=== {relative} ===\n')
        previews.extend(difflib.unified_diff(file_text(current), file_text(saved),
                                            fromfile=f'current/{relative}',
                                            tofile=f'backup/{relative}'))
        if file_text(current) == file_text(saved):
            previews.append('(No content changes)\n')
    pager(''.join(previews))
    confirm(f'Restore {len(choices)} selected file(s)?')
    backup()
    for relative in choices:
        target, saved = destination(relative), selected / relative
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix='.restore-', dir=target.parent) as tmp:
                staged = Path(tmp) / 'file'
                shutil.copy2(saved, staged, follow_symlinks=False)
                os.replace(staged, target)
        except PermissionError:
            command('sudo', 'mkdir', '-p', '--', target.parent)
            command('sudo', 'cp', '-P', '--remove-destination', '-T', '--', saved, target)
    message('Selected files restored. Run just changes to review the configuration before activation.')


def editor_command():
    return shlex.split(os.environ.get('VISUAL') or os.environ.get('EDITOR') or 'nano')


def open_editor(relative, line=None):
    target = destination(relative)
    if not target.resolve().is_relative_to(config_dir()):
        raise RuntimeError('Editing external symlink targets is outside configuration backups.')
    editor = editor_command()
    if not editor:
        raise RuntimeError('The editor setting is empty.')
    binary = Path(editor[0]).name
    if line and binary in ('code', 'code-insiders', 'codium', 'vscode'):
        args, filename = editor + ['--goto'], f'{target}:{line}'
    elif line and binary in ('zed', 'zeditor'):
        args, filename = editor, f'{target}:{line}'
    else:
        args, filename = editor + ([f'+{line}'] if line else []), str(target)
    backup()
    if os.access(target, os.W_OK):
        command(*args, filename)
    else:
        # sudoedit uses this editor for its temporary copy, retaining line arguments.
        env = dict(os.environ, SUDO_EDITOR=shlex.join(args))
        command('sudoedit', '--', target, env=env)


def edit():
    relative = choose(files(config_dir()), 'Choose a configuration file · Ctrl+C to exit')
    open_editor(relative)


def find(query=''):
    query = query or prompt('Find literal text in configuration files')
    result = subprocess.run(['rg', '--json', '--fixed-strings', '--glob', '!.git/**',
                             '--glob', '!result*', '--glob', '!*.swp', '--', query, '.'],
                            cwd=config_dir(), text=True, capture_output=True)
    if result.returncode not in (0, 1):
        raise RuntimeError(result.stderr.strip())
    matches = {}
    for raw in result.stdout.splitlines():
        event = json.loads(raw)
        if event['type'] != 'match':
            continue
        data = event['data']
        if 'text' not in data['path']:
            continue
        relative, line = data['path']['text'], data['line_number']
        text = data['lines'].get('text', '(binary match)').strip()
        label = f'{len(matches) + 1}. {relative.removeprefix("./")}:{line}: {text}'
        matches[label] = (relative, line)
    if not matches:
        message('No matches found.')
        return
    selected = choose(matches, 'Choose a match · Ctrl+C to exit')
    open_editor(*matches[selected])


def build_mode(mode):
    command('sudo', 'nixos-rebuild', mode, '--flake', flake())
    message('Configuration active until reboot; the boot default is unchanged.' if mode == 'test'
            else 'Configuration prepared for the next boot. No reboot was requested.')


def changes():
    if not shutil.which('nvd'):
        raise RuntimeError('nvd is required; install the updated packages.nix first.')
    with tempfile.TemporaryDirectory(prefix='nixos-changes-') as tmp:
        target = Path(tmp) / 'system'
        command('nix', 'build', f'{flake()}.config.system.build.toplevel', '--out-link', target,
                '--no-write-lock-file')
        comparison = command('nvd', 'diff', '/run/current-system', target, capture=True)
        pager(comparison)


def rollback():
    output = command('nix-env', '--list-generations', '--profile',
                     '/nix/var/nix/profiles/system', capture=True)
    rows = [line for line in output.splitlines() if line.strip()]
    current = next((i for i, line in enumerate(rows) if '(current)' in line), None)
    if current is None or current == 0:
        raise RuntimeError('No previous system generation is available.')
    previous = rows[current - 1].strip()
    message(f'Previous system generation: {previous}')
    message('Rollback changes the running system and boot default, leaving source files unchanged.')
    confirm('Switch to this previous generation?')
    command('sudo', 'nixos-rebuild', 'switch', '--rollback')


def installable(value):
    if not value or value.startswith('-') or '\n' in value or '\r' in value:
        raise RuntimeError(f'Invalid package/installable: {value!r}')
    if any(c in value for c in ':#/') or value.startswith('.'):
        return value
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.-]*', value):
        raise RuntimeError(f'Invalid package attribute: {value!r}')
    return f'nixpkgs#{value}'


def run_package(*args):
    if not args or not args[0]:
        args = shlex.split(prompt('Package or flake installable to run (and arguments)'))
    if not args:
        raise Cancelled
    package, *forwarded = args
    command('nix', 'run', installable(package), '--', *forwarded)


def shell(*args):
    packages = args or shlex.split(prompt('Packages for a temporary shell (space-separated)'))
    if not packages:
        raise Cancelled
    command('nix', 'shell', *(installable(pkg) for pkg in packages))


def why(query=''):
    closure = command('nix-store', '--query', '--requisites', '/run/current-system', capture=True)
    selected = choose(sorted(closure.splitlines()), 'Choose a system dependency · Ctrl+C to exit',
                      value=query)
    pager(command('nix', 'why-depends', '/run/current-system', selected, capture=True))


def doctor():
    problems = 0
    def report(ok, label):
        nonlocal problems
        problems += not ok
        message(f'{"✓" if ok else "✗"} {label}', error=not ok)
    for tool in ('gum', 'nix', 'nixos-rebuild', 'nvd', 'rg', 'nmcli', 'bluetoothctl'):
        report(bool(shutil.which(tool)), f'Tool: {tool}')
    for tool in ('just', 'hx', 'yazi', 'wl-copy', 'hyperfine', 'ollama', 'curl'):
        if not shutil.which(tool):
            message(f'– Optional tool missing: {tool} (some menu actions will not work)')
    editor = editor_command()
    report(bool(editor and shutil.which(editor[0])), f'Editor: {shlex.join(editor) or "unset"}')
    failed = command('systemctl', '--failed', '--no-legend', '--plain', capture=True)
    report(not failed.strip(), 'System services' + (f'\n{failed.strip()}' if failed.strip() else ': no failures'))
    for path in ('/', '/nix', str(config_dir())):
        used = shutil.disk_usage(path)
        percent = used.used / used.total * 100
        report(percent < 90, f'Disk {path}: {percent:.1f}% used')
    try:
        state = command('nmcli', '--wait', '5', 'networking', 'connectivity', 'check',
                        capture=True, timeout=7).strip()
        report(state == 'full', f'Network connectivity: {state}')
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
        report(False, f'Network check: {error}')
    try:
        command('getent', 'ahosts', 'nixos.org', capture=True, timeout=5)
        report(True, 'DNS lookup: nixos.org')
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
        report(False, f'DNS lookup: {error}')
    if problems:
        raise RuntimeError(f'{problems} check(s) need attention; no repairs were made.')


def nm_fields(line):
    """Decode nmcli terse escaping, including literal colons and backslashes."""
    fields, part, escaped = [], '', False
    for char in line:
        if escaped:
            part += char
            escaped = False
        elif char == '\\':
            escaped = True
        elif char == ':':
            fields.append(part)
            part = ''
        else:
            part += char
    fields.append(part + ('\\' if escaped else ''))
    return fields


def wifi():
    output = command('nmcli', '--terse', '--fields', 'DEVICE,TYPE', 'device', 'status', capture=True)
    adapters = [row[0] for line in output.splitlines()
                if len(row := nm_fields(line)) == 2 and row[1] == 'wifi']
    adapter = choose(adapters, 'Choose Wi-Fi adapter · Ctrl+C to exit')
    while True:
        action = None
        try:
            action = choose(['Status', 'Scan / connect', 'Disconnect', 'Wi-Fi on', 'Wi-Fi off', 'Back'],
                            f'Wi-Fi: {adapter} (power toggles affect all adapters)', searchable=False)
            if action == 'Back':
                return
            if action == 'Status':
                pager(command('nmcli', 'device', 'show', adapter, capture=True))
            elif action == 'Scan / connect':
                output = command('nmcli', '--terse', '--escape', 'yes', '--fields',
                                 'BSSID,SSID,SIGNAL,SECURITY', 'device', 'wifi', 'list',
                                 'ifname', adapter, '--rescan', 'yes', capture=True)
                networks = {}
                for line in output.splitlines():
                    row = nm_fields(line)
                    if len(row) != 4:
                        continue
                    bssid, ssid, signal, security = row
                    if not re.fullmatch(r'(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}', bssid):
                        continue
                    networks[f'{len(networks)+1}. {ssid or "(hidden)"} · {signal}% · {security} · {bssid}'] = bssid
                network = choose(networks, 'Choose a network · Ctrl+C to go back')
                command('nmcli', '--ask', '--wait', '30', 'device', 'wifi', 'connect',
                        networks[network], 'ifname', adapter)
                message('Wi-Fi connected.')
            elif action == 'Disconnect':
                command('nmcli', 'device', 'disconnect', adapter)
                message('Wi-Fi disconnected.')
            else:
                command('nmcli', 'radio', 'wifi', 'on' if action == 'Wi-Fi on' else 'off')
        except Cancelled:
            # A cancelled action picker exits; a cancelled network picker goes back.
            if action != 'Scan / connect':
                return
            action = None
        except RuntimeError as error:
            message(str(error), error=True)


ANSI = re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]')
MAC = r'(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}'


class BluetoothSession:
    """Keep one bluetoothctl client so controller selection and discovery persist."""
    def __init__(self, address):
        self.scanning = False
        self.process = subprocess.Popen(['bluetoothctl', '--agent', 'KeyboardDisplay'],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT)
        try:
            self.send(f'select {address}\nversion')
            self.read_until(r'(?:^|\n)Version [^\n]+', timeout=10)
        except BaseException:
            self.close()
            raise

    def send(self, text):
        self.process.stdin.write((text + '\n').encode())
        self.process.stdin.flush()

    def read_until(self, pattern, timeout=15, interactive=False):
        output, deadline = '', time.monotonic() + timeout
        while time.monotonic() < deadline:
            streams = [self.process.stdout]
            if interactive and sys.stdin.isatty():
                streams.append(sys.stdin)
            ready, _, _ = select.select(streams, [], [], min(0.2, max(0, deadline-time.monotonic())))
            if sys.stdin in ready:
                answer = sys.stdin.readline()
                if not answer:
                    raise Cancelled
                self.send(answer.rstrip('\n'))
            if self.process.stdout in ready:
                data = os.read(self.process.stdout.fileno(), 65536)
                if not data:
                    raise RuntimeError('Bluetooth client exited unexpectedly.')
                text = data.decode(errors='replace')
                if interactive:
                    print(text, end='', flush=True)
                output += ANSI.sub('', text).replace('\r', '')
                if re.search(r'Failed|not available|not found|No default controller|Invalid command|org\.bluez\.Error', output, re.I):
                    raise RuntimeError(output.strip())
                if re.search(pattern, output, re.I):
                    return output
        raise RuntimeError('Bluetooth operation timed out.')

    def drain(self):
        """Discard output left over from earlier commands so it cannot match the next one."""
        while select.select([self.process.stdout], [], [], 0)[0]:
            if not os.read(self.process.stdout.fileno(), 65536):
                return

    def perform(self, text, success, interactive=False):
        self.drain()
        self.send(text)
        return self.read_until(success, timeout=60 if interactive else 15, interactive=interactive)

    def devices(self):
        self.drain()
        self.send('devices\nversion')
        output = self.read_until(r'(?:^|\n)Version [^\n]+')
        devices = {}
        for address, name in re.findall(rf'(?:^|\n)(?:\[.*?\]> )?Device ({MAC}) ([^\n]+)', output):
            devices[f'{name} · {address}'] = address
        return devices

    def close(self):
        if self.process.poll() is None:
            if self.scanning:
                try:
                    self.perform('scan off', r'Discovery stopped|Discovering: no')
                except (RuntimeError, BrokenPipeError):
                    pass
            try:
                self.send('quit')
                self.process.communicate(timeout=2)
            except (BrokenPipeError, subprocess.TimeoutExpired):
                self.process.kill()
                self.process.communicate()
        self.process.stdin.close()
        self.process.stdout.close()


def bluetooth():
    output = command('bluetoothctl', '--timeout', '5', 'list', capture=True, timeout=7)
    controllers = {f'{name} · {address}': address for address, name in
                   re.findall(rf'^Controller ({MAC}) (.+)$', ANSI.sub('', output), re.M)}
    address = controllers[choose(controllers, 'Choose Bluetooth controller · Ctrl+C to exit')]
    session = BluetoothSession(address)
    try:
        while True:
            action = None
            try:
                action = choose(['Status', 'Scan', 'Pair', 'Connect', 'Disconnect', 'Power on', 'Power off', 'Back'],
                                f'Bluetooth: {address}', searchable=False)
                if action == 'Back':
                    return
                if action == 'Status':
                    pager(command('bluetoothctl', '--timeout', '5', 'show', address, capture=True, timeout=7))
                elif action == 'Scan':
                    message('Scanning for 8 seconds; Ctrl+C stops scanning and exits.')
                    session.scanning = True
                    try:
                        session.perform('scan on', r'Discovery started|Discovering: yes')
                        time.sleep(8)
                    finally:
                        try:
                            session.perform('scan off', r'Discovery stopped|Discovering: no')
                            session.scanning = False
                        except RuntimeError:
                            pass  # close() retries; do not hide the original error
                    devices = session.devices()
                    pager('\n'.join(devices) or 'No devices found. Ensure the device is discoverable.')
                elif action in ('Power on', 'Power off'):
                    state = 'on' if action == 'Power on' else 'off'
                    session.perform(f'power {state}', rf'Changing power {state} succeeded')
                    message(f'Bluetooth power {state}.')
                else:
                    devices = session.devices()
                    selected = choose(devices, 'Choose device · Ctrl+C to go back')
                    mac = devices[selected]
                    expected = {'Pair': r'Pairing successful', 'Connect': r'Connection successful',
                                'Disconnect': r'Successful disconnected|Disconnection successful'}
                    session.perform(f'{action.lower()} {mac}', expected[action], interactive=action == 'Pair')
                    message(f'{action} completed.')
            except Cancelled:
                if action not in ('Pair', 'Connect', 'Disconnect'):
                    return
                action = None
            except RuntimeError as error:
                message(str(error), error=True)
    finally:
        session.close()


# ---------------------------------------------------------------------------
# packages.nix, overlays and pins
#
# Package references are evaluated against the configuration's locked inputs
# (the same nixpkgs that `just rebuild` uses), never the user's flake registry.

ATTR = re.compile(r'[A-Za-z_][A-Za-z0-9_\'-]*(?:\.[A-Za-z_][A-Za-z0-9_\'-]*)*')
NAME = re.compile(r'[A-Za-z_][A-Za-z0-9_-]*')
LIST_START = re.compile(r'environment\.systemPackages\s*=[^\[]*\[')
COMPLEX = re.compile(r'[(){}\[\]=;"$]')


def host():
    return os.environ.get('NIXOS_HOST', 'diller')


def packages_file():
    return Path(os.environ.get('NIXOS_PKGS_FILE') or config_dir() / 'packages.nix')


def overlays_dir():
    return config_dir() / 'overlays'


def code_of(line):
    return line.split('#', 1)[0]


def package_list(lines):
    """Return (start, end) line indexes of the environment.systemPackages brackets."""
    for start, line in enumerate(lines):
        match = LIST_START.search(code_of(line))
        if not match:
            continue
        depth = 0
        for end in range(start, len(lines)):
            code = code_of(lines[end])
            if end == start:
                code = code[match.end() - 1:]
            depth += code.count('[') - code.count(']')
            if depth <= 0:
                if end == start:
                    raise RuntimeError('A one-line environment.systemPackages list cannot be edited.')
                return start, end
        break
    raise RuntimeError(f'No environment.systemPackages list found in {packages_file()}.')


def entries(lines=None):
    """Plain package entries in the list; complex expressions are left alone."""
    lines = lines if lines is not None else packages_file().read_text().splitlines(keepends=True)
    start, end = package_list(lines)
    found = []
    for line in lines[start + 1:end]:
        code = code_of(line).strip()
        if code and not COMPLEX.search(code):
            found.extend(code.split())
    return found


def attribute(value):
    if not value or not ATTR.fullmatch(value):
        raise RuntimeError(f'Invalid package attribute: {value!r}')
    return value.removeprefix('pkgs.')


def reference(entry):
    """Installable for a packages.nix entry; None for entries that cannot be resolved."""
    attr = attribute(entry)
    if attr.startswith('inputs.'):
        return None
    if attr.startswith('stable.'):
        return f'stable#{attr.removeprefix("stable.")}'
    return f'{config_dir()}#nixosConfigurations.{host()}.pkgs.{attr}'


def evaluate(ref, attr, capture=True):
    return command('nix', 'eval', '--impure', '--inputs-from', config_dir(), '--raw',
                   f'{ref}.{attr}', capture=capture,
                   env=dict(os.environ, NIXPKGS_ALLOW_UNFREE='1'))


def write_config(path, text):
    """Replace a configuration file atomically, using sudo only when required."""
    path = Path(path)
    try:
        with tempfile.NamedTemporaryFile('w', dir=path.parent, prefix=f'.{path.name}.',
                                         delete=False) as handle:
            handle.write(text)
        staged = Path(handle.name)
        try:
            if path.exists():
                shutil.copymode(path, staged)
            else:
                staged.chmod(0o644)
            os.replace(staged, path)
        except BaseException:
            staged.unlink(missing_ok=True)
            raise
    except PermissionError:
        with tempfile.NamedTemporaryFile('w', prefix='nixos-manager-') as handle:
            handle.write(text)
            handle.flush()
            if path.exists():
                command('sudo', 'cp', '--', handle.name, path)
            else:
                command('sudo', 'install', '-D', '-m', '644', '--', handle.name, path)


def rebuild():
    command('sudo', 'nixos-rebuild', 'switch', '--flake', flake())


def add(*names):
    if not names:
        names = tuple(shlex.split(prompt('Packages to add (space-separated)')))
    path = packages_file()
    lines = path.read_text().splitlines(keepends=True)
    present, added = set(entries(lines)), []
    for name in names:
        attr = attribute(name)
        if attr in present or name in present:
            message(f'~ {name} is already in the configuration')
            continue
        ref = reference(attr)
        if ref:
            try:
                evaluate(ref, 'name')
            except RuntimeError:
                message(f'✗ {name} not found; try: just search {name.split(".")[-1]}', error=True)
                continue
        added.append(name)
        present.add(name)
    if not added:
        if len(added) < len(names):
            raise RuntimeError('No packages were added.')
        return
    start, end = package_list(lines)
    body = [line for line in lines[start + 1:end] if code_of(line).strip()]
    indent = (re.match(r'\s*', body[-1]).group() if body
              else re.match(r'\s*', lines[end]).group() + '  ')
    lines[end:end] = [f'{indent}{name}\n' for name in added]
    backup()
    write_config(path, ''.join(lines))
    for name in added:
        message(f'✓ added {name}')
    rebuild()


def remove(*names):
    if not names:
        names = tuple(choose(entries(), 'Select packages to remove · Tab selects', multiple=True))
    path = packages_file()
    lines = path.read_text().splitlines(keepends=True)
    start, end = package_list(lines)
    removed, missing = set(), []
    for name in names:
        attribute(name)
        for index in range(start + 1, end):
            line = lines[index]
            if line is None or COMPLEX.search(code_of(line)):
                continue
            code, _, comment = line.rstrip('\n').partition('#')
            tokens = code.split()
            if name not in tokens:
                continue
            tokens.remove(name)
            if tokens:
                indent = re.match(r'\s*', line).group()
                lines[index] = indent + ' '.join(tokens) + (f' #{comment}' if comment else '') + '\n'
            else:
                lines[index] = None
            removed.add(name)
            break
        else:
            missing.append(name)
    for name in missing:
        message(f'✗ {name} is not in {path.name}', error=True)
    if not removed:
        raise RuntimeError('No packages were removed.')
    backup()
    write_config(path, ''.join(line for line in lines if line is not None))
    for name in names:
        if name in removed:
            message(f'✓ removed {name}')
    rebuild()


def nix_string(value):
    return json.dumps(str(value)).replace('${', '\\${')


def broken():
    """Evaluate every plain package entry in one Nix call (per entry if that call fails)."""
    plain = [e for e in entries() if ATTR.fullmatch(e) and not e.startswith('inputs.')]
    skipped = [e for e in entries() if e not in plain]
    prelude = f'''
      let
        flake = builtins.getFlake ("path:" + {nix_string(config_dir())});
        pkgs = flake.nixosConfigurations.${{{nix_string(host())}}}.pkgs;
        stable = if flake.inputs ? stable then import flake.inputs.stable {{
          inherit (pkgs.stdenv.hostPlatform) system; config.allowUnfree = true; }} else {{ }};
        lib = pkgs.lib;
        check = path: let
          base = if builtins.head path == "stable" then stable else pkgs;
          rest = if builtins.elem (builtins.head path) [ "stable" "pkgs" ] then builtins.tail path else path;
          value = lib.attrByPath rest null base;
        in value != null && (builtins.tryEval (builtins.seq value.drvPath true)).value;
      in'''
    def path(entry):
        return '[ ' + ' '.join(nix_string(part) for part in attribute(entry).split('.')) + ' ]'
    message(f'Checking {len(plain)} packages…')
    batch = prelude + ' { ' + ' '.join(f'{nix_string(e)} = check {path(e)};' for e in plain) + ' }'
    result = subprocess.run(['nix', 'eval', '--impure', '--json', '--expr', batch],
                            text=True, capture_output=True)
    if result.returncode == 0:
        failed = [e for e, ok in json.loads(result.stdout).items() if not ok]
    else:
        message('Batch evaluation failed; checking packages one at a time…')
        failed = []
        for entry in plain:
            single = subprocess.run(['nix', 'eval', '--impure', '--json', '--expr',
                                     prelude + f' check {path(entry)}'],
                                    text=True, capture_output=True)
            if single.returncode or single.stdout.strip() != 'true':
                failed.append(entry)
    for entry in failed:
        message(f'✗ {entry}', error=True)
    for entry in skipped:
        message(f'– {entry} (flake input; checked by just changes)')
    if failed:
        raise RuntimeError(f'{len(failed)} package(s) are missing, broken, or fail to evaluate.')
    message(f'✓ all {len(plain)} packages evaluate')


def overlay_name(value):
    if not value or not NAME.fullmatch(value):
        raise RuntimeError(f'Only top-level nixpkgs packages can be overlaid or pinned, not {value!r} '
                           '(stable.* and nested attributes are not supported).')
    return value


def copy_tree(source, target):
    """Copy a store directory into the configuration as writable files."""
    try:
        target.mkdir(parents=True)
        for directory, _, names in os.walk(source):
            destination_dir = target / Path(directory).relative_to(source)
            destination_dir.mkdir(exist_ok=True)
            for name in names:
                shutil.copyfile(Path(directory) / name, destination_dir / name)
    except PermissionError:
        shutil.rmtree(target, ignore_errors=True)
        command('sudo', 'cp', '-rT', '--no-preserve=mode,ownership', '--', source, target)
        command('sudo', 'chown', '-R', f'{os.getuid()}:{os.getgid()}', '--', target)


def create_overlay(name):
    """Copy the package's nixpkgs source directory into overlays/<name>; return (file, line)."""
    target = overlays_dir() / name
    if target.is_symlink() or (target.exists() and not target.is_dir()):
        raise RuntimeError(f'{target} exists and is not a directory.')
    position = evaluate(reference(name), 'meta.position').strip()
    file_name, _, line = position.rpartition(':')
    source_file = Path(file_name)
    if target.is_dir():
        entry = target / ('package.nix' if (target / 'package.nix').exists() else 'default.nix')
        message(f'~ using existing overlay {entry.relative_to(config_dir())}')
        same = entry.name == source_file.name or source_file.name not in ('package.nix', 'default.nix')
        return entry, int(line) if line.isdigit() and same else None
    if not source_file.is_relative_to('/nix/store') or not source_file.is_file():
        raise RuntimeError(f'Cannot locate the nixpkgs source for {name} ({position or "no position"}).')
    source = source_file.parent
    if source.name in ('top-level', 'pkgs') or sum(1 for _ in source.rglob('*')) > 200:
        raise RuntimeError(f'The nixpkgs directory for {name} ({source}) is too large to copy; '
                           f'create overlays/{name}/package.nix by hand.')
    if source_file.name != 'package.nix' and (source / 'package.nix').exists():
        raise RuntimeError(f'{source} has both {source_file.name} and package.nix; copy it by hand.')
    backup()
    if not overlays_dir().exists():
        command('sudo', 'mkdir', '-p', '--', overlays_dir())
    copy_tree(source, target)
    if source_file.name != 'package.nix':
        write_config(target / 'package.nix', f'import ./{source_file.name}\n')
    message(f'✓ copied {source} to overlays/{name}')
    return target / source_file.name, int(line) if line.isdigit() else None


def overlay(name):
    name = overlay_name(name)
    if (overlays_dir() / name).is_dir():
        message(f'~ overlay for {name} already exists; edit it with: just list')
        return
    create_overlay(name)
    rebuild()


def edit_overlay(name):
    file, line = create_overlay(overlay_name(name))
    open_editor(file.relative_to(config_dir()).as_posix(), line)
    message('Rebuild with just rebuild (or review first with just changes).')


def unoverlay(name):
    target = overlays_dir() / overlay_name(name)
    if target.is_symlink() or not target.is_dir():
        raise RuntimeError(f'No overlay directory for {name}.')
    backup()
    try:
        shutil.rmtree(target)
    except PermissionError:
        command('sudo', 'rm', '-rf', '--', target)
    message(f'✓ overlay removed for {name}')
    rebuild()


def pins_file():
    return overlays_dir() / 'pins.json'


def load_pins():
    path = pins_file()
    return json.loads(path.read_text()) if path.exists() else {}


def pins():
    for name, pin in sorted(load_pins().items()):
        print(f'{name}\t{pin.get("version", "?")}\t{pin["rev"][:12]}')


def pin(name):
    name = overlay_name(name)
    current = load_pins()
    if name in current:
        message(f'~ {name} is already pinned to {current[name].get("version", current[name]["rev"])}')
        return
    lock = json.loads((config_dir() / 'flake.lock').read_text())
    node = lock['nodes'][lock['nodes'][lock['root']]['inputs']['nixpkgs']]['locked']
    if node.get('type') != 'github' or not node.get('narHash'):
        raise RuntimeError('Pinning needs a locked github: nixpkgs input in flake.lock.')
    version = evaluate(reference(name), 'version').strip()
    current[name] = {key: node[key] for key in ('type', 'owner', 'repo', 'rev', 'narHash')}
    current[name]['version'] = version
    backup()
    write_config(pins_file(), json.dumps(current, indent=2, sort_keys=True) + '\n')
    message(f'✓ pinned {name} {version} (nixpkgs {node["rev"][:12]})')
    rebuild()


def unpin(name):
    current = load_pins()
    if name not in current:
        raise RuntimeError(f'{name} is not pinned.')
    del current[name]
    backup()
    write_config(pins_file(), json.dumps(current, indent=2, sort_keys=True) + '\n')
    message(f'✓ unpinned {name}')
    rebuild()


def print_entries():
    print('\n'.join(entries()))


def print_reference(entry):
    ref = reference(entry)
    if not ref:
        raise RuntimeError(f'{entry} comes from a flake input; this action needs a nixpkgs package.')
    print(ref)


ACTIONS = {
    'doctor': doctor, 'try': lambda: build_mode('test'), 'boot': lambda: build_mode('boot'),
    'changes': changes, 'rollback': rollback, 'backup': backup, 'restore': restore,
    'edit': edit, 'find': find, 'run': run_package, 'shell': shell, 'why': why,
    'wifi': wifi, 'bluetooth': bluetooth,
    'add': add, 'remove': remove, 'broken': broken, 'packages': print_entries,
    'ref': print_reference, 'overlay': overlay, 'edit-overlay': edit_overlay,
    'unoverlay': unoverlay, 'pin': pin, 'unpin': unpin, 'pins': pins,
}


def main():
    try:
        if len(sys.argv) < 2 or sys.argv[1] not in ACTIONS:
            raise RuntimeError('Choose a supported command: ' + ', '.join(ACTIONS))
        ACTIONS[sys.argv[1]](*sys.argv[2:])
        return 0
    except (Cancelled, KeyboardInterrupt):
        return 0
    except (RuntimeError, OSError, ValueError, TypeError, subprocess.TimeoutExpired) as error:
        message(str(error), error=True)
        return 1


if __name__ == '__main__':
    sys.exit(main())
