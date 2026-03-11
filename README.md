# Brakirator

Монитор параметров Siemens S7-1200 с графиком, экспортом в PDF и собственным установщиком.

Приложение работает с `Siemens S7-1200` через `S7 Communication` поверх `ISO-on-TCP (RFC 1006)` на встроенном сетевом интерфейсе CPU. Для подключения используется `TCP port 102`.

## Возможности

- Подключение к `Siemens S7-1200` по Ethernet
- Настройка `IP`, `Rack`, `Slot`, `Port`, `DB`, количества тегов
- Чтение массива значений `Real` из блока `DB`
- График значений в окне приложения
- Адаптивное масштабирование подписей и значений на графике
- Экспорт текущего графика в `PDF`
- Открытие папки с PDF-отчетами из интерфейса
- Журнал событий и ошибок
- Сохранение настроек в `plc_config.json`
- Собственный установщик `BrakiratorSetup.exe`
- Удаление установленной программы прямо из установщика

## Какой протокол используется

Для этой программы нужен не отдельный "протокол S7-1200" и не `PROFINET IO`.

Используется стек:

`PROFINET interface -> ISO-on-TCP (TCP 102) -> S7 Communication`

Практические параметры:

- `IP address`: адрес CPU
- `TCP port`: `102`
- `Rack`: обычно `0`
- `Slot`: обычно `1` для `S7-1200`
- Доступ к данным: чтение `DB`

## Что нужно настроить в TIA Portal

На CPU:

1. Открыть `CPU -> Properties -> Protection`.
2. Включить `Permit access with PUT/GET communication`.
3. Загрузить конфигурацию в ПЛК.

Для блока данных:

1. Создать `DB`, например `DB1`.
2. Отключить `Optimized block access`.
3. Использовать `Standard access`.
4. Разместить значения `Real` подряд по адресам `0.0`, `4.0`, `8.0` и далее.

Пример:

| Смещение | Тип | Имя |
| --- | --- | --- |
| `0.0` | `Real` | `Parameter_000` |
| `4.0` | `Real` | `Parameter_001` |
| `8.0` | `Real` | `Parameter_002` |

## Запуск из исходников

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python s7_plc_monitor.py
```

## Конфигурация по умолчанию

Файл `plc_config.json`:

```json
{
  "ip_address": "192.168.1.10",
  "rack": 0,
  "slot": 1,
  "tcp_port": 102,
  "param_db": 1,
  "param_count": 50
}
```

## Экспорт PDF

В программе есть две кнопки:

- `PDF` — сохранить текущий график в PDF
- `Папка PDF` — открыть папку с PDF-отчетами

PDF-файлы сохраняются в папку:

```text
pdf_reports/
```

Эта папка создается автоматически рядом с программой.

## Установщик

Готовый файл:

```text
BrakiratorSetup.exe
```

Он:

- не требует `Python`
- не требует `Inno Setup`
- сам содержит все нужные файлы
- позволяет выбрать путь установки
- автоматически добавляет подпапку `Brakirator` в конец пути
- умеет удалить уже установленную программу
- показывает путь найденной установки перед удалением

На другой компьютер можно переносить только:

```text
BrakiratorSetup.exe
```

## Сборка

Сборка программы:

```powershell
venv\Scripts\python.exe -m PyInstaller Brakirator.spec --clean
```

Сборка установщика:

```powershell
venv\Scripts\python.exe -m PyInstaller BrakiratorSetup.spec --clean
```

## Структура проекта

```text
Brakirator - Siemens S7-1200 Monitor/
|-- .gitignore
|-- Brakirator.exe
|-- Brakirator.spec
|-- BrakiratorSetup.exe
|-- BrakiratorSetup.spec
|-- brakirator.ico
|-- brakirator_setup.py
|-- plc_config.json
|-- pdf_reports/
|-- README.md
|-- requirements.txt
|-- s7_plc_monitor.py
|-- snap7.dll
`-- venv/
```

Временные каталоги `build`, `dist`, `__pycache__` в чистом состоянии проекта не нужны.

## Диагностика

Если программа не подключается:

- проверь `IP` CPU
- проверь доступность `TCP 102`
- проверь `Rack=0`, `Slot=1`
- проверь включение `PUT/GET`
- проверь, что `DB` не оптимизирован

Проверка порта:

```powershell
Test-NetConnection 192.168.1.10 -Port 102
```

## Зависимости

- `python-snap7`
- `matplotlib`

## Полезные ссылки

- python-snap7: https://python-snap7.readthedocs.io/
- Snap7: http://snap7.sourceforge.net/
- Siemens documentation: https://docs.tia.siemens.cloud/
