# Frontend build log

## 12:52 — Фаза 1, FinanzDesk
- Сделано: `/finanzdesk` — таблица Open invoices, форма «поле | значение» с дословными подписями 5.1, поля только для чтения, Check UID, Book / Send to approval / Reject, Journal с Undo. Контракт busy, `actor`/`mode` из query, ошибки JS и неудачные fetch в `POST /api/logs/client`.
- Проверка: Playwright на 720 и 1440. Подписи и кнопки совпали с 5.1. Счёт 1001 заполнил Supplier, Country, Supplier status, UID, Amount, Due in days; статус `Invoice 1001 loaded`; Check UID → `UID valid`; Book очистил форму и добавил строку в Journal; неизвестный номер → `Invoice not found`. `busy` стал `1` сразу в обработчике `change` и `0` после загрузки. Горизонтального скролла нет (`scrollWidth` = ширина окна). Текст крупный, читается.
- Скриншоты: `/opt/cursor/artifacts/finanzdesk_720_loaded.png`, `/opt/cursor/artifacts/finanzdesk_720_journal.png`, `/opt/cursor/artifacts/finanzdesk_1440_loaded.png`, `/opt/cursor/artifacts/finanzdesk_1440_journal.png`
- Коммит: 6d7d5f8 (ветка fe/phase-1)
- Проблемы и решения: в `main` ещё нет бэкенда, `contracts/` и маршрута `/finanzdesk`. Разметку и логику проверил на локальном превью с данными таблицы 5.3; в коде страницы TEMP нет, запросы идут на контрактные URL. Форма ответа `GET /api/log` и тело `POST /api/apps/finanzdesk/log` в TZ не расписаны — журнал читает массив или поля `log`/`items`/`entries`, а Check UID шлёт `invoice_no`, `uid`, `result`, `actor`, `mode`.
- Ключевые запросы: «прочитай TZ и дай план фаз, жди ок»; «ок» на старт фазы 1.

## 12:58 — Фаза 2, рекордер
- Сделано: `static/recorder.js` — `window.__lehrlingSnapshot()` (поля по `<label for>`, включая readonly; видимые `role="status"`; без виджета). Во время урока и при `actor != agent`: `change` пишет `fill` без дублей, клик по кнопке пишет `click` в capture-фазе со снимком до клика. Виджет «Lehrling is watching»: REC, «Hold SPACE and explain why», кнопки-подсказки, Microphone, Stop & Learn. `golden/erp_phrases.json` — фразы урока, ответа и объяснения из 5.4. `voice.js` не подключал: файла ещё нет, фразы идут кнопками.
- Проверка: урок 5.4 на локальном превью дал 16 событий: для каждого счёта fill Invoice no (снимок уже с загруженными полями), Category, Pay to, say `chip`, затем финальный клик; у 1003 ещё Check UID, снимок Book содержит `UID valid`. Повторный `change` того же номера не дублируется. При `actor=agent` виджет скрыт и события не пишутся. Скриншоты 720 и 1440: виджет читается, горизонтального скролла нет.
- Скриншоты: `/opt/cursor/artifacts/recorder_720.png`, `/opt/cursor/artifacts/recorder_1440.png`
- Коммит: b306731 (ветка fe/phase-2)
- Проблемы и решения: fill Invoice no ждал `busy=0`, поэтому Category успевал записаться раньше — события поставлены в очередь. Повторный `change` после blur дублировал номер — одинаковый label+value пропускается, после финальной кнопки дубль сбрасывается. Настоящий `data/trace.json` пишет бэкенд; в `main` его ещё нет, поэтому события сверены на превью `POST /api/lesson/event`. Фразы грузятся с `/golden/erp_phrases.json`.
- Ключевые запросы: «мы ждем первую фазу дева A?»; «давай начнем фазу 2».
