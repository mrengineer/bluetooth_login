# bluetooth_login

Ubuntu 24.04+ · automatic screen locking when your own paired Bluetooth device disconnects.

This first version does not bypass the password, unlock the session, change PAM or require root. Bluetooth connection state is useful for deciding when to lock; it is not an authentication credential for unlocking. The normal Ubuntu login remains available, including when Bluetooth is unavailable.

## Быстрый старт

1. Подключите и доверенно спарьте своё устройство через штатные настройки Bluetooth Ubuntu. Устройство должно поддерживать устойчивое Bluetooth-соединение; просто рекламируемый BLE-адрес не считается присутствием.
2. Узнайте адрес своего устройства в настройках Bluetooth. Приведённый ниже адрес — вымышленный пример.
3. Проверьте состояние (ничего не блокирует):

```bash
python3 bluetooth_login.py --device AA:BB:CC:DD:EE:FF --once
```

4. Проверьте работу с вашим устройством без блокировки:

```bash
python3 bluetooth_login.py --device AA:BB:CC:DD:EE:FF --grace 20
```

Эта команда только показывает, когда программа запросила бы блокировку. Устройство должно сначала быть подключено. После отключения срабатывает задержка, чтобы краткие разрывы связи не блокировали компьютер. При возвращении никакой автоматической разблокировки не происходит.

5. После проверки запустите из терминала своего графического сеанса для реальной автоблокировки:

```bash
python3 bluetooth_login.py --device AA:BB:CC:DD:EE:FF --lock --grace 20
```

Не запускайте через sudo. Программа проверяет принадлежность локального графического сеанса текущему пользователю; если сеанс не определён, завершится с понятной ошибкой. Ctrl+C останавливает программу. Запрос блокировки делается один раз на уход и повторяется в случае ошибки; возвращение устройства заново активирует контроль. Bluetooth-подключение — приблизительный признак присутствия, а не доказательство личности. Не отключайте штатную автоблокировку Ubuntu.

Зависимости: Python 3.11+, `bluetoothctl` из BlueZ и `loginctl` из systemd; Ubuntu 24.04 поставляет необходимые компоненты в графической установке при наличии Bluetooth.

## Проверка

```bash
python3 -m unittest discover -s tests -v
```

Тесты используют подставные состояния и команды; реальный экран не блокируется. Для входа без набора пароля следует использовать поддерживаемый Ubuntu метод аутентификации с подтверждением пользователя (например, отпечаток пальца или подходящий аппаратный ключ), а не разблокировку по Bluetooth-адресу.

Документация: [BlueZ Device API](https://bluez.readthedocs.io/en/latest/device-api/), [Ubuntu systemd-logind](https://manpages.ubuntu.com/manpages/noble/man8/systemd-logind.8.html).
