"""Verify platform dispatch and lock protection without changing the desktop."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))


class Integration(unittest.TestCase):
    def test_release_bundle_contains_runtime_and_installer_without_checkout(self):
        from plugin_files import copy_plugin
        with tempfile.TemporaryDirectory(prefix='lucas-native-bundle-') as directory:
            scratch = Path(directory)
            source = scratch / 'source'
            copy_plugin(ROOT, source)
            (source / 'scripts').mkdir()
            for name in ['build-omarchy-native.sh', 'install-omarchy-native.py', 'plugin_files.py']:
                (source / 'scripts' / name).write_bytes((ROOT / 'scripts' / name).read_bytes())
            backend = source / 'target/release/lucas-translate-omarchy-backend'
            backend.parent.mkdir(parents=True)
            backend.write_text('#!/bin/sh\nexit 0\n')
            tools = scratch / 'tools'
            tools.mkdir()
            # Packaging is real; compilation and host architecture are isolated fixtures.
            for name, body in [('cargo', 'exit 0'), ('uname', 'case "$1" in -s) echo Linux;; -m) echo x86_64;; esac')]:
                path = tools / name
                path.write_text('#!/bin/sh\n' + body + '\n')
                path.chmod(0o755)
            subprocess.run(['bash', str(source / 'scripts/build-omarchy-native.sh')], check=True,
                           stdout=subprocess.PIPE, text=True,
                           env=dict(os.environ, PATH=str(tools) + os.pathsep + os.environ['PATH']))
            version = json.loads((ROOT / 'manifest.json').read_text())['version']
            archive = source / f'dist/lucas-translate-omarchy-{version}-x86_64.tar.gz'
            with tarfile.open(archive) as bundle:
                names = {member.name for member in bundle.getmembers()}
                prefix = 'lucas-translate-omarchy/'
                for name in ['manifest.json', 'qml/Panel.qml', 'assets/logos/youdao.png', 'assets/lucas-translate.png',
                             'assets/icons/papercraft/lucas-translate.svg.tpl', 'assets/icons/arcade/lucas-translate.svg.tpl',
                             'runtime/backend.sh', 'runtime/shortcuts.lua', 'scripts/install-omarchy-native.py',
                             'scripts/plugin_files.py', 'docs/MIGRATION.md', 'bin/lucas-translate-omarchy-backend']:
                    self.assertIn(prefix + name, names)
                for name in ['omarchy', 'crates', 'tests', '.git']:
                    self.assertFalse(any(path.startswith(prefix + name + '/') for path in names))
                self.assertTrue(bundle.getmember(prefix + 'bin/lucas-translate-omarchy-backend').mode & 0o111)
                bundle.extractall(scratch / 'extracted', filter='data')
            staged = scratch / 'staged'
            extracted = scratch / 'extracted/lucas-translate-omarchy'
            copy_plugin(extracted, staged)
            for path in staged.rglob('*'):
                if path.is_file():
                    self.assertEqual(path.read_bytes(), (ROOT / path.relative_to(staged)).read_bytes())
            subprocess.run([sys.executable, str(extracted / 'scripts/install-omarchy-native.py'), '--help'],
                           check=True, stdout=subprocess.PIPE, text=True)
            self.installer_fixture(installer_root=extracted, themed_icons=True)

    def test_selection_launcher_pins_source_without_window_title(self):
        with tempfile.TemporaryDirectory(prefix='lucas-selection-launch-') as directory:
            tools=Path(directory)
            source={'address':'0xabc','pid':123,'class':'chrome-test','title':'private title omitted'}
            hyprctl=tools/'hyprctl';hyprctl.write_text('#!/usr/bin/env python3\nimport json\nprint('+repr(json.dumps(source))+')\n');hyprctl.chmod(0o755)
            shell=tools/'omarchy-shell';shell.write_text('#!/usr/bin/env python3\nimport json,sys\nprint(json.dumps(sys.argv[1:]))\n');shell.chmod(0o755)
            environment=dict(os.environ,PATH=str(tools)+os.pathsep+os.environ['PATH'])
            result=subprocess.run(['bash',str(ROOT/'runtime/launch.sh'),'--selection'],capture_output=True,text=True,env=environment,check=True)
            arguments=json.loads(result.stdout)
            self.assertEqual(arguments[:3],['shell','summon','lucas.translate'])
            self.assertEqual(json.loads(arguments[3]),{'action':'selection','source':{key:source[key] for key in ['address','pid','class']}})

    def installer_fixture(self, failure=None, initially_installed=True, stale_ui=False, installer_root=ROOT,
                          custom_data=False, linked_icon=False, without_shortcuts=False, concurrent_user_edits=False,
                          themed_icons=False, existing_icon=None):
        """Run the actual transaction with every Shell/Hyprland command intercepted."""
        spec = importlib.util.spec_from_file_location('native_installer', installer_root / 'scripts/install-omarchy-native.py')
        installer = importlib.util.module_from_spec(spec); spec.loader.exec_module(installer)
        with tempfile.TemporaryDirectory(prefix='lucas-native-install-transaction-') as directory:
            scratch = Path(directory); home = scratch / 'home'; home.mkdir()
            config = home / '.config'; destination = home / '.local/bin'; destination.mkdir(parents=True)
            data = home / ('custom data' if custom_data else '.local/share')
            desktop = data / 'applications/lucas-translate.desktop'
            icon = data / 'icons/hicolor/256x256/apps/lucas-translate.png'
            runtime = scratch / 'runtime/shell/Ui'; runtime.mkdir(parents=True); (runtime / 'BorderSurface.qml').write_text('fixture')
            renderer = runtime.parents[1] / 'bin/omarchy-theme-set-icons'
            icon_sets = home / '.config/omarchy/icons'
            icon_sets_names = ('papercraft', 'arcade')
            if themed_icons:
                renderer.parent.mkdir()
                renderer.write_text('#!/bin/sh\nexit 0\n')
                renderer.chmod(0o755)
            if existing_icon:
                papercraft = icon_sets / 'papercraft'
                papercraft.mkdir(parents=True)
                (papercraft / existing_icon).write_text('existing user content')
            binary = scratch / 'backend'; binary.write_text('#!/bin/sh\nexit 0\n'); binary.chmod(0o755)
            target = config / 'omarchy/plugins/lucas.translate'
            shell_json = config / 'omarchy/shell.json'
            hyprland_lua = config / 'hypr/hyprland.lua'
            owned_paths = [(target, 'plugin'), (destination / 'lucas-translate-omarchy-backend', 'backend'),
                           (destination / 'lucas-translate-native', 'launcher'), (desktop, 'desktop'), (icon, 'icon'),
                           (destination / 'lucas-translate', 'dispatch')]
            shortcut_paths = [(config / 'hypr/lucas-translate.lua', 'lucas-translate.lua'),
                              (config / 'hypr/lucas-translate-shortcuts.json', 'shortcuts.json')]
            paths = owned_paths + [(shell_json, 'shell.json'), (hyprland_lua, 'hyprland.lua')] + shortcut_paths
            if initially_installed:
                for path, name in paths:
                    if name == 'plugin':
                        path.mkdir(parents=True); (path / 'sentinel').write_text('old plugin')
                    elif name == 'hyprland.lua':
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_text('original hyprland.lua\n' + installer.HYPR_INCLUDE + '\n')
                    else:
                        path.parent.mkdir(parents=True, exist_ok=True); path.write_text('original ' + name)
            else:
                (config / 'omarchy').mkdir(parents=True); shell_json.write_text('{"other":"value"}')
                (config / 'hypr').mkdir(parents=True); hyprland_lua.write_text('original hyprland.lua\n')
            if linked_icon:
                original_icon = icon.with_name('custom.png')
                icon.rename(original_icon)
                icon.symlink_to(original_icon.name)
            previous = {name: ('old plugin' if name == 'plugin' else path.read_text()) for path, name in paths if path.exists()}
            rescanned = False; listed_after_rescan = 0; calls = []; restarted = False
            enabled_history = []
            def run(*arguments, **options):
                nonlocal rescanned, listed_after_rescan, restarted
                calls.append(arguments)
                output = 'ok'
                if arguments[:3] == ('omarchy-shell', 'shell', 'setPluginEnabled'):
                    enabled_history.append(arguments[-1])
                    if concurrent_user_edits:
                        shell_json.write_text('{"other":"user-edited-after-backup"}')
                    if arguments[-1] == 'true' and failure == 'enable': output = 'refused'
                if arguments[:3] == ('omarchy-shell', 'shell', 'rescanPlugins'):
                    rescanned = True
                    if failure == 'rescan':
                        raise subprocess.CalledProcessError(1, arguments)
                if arguments[:3] == ('omarchy', 'plugin', 'validate') and failure == 'validate':
                    raise subprocess.CalledProcessError(1, arguments)
                if arguments[:3] == ('omarchy', 'plugin', 'validate'):
                    plugin = Path(arguments[3])
                    manifest = json.loads((plugin / 'manifest.json').read_text())
                    for entry in manifest['entryPoints'].values():
                        self.assertTrue((plugin / entry).is_file(), entry)
                if arguments[:3] == ('omarchy-shell', 'shell', 'listPlugins'):
                    if not rescanned:
                        output = json.dumps([{'id':'lucas.translate', 'enabled':True}] if initially_installed else [])
                    else:
                        listed_after_rescan += 1
                        output = 'not json' if failure == 'discover' else json.dumps([{'id':'lucas.translate', 'enabled':not (failure == 'final' and listed_after_rescan > 1)}])
                if arguments[:3] == ('omarchy-shell', 'shell', 'call'):
                    output = 'ready'
                    if arguments[-1] == 'revision':
                        output = 'old cached UI' if failure == 'revision' or (stale_ui and not restarted) else json.loads((target / 'qml/BuildInfo.js').read_text().split('=', 1)[1])
                if arguments[:3] == ('omarchy', 'restart', 'shell'): restarted = True
                if arguments[0] == 'python3' and arguments[1].endswith('runtime/shortcuts.py'):
                    (config / 'hypr/lucas-translate.lua').write_text('new shortcuts')
                    (config / 'hypr/lucas-translate-shortcuts.json').write_text('{"new":true}')
                    if installer.HYPR_INCLUDE not in hyprland_lua.read_text():
                        hyprland_lua.write_text(hyprland_lua.read_text().rstrip() + '\n\n' + installer.HYPR_COMMENT + '\n' + installer.HYPR_INCLUDE + '\n')
                    if concurrent_user_edits:
                        hyprland_lua.write_text(hyprland_lua.read_text() + '-- independent user bind\n')
                if arguments[:2] == ('hyprctl', 'configerrors'): output = 'invalid config' if failure == 'shortcuts' else ''
                if arguments == (str(renderer),):
                    self.assertEqual(options['env']['XDG_DATA_HOME'], str(data))
                    self.assertGreater(listed_after_rescan, 1)
                return subprocess.CompletedProcess(arguments, 0, stdout=output, stderr='')
            environment = dict(HOME=str(home),XDG_CONFIG_HOME=str(config),XDG_DATA_HOME=str(data) if custom_data else '',
                               XDG_STATE_HOME=str(home / '.local/state'),OMARCHY_PATH=str(runtime.parents[1]))
            argv = ['installer','--binary',str(binary)] + (['--without-shortcuts'] if without_shortcuts else [])
            with patch.dict(os.environ, environment), patch.object(installer, 'run', side_effect=run), \
                 patch.object(installer, 'require_unlocked'), patch.object(installer.os, 'geteuid', return_value=1000), \
                 patch('sys.argv', argv):
                if failure:
                    if concurrent_user_edits and without_shortcuts:
                        hyprland_lua.write_text(hyprland_lua.read_text() + '-- user edit under without-shortcuts\n')
                    with self.assertRaises((RuntimeError,subprocess.CalledProcessError,json.JSONDecodeError)):
                        installer.main()
                    for path, name in owned_paths + shortcut_paths:
                        if name in previous:
                            self.assertTrue(path.exists(), name)
                            self.assertEqual((path / 'sentinel').read_text() if name == 'plugin' else path.read_text(), previous[name])
                        else:
                            self.assertFalse(path.exists(), name)
                    if concurrent_user_edits:
                        self.assertEqual(shell_json.read_text(), '{"other":"user-edited-after-backup"}')
                        if without_shortcuts:
                            self.assertIn('-- user edit under without-shortcuts', hyprland_lua.read_text())
                            self.assertFalse(any(c[:2] == ('hyprctl', 'reload') for c in calls))
                        else:
                            self.assertIn('-- independent user bind', hyprland_lua.read_text())
                            if not initially_installed:
                                self.assertNotIn(installer.HYPR_INCLUDE, hyprland_lua.read_text())
                    if failure != 'validate' and failure != 'rescan':
                        self.assertEqual(enabled_history[-1], 'true' if initially_installed else 'false')
                    if linked_icon:
                        self.assertEqual(icon.readlink(), Path(original_icon.name))
                        self.assertEqual(original_icon.read_text(), 'original icon')
                    self.assertFalse(icon_sets.exists())
                    self.assertNotIn((str(renderer),), calls)
                else:
                    installer.main()
                    self.assertTrue((target / 'manifest.json').is_file())
                    self.assertEqual((destination / 'lucas-translate-omarchy-backend').read_text(), binary.read_text())
                    self.assertTrue({'tests', 'crates', '.git', '.github', 'dist'}.isdisjoint(value.name for value in target.iterdir()))
                    self.assertFalse((target / 'scripts').exists())
                    self.assertEqual({value.name for value in (target / 'runtime').iterdir()}, {'backend.sh', 'dispatch.sh', 'launch.sh', 'shortcuts.py', 'shortcuts.lua'})
                    backups = list((home / '.local/state/lucas-translate-omarchy/install-backups').iterdir())
                    self.assertEqual(len(backups), 1)
                    if not without_shortcuts:
                        self.assertIn('original hyprland.lua', (backups[0] / 'hyprland.lua').read_text())
                    else:
                        self.assertFalse((backups[0] / 'hyprland.lua').exists())
                    icon_value = str(icon) if custom_data and not themed_icons else 'lucas-translate'
                    self.assertIn(f'Icon={icon_value}', desktop.read_text().splitlines())
                    self.assertEqual(icon.read_bytes(), (ROOT / 'assets/lucas-translate.png').read_bytes())
                    if themed_icons:
                        self.assertEqual(calls.count((str(renderer),)), 1)
                        for name in icon_sets_names:
                            template = icon_sets / name / 'lucas-translate.svg.tpl'
                            if name == 'papercraft' and existing_icon:
                                self.assertEqual((template.parent / existing_icon).read_text(), 'existing user content')
                                if existing_icon != template.name:
                                    self.assertFalse(template.exists())
                            else:
                                self.assertEqual(template.read_bytes(),
                                                 (ROOT / 'assets/icons' / name / template.name).read_bytes())
                    else:
                        self.assertFalse(icon_sets.exists())
                    if initially_installed:
                        self.assertEqual((backups[0] / 'icon').read_text(), 'original icon')
                    else:
                        self.assertFalse((backups[0] / 'icon').exists())
                self.assertTrue(all(str(home) in str(path) for path, _ in paths))
                self.assertEqual(restarted, stale_ui or failure == 'revision')

    def test_installer_success_preserves_backup_and_excludes_fixtures(self):
        self.installer_fixture()

    def test_installer_first_install_uses_custom_xdg_data_home(self):
        self.installer_fixture(initially_installed=False, custom_data=True)

    def test_themed_icon_resolves_by_name_with_custom_xdg_data_home(self):
        self.installer_fixture(initially_installed=False, themed_icons=True, custom_data=True)

    def test_installer_keeps_user_and_git_managed_icon_sets(self):
        for existing_icon in ('lucas-translate.svg', 'lucas-translate.svg.tpl', '.git'):
            with self.subTest(existing_icon=existing_icon):
                self.installer_fixture(themed_icons=True, existing_icon=existing_icon)

    def test_installer_failure_leaves_icon_sets_untouched(self):
        self.installer_fixture('final', initially_installed=False, themed_icons=True)

    def test_installer_restarts_shell_when_ready_panel_has_stale_qml(self):
        self.installer_fixture(stale_ui=True)

    def test_installer_rejects_stale_ui_even_after_restart(self):
        self.installer_fixture('revision')

    def test_installed_revision_changes_with_ui_and_backend(self):
        spec = importlib.util.spec_from_file_location('native_installer', ROOT / 'scripts/install-omarchy-native.py')
        installer = importlib.util.module_from_spec(spec); spec.loader.exec_module(installer)
        with tempfile.TemporaryDirectory() as directory:
            staging = Path(directory) / 'plugin'; (staging / 'qml').mkdir(parents=True)
            ui = staging / 'qml/Panel.qml'; ui.write_text('old UI')
            binary = Path(directory) / 'backend'; binary.write_bytes(b'old backend')
            first = installer.stamp_revision(staging, binary)
            self.assertEqual(first, installer.stamp_revision(staging, binary))
            ui.write_text('new UI')
            second = installer.stamp_revision(staging, binary)
            self.assertNotEqual(first, second)
            binary.write_bytes(b'new backend')
            self.assertNotEqual(second, installer.stamp_revision(staging, binary))

    def test_installer_rolls_back_existing_resources_at_each_failure(self):
        for failure in ['validate','rescan','discover','enable','shortcuts','final']:
            with self.subTest(failure=failure): self.installer_fixture(failure)

    def test_installer_rolls_back_first_install_without_leaving_managed_files(self):
        self.installer_fixture('final', initially_installed=False)

    def test_installer_rolls_back_linked_icon_without_writing_through_it(self):
        self.installer_fixture('final', linked_icon=True)

    def test_installer_rollback_preserves_independent_user_edits_to_shared_configs(self):
        self.installer_fixture('final', initially_installed=False, concurrent_user_edits=True)
        self.installer_fixture('final', initially_installed=True, without_shortcuts=True, concurrent_user_edits=True)

    def test_launcher_dispatch_is_limited_to_omarchy_sessions(self):
        with tempfile.TemporaryDirectory(prefix='lucas-native-dispatch-test-') as directory:
            shell = Path(directory) / 'omarchy/shell'
            shell.mkdir(parents=True)
            (shell / 'shell.qml').write_text('')
            tools = Path(directory) / 'bin'
            tools.mkdir()
            ipc = tools / 'omarchy-shell'
            ipc.write_text('#!/usr/bin/env bash\n[[ "$*" == "shell ping" ]] || exit 2\nexit "${NATIVE_TEST_SHELL_STATUS:-0}"\n')
            ipc.chmod(0o755)
            environment = dict(os.environ, HOME=directory, PATH=str(tools) + os.pathsep + os.environ['PATH'])
            # Intercept exec so neither native nor Tauri opens a real window.
            wrapper = 'exec() { printf "exec\\0"; printf "%s\\0" "$@"; exit 0; }; export -f exec; bash "$@"'
            arguments = ['--selection', 'quotes " and $(literal)']
            desktop = next((path for path in ['/usr/bin/lucas-translate', '/usr/local/bin/lucas-translate']
                            if os.access(path, os.X_OK)), None)
            for hyprland, omarchy, shell_status, native in [
                ('instance', str(shell.parent), '0', True),
                ('instance', str(shell.parent), '1', False),
                ('', str(shell.parent), '0', False),
                ('instance', '', '0', False),
                ('instance', directory, '0', False),
                ('', '', '0', False),
            ]:
                with self.subTest(hyprland=hyprland, omarchy=omarchy):
                    result = subprocess.run(['bash', '-c', wrapper, 'test', str(ROOT / 'runtime/dispatch.sh'), *arguments],
                        capture_output=True, env=dict(environment, HYPRLAND_INSTANCE_SIGNATURE=hyprland, OMARCHY_PATH=omarchy,
                                                      NATIVE_TEST_SHELL_STATUS=shell_status))
                    if native or desktop:
                        self.assertEqual(result.returncode, 0, result.stderr)
                        expected = str(Path(directory) / '.local/bin/lucas-translate-native') if native else desktop
                        self.assertEqual(result.stdout.decode().split('\0')[:-1], ['exec', expected, *arguments])
                    else:
                        self.assertEqual(result.returncode, 1)
                        self.assertEqual(result.stdout, b'')

    def test_installer_refuses_locked_or_unknown_lock_state(self):
        spec = importlib.util.spec_from_file_location('native_installer', ROOT / 'scripts/install-omarchy-native.py')
        installer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(installer)
        for code, state in [(0, 'true\n'), (1, ''), (0, 'unknown\n')]:
            with self.subTest(code=code, state=state), patch.object(installer.subprocess, 'run',
                    return_value=subprocess.CompletedProcess([], code, stdout=state, stderr='')):
                with self.assertRaises(RuntimeError):
                    installer.require_unlocked()
        with patch.object(installer.subprocess, 'run',
                return_value=subprocess.CompletedProcess([], 0, stdout='false\n', stderr='')), \
                patch.object(installer, 'run', return_value=subprocess.CompletedProcess([], 0, stdout='[{"disabled":false}]', stderr='')):
            installer.require_unlocked()
        with patch.object(installer.subprocess, 'run',
                return_value=subprocess.CompletedProcess([], 0, stdout='false\n', stderr='')), \
                patch.object(installer, 'run', return_value=subprocess.CompletedProcess([], 0, stdout='[]', stderr='')):
            with self.assertRaises(RuntimeError):
                installer.require_unlocked()


if __name__ == '__main__':
    unittest.main()
