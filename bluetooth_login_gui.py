#!/usr/bin/env python3
"""Native Ubuntu desktop UI. Diagnostic beacon mode; optional departure lock only."""
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import uuid
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gio, GLib, Gtk
from bluetooth_login import ADDRESS, valid_local_session, ANSI

ROOT = Path(__file__).resolve().parent
VERSION = '0.1.2'
MODES = ('BLE-маяк • диагностика', 'Спаренное устройство')
MARKER = 'X-Bluetooth-Login-Owned=true'


def resolve_session():
    candidate = os.environ.get('XDG_SESSION_ID', '')
    if candidate and valid_local_session(candidate):
        return candidate
    try:
        proc = subprocess.run(['loginctl', 'show-user', str(os.getuid()), '-p', 'Display', '--value'],
                              capture_output=True, text=True, timeout=4, check=False)
        candidate = proc.stdout.strip()
        if proc.returncode == 0 and candidate and valid_local_session(candidate):
            return candidate
    except (OSError, subprocess.TimeoutExpired):
        pass
    return ''


def make_command(mode, ident, grace, active_lock, session):
    if mode in (MODES[0], 'BLE маяк (тест)'):
        if active_lock:
            raise ValueError('Блокировка по BLE-маяку пока отключена: сначала проверяем устойчивость.')
        return [sys.executable, str(ROOT / 'beacon_probe.py'), '--uuid', str(uuid.UUID(ident)), '--continuous']
    if not ADDRESS.fullmatch(ident):
        raise ValueError('Введите адрес спаренного Bluetooth-устройства.')
    if not 5 <= grace <= 300:
        raise ValueError('Задержка должна быть от 5 до 300 секунд.')
    cmd = [sys.executable, str(ROOT / 'bluetooth_login.py'), '--device', ident, '--grace', str(grace)]
    if active_lock:
        if not session or not valid_local_session(session):
            raise ValueError('Не найден ваш локальный графический сеанс.')
        cmd += ['--lock', '--session', session]
    return cmd


def parse_paired_devices(output):
    devices = {}
    for line in ANSI.sub('', output).splitlines():
        parts = line.strip().split(maxsplit=2)
        if len(parts) == 3 and parts[0] == 'Device' and ADDRESS.fullmatch(parts[1]):
            devices[parts[1].upper()] = parts[2]
    return sorted(devices.items(), key=lambda item: (item[1].casefold(), item[0]))


def paired_devices():
    try:
        result = subprocess.run(['bluetoothctl', 'devices', 'Paired'],
                                capture_output=True, text=True, timeout=4, check=False)
        if result.returncode == 0:
            return parse_paired_devices(result.stdout)
    except (OSError, subprocess.TimeoutExpired):
        pass
    return []


def settings_path(config_home=None):
    return Path(config_home or os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'bluetooth-login' / 'settings.json'


def load_settings(config_home=None):
    try:
        data = json.loads(settings_path(config_home).read_text(encoding='utf-8'))
        mode = data.get('mode')
        ident = data.get('ident', '')
        if mode == MODES[0]:
            ident = str(uuid.UUID(ident))
        elif mode != MODES[1] or not ADDRESS.fullmatch(ident):
            return {}
        return {'mode': mode, 'ident': ident}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def save_settings(mode, ident, config_home=None):
    path = settings_path(config_home)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.settings-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump({'mode': mode, 'ident': ident}, stream)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)


def autostart_path(config_home=None):
    return Path(config_home or os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'autostart' / 'bluetooth-login.desktop'


def owned_entry(path):
    return path.is_file() and not path.is_symlink() and MARKER in path.read_text(encoding='utf-8').splitlines()


def autostart_enabled(config_home=None):
    return owned_entry(autostart_path(config_home))


def set_autostart(enabled, config_home=None, launcher=None):
    path = autostart_path(config_home)
    if path.exists() or path.is_symlink():
        if not owned_entry(path):
            raise ValueError('Уже существует чужой файл автозапуска; он оставлен без изменений.')
    if not enabled:
        if owned_entry(path): path.unlink()
        return
    executable = Path(launcher or (Path.home() / '.local/bin/bluetooth-login' if (Path.home() / '.local/bin/bluetooth-login').is_file() else '/usr/bin/bluetooth-login'))
    if not executable.is_file() or not os.access(executable, os.X_OK):
        raise ValueError('Сначала установите программу для текущего пользователя.')
    quoted = '"' + str(executable).replace('\\', '\\\\').replace('"', '\\"') + '"'
    path.parent.mkdir(parents=True, exist_ok=True)
    content = '[Desktop Entry]\nType=Application\nName=Bluetooth Login\nExec=' + quoted + '\nTerminal=false\n' + MARKER + '\n'
    fd, tmp = tempfile.mkstemp(prefix='.bluetooth-login-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream: stream.write(content)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)


def row_with_widget(group, title, subtitle, widget):
    row = Adw.ActionRow(title=title, subtitle=subtitle)
    widget.set_valign(Gtk.Align.CENTER)
    row.add_suffix(widget)
    group.add(row)
    return row


class App:
    def __init__(self, window):
        self.window = window
        self.queue = queue.Queue()
        self.process = None
        self.active_mode = None
        window.set_title('Bluetooth Login')
        window.set_default_size(660, 640)
        window.set_size_request(420, 440)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        window.set_content(outer)
        header = Adw.HeaderBar()
        head = Adw.WindowTitle(title='Bluetooth Login', subtitle='v' + VERSION)
        header.set_title_widget(head)
        outer.append(header)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        outer.append(scroll)
        clamp = Adw.Clamp(maximum_size=660, tightening_threshold=460)
        scroll.set_child(clamp)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=20, margin_bottom=24, margin_start=20, margin_end=20)
        clamp.set_child(content)
        hero = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        image = Gtk.Image.new_from_file(str(ROOT / 'icon.svg')); image.set_pixel_size(64); hero.append(image)
        hero_text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.CENTER, hexpand=True)
        title = Gtk.Label(label='Устройство рядом?', xalign=0);title.add_css_class('title-1');hero_text.append(title)
        self.status = Gtk.Label(label='Наблюдение выключено', xalign=0, wrap=True);self.status.add_css_class('dim-label');hero_text.append(self.status)
        self.rssi = Gtk.Label(label='RSSI —', xalign=0);self.rssi.add_css_class('numeric');hero_text.append(self.rssi);hero.append(hero_text);content.append(hero)
        group = Adw.PreferencesGroup(title='Присутствие', description='Настройте своё устройство; режим маяка пока является диагностическим.')
        content.append(group)
        self.mode = Adw.ComboRow(title='Источник сигнала', model=Gtk.StringList.new(list(MODES)))
        group.add(self.mode)
        self.ident = Gtk.Entry(placeholder_text='xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx', hexpand=True)
        self.ident_row = row_with_widget(group, 'Идентификатор', 'Service UUID вашего BLE-маяка', self.ident)
        self.devices = []
        self.device_pick = Adw.ComboRow(title='Спаренное устройство')
        group.add(self.device_pick)
        self.refresh_button = Gtk.Button(icon_name='view-refresh-symbolic', tooltip_text='Обновить список спаренных устройств')
        self.refresh_button.set_valign(Gtk.Align.CENTER)
        self.refresh_button.connect('clicked', self.refresh_devices)
        self.device_pick.add_suffix(self.refresh_button)
        self.grace = Gtk.SpinButton.new_with_range(5, 300, 1);self.grace.set_value(20)
        self.grace_row = row_with_widget(group, 'Задержка ухода, с', 'Не реагировать на краткий разрыв связи', self.grace)
        behavior = Adw.PreferencesGroup(title='Поведение')
        content.append(behavior)
        self.active_lock = Gtk.Switch()
        self.lockrow = row_with_widget(behavior, 'Автоблокировка', 'Только для спаренного устройства; разблокировка остаётся штатной', self.active_lock)
        self.lockrow.set_activatable_widget(self.active_lock)
        self.autostart = Gtk.Switch(active=autostart_enabled())
        self.autorow = row_with_widget(behavior, 'Автозапуск', 'Открыть приложение при входе; не включать блокировку автоматически', self.autostart)
        self.autorow.set_activatable_widget(self.autostart)
        self.autostart.connect('notify::active', self.change_autostart)
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.start_button = Gtk.Button(label='Начать проверку', hexpand=True);self.start_button.add_css_class('suggested-action');self.start_button.connect('clicked', self.start)
        self.stop_button = Gtk.Button(label='Стоп', sensitive=False);self.stop_button.connect('clicked', self.stop)
        actions.append(self.start_button); actions.append(self.stop_button); content.append(actions)
        foot = Gtk.Label(label='Никакой автоматической разблокировки по открытому Bluetooth-маяку. Штатный вход Ubuntu не меняется.', wrap=True, xalign=0);foot.add_css_class('dim-label');content.append(foot)
        self.mode.connect('notify::selected', self.update_mode)
        self.update_mode()
        window.connect('close-request', self.close)
        self.timer = GLib.timeout_add(100, self.drain)
        saved = load_settings()
        if saved:
            if saved['mode'] == MODES[0]:
                self.ident.set_text(saved['ident'])
                GLib.idle_add(self.restore_observation)
            else:
                self.mode.set_selected(1)
                for i, (address, _) in enumerate(self.devices):
                    if address == saved['ident']:
                        self.device_pick.set_selected(i)
                        GLib.idle_add(self.restore_observation)
                        break

    def restore_observation(self):
        self.active_lock.set_active(False)
        self.start()
        return False

    def mode_name(self):
        return MODES[self.mode.get_selected()]

    def refresh_devices(self, *_):
        selected = self.device_pick.get_selected()
        previous = self.devices[selected][0] if selected < len(self.devices) else None
        self.devices = paired_devices()
        labels = [f'{name} · {address[-5:]}' for address, name in self.devices]
        self.device_pick.set_model(Gtk.StringList.new(labels or ['Нет спаренных устройств']))
        if previous:
            for i, (address, _) in enumerate(self.devices):
                if address == previous:
                    self.device_pick.set_selected(i)
                    break
        self.device_pick.set_subtitle('Выберите устройство по имени' if self.devices else 'Сначала спарьте его в настройках Ubuntu')

    def update_mode(self, *_):
        beacon = self.mode_name() == MODES[0]
        self.ident_row.set_visible(beacon)
        self.device_pick.set_visible(not beacon)
        if not beacon: self.refresh_devices()
        if beacon: self.active_lock.set_active(False)
        self.active_lock.set_sensitive(not beacon)
        self.grace.set_sensitive(not beacon)
        self.start_button.set_label('Начать наблюдение')

    def change_autostart(self, *_):
        if getattr(self, '_autostart_reverting', False): return
        try:
            set_autostart(self.autostart.get_active())
            self.status.set_label('Автозапуск окна включён' if self.autostart.get_active() else 'Автозапуск выключен')
        except (OSError, ValueError) as exc:
            self._autostart_reverting = True
            self.autostart.set_active(autostart_enabled())
            self._autostart_reverting = False
            self.status.set_label(str(exc))

    def start(self, *_):
        if self.process is not None: return
        mode = self.mode_name()
        locking = self.active_lock.get_active()
        try:
            ident = self.ident.get_text().strip()
            if mode != MODES[0]:
                i = self.device_pick.get_selected()
                if i >= len(self.devices):
                    raise ValueError('Выберите спаренное устройство в списке.')
                ident = self.devices[i][0]
            cmd = make_command(mode, ident, self.grace.get_value(), locking, resolve_session() if locking else '')
            save_settings(mode, ident)
        except (ValueError, OSError) as exc:
            self.status.set_label(str(exc)); return
        if locking:
            dialog = Adw.MessageDialog.new(self.window, 'Включить автоблокировку?', 'Экран будет блокироваться при уходе. Разблокировка останется штатной.')
            dialog.add_response('cancel', 'Отмена');dialog.add_response('ok', 'Включить');dialog.set_default_response('cancel');dialog.set_close_response('cancel')
            dialog.connect('response', lambda _d, res: self.launch(mode, cmd) if res == 'ok' else None)
            dialog.present()
        else:
            self.launch(mode, cmd)

    def launch(self, mode, cmd):
        if self.process is not None: return
        try:
            self.process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        except OSError as exc:
            self.status.set_label(str(exc)); return
        self.active_mode = mode
        self.start_button.set_sensitive(False);self.stop_button.set_sensitive(True)
        self.mode.set_sensitive(False);self.ident.set_sensitive(False);self.device_pick.set_sensitive(False)
        self.status.set_label('Проверяем…');self.rssi.set_label('RSSI —')
        threading.Thread(target=self.worker, args=(self.process,), daemon=True).start()

    def worker(self, process):
        for line in process.stdout: self.queue.put(('line', line.strip()))
        self.queue.put(('done', process.wait()))

    def drain(self):
        try:
            while True:
                kind, value = self.queue.get_nowait()
                if kind == 'done':
                    self.process = None
                    self.start_button.set_sensitive(True);self.stop_button.set_sensitive(False)
                    self.mode.set_sensitive(True);self.ident.set_sensitive(True);self.device_pick.set_sensitive(True)
                elif self.active_mode == MODES[0]:
                    try:
                        result = json.loads(value)
                        if result['state'] == 'observed':
                            trend = {'approaching': 'приближение', 'departing': 'удаление', 'stable': 'стабильно', 'insufficient': 'мало измерений'}.get(result.get('direction'), 'мало измерений')
                            self.status.set_label(f"Маяк обнаружен · {result['fresh_reports']} свежих событий · {trend}")
                            self.rssi.set_label(f"RSSI {result['last_rssi_dbm']} dBm")
                        elif result['state'] == 'not_observed':
                            self.status.set_label('Нет свежих RSSI · положение неизвестно')
                            self.rssi.set_label('RSSI —')
                        else: self.status.set_label('Ошибка: ' + result.get('reason', ''))
                    except (ValueError, KeyError): self.status.set_label(value)
                else: self.status.set_label(value)
        except queue.Empty:
            pass
        return True

    def stop(self, *_):
        if self.process is not None and self.process.poll() is None: self.process.terminate()
        self.status.set_label('Остановлено')

    def close(self, *_):
        self.stop()
        GLib.source_remove(self.timer)
        return False


def main():
    application = Adw.Application(application_id='com.github.mrengineer.BluetoothLogin', flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
    def activate(app):
        window = app.get_active_window()
        if window is None:
            window = Adw.ApplicationWindow(application=app)
            window.controller = App(window)
        window.present()
    application.connect('activate', activate)
    return application.run([])


if __name__ == '__main__':
    raise SystemExit(main())
