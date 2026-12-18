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

## 13:54 — PraxisDesk, основной домен med
- Сделано: `static/praxisdesk.html/.css/.js` по 5M.1. Подписи Request no, Patient, Age, Medication, Medication class, Controlled substance, Days since last visit, Other medications, Dose, Requested by. Кнопки Check interactions, Approve refill, Book appointment, Send to doctor, Reject. Open requests с max-height 220px. Рекордер ждёт busy и на Request no, фразы берёт из `/api/domain` → `golden/med_phrases.json`. На FinanzDesk и PraxisDesk подключён `voice.js` с `data-mode="lesson"`, микрофон виджета — `#lehrling-mic`.
- Проверка: живой сервер `DOMAIN=med`. Запрос 5003 загрузил Maria Bauer и поля только для чтения; статус `Request 5003 loaded`; Check interactions → `Interactions checked: none critical`; Approve refill очистил форму и записал журнал. В окне 960×1040 кнопки на y=782, страница без вертикальной прокрутки. 720 и 1440 без горизонтального скролла. Урок показал три фразы 5M.3.
- Скриншоты: `/opt/cursor/artifacts/praxisdesk_960.png`, `/opt/cursor/artifacts/praxisdesk_720.png`, `/opt/cursor/artifacts/praxisdesk_1440.png`
- Коммит: 00bf5fa (ветка fe/praxisdesk)
- Проблемы и решения: `POST /api/apps/praxisdesk/log` попадал в журнал отдельной строкой — журнал показывает только approved, appointment, to_doctor, rejected. Undo на сервере ищет `invoice_no`/`order_no`, для `request_no` текст события может быть без номера; сам откат по id работает.
- Ключевые запросы: приоритет Dev A — PraxisDesk до 14:30.

## 13:58 — Коуч, каркас
- Сделано: `/coach` — шапка со слоганом, роль из `/api/state`, L1/L2/L3, сегменты, лимит, точки `/api/health`, меню Reset demo / Reset cache / Logs. Голос: Start voice, Hold to talk, hold SPACE, статус, последние реплики, метка fallback. Шаги 1–3, плитки экзамена, лента урока, Agent · live по SSE. Кнопки зовут `POST /api/tools/<name>`. Logs по клавише L.
- Проверка: живой сервер, роль Practice Assistant, уровень L1, 12 плиток, 6 точек health. Логи открылись, ERROR красным. 720 и 1440 без горизонтального скролла.
- Скриншоты: `/opt/cursor/artifacts/coach_720.png`, `/opt/cursor/artifacts/coach_1440.png`, `/opt/cursor/artifacts/coach_720_logs.png`
- Коммит: fe78745 (ветка fe/coach)
- Проблемы и решения: на 720 панель Agent · live закрывала плитки и Logs — на узком экране лента свёрнута, при открытых Logs панель прячется. Красные точки health здесь из‑за пустого XAI_API_KEY на этой машине.
- Ключевые запросы: приоритет Dev A — коуч до 15:15.

## 13:57 — Коуч, живые моменты
- Сделано: шаг 4 с полями и примерами 5M.6, карточка предложения Accept/Reject через `confirm_rule`. Шаг 5: замок Lehrling, запросы 7001–7004 → `run_ticket`, форма Your own case → `POST /api/praxisdesk/requests` → `run_ticket`, карточка решения Approve/Reject, вопрос teach. Журнал live с Undo. Плитки re-checked и золотое кольцо уровня Geselle/Meister.
- Проверка: на L1 виден замок и четыре живых запроса. Свой случай от 5001 создал билет 9002. 720 и 1440 без горизонтального скролла. Полный экзамен и правило судьи не гонял: на этой машине нет XAI_API_KEY.
- Скриншоты: `/opt/cursor/artifacts/coach_phase4_720.png`, `/opt/cursor/artifacts/coach_phase4_1440.png`
- Коммит: 199fbe0 (ветка fe/phase-4)
- Проблемы и решения: список живых запросов взят из 5M.5, отдельного публичного API для golden/med_live.json нет.
- Ключевые запросы: приоритет Dev A — фаза 4 до 16:00.

## 14:02 — Современный вид PraxisDesk и FinanzDesk
- Сделано: по запросу пользователя обновлён только CSS `static/praxisdesk.css` и `static/finanzdesk.css`. Подписи и кнопки из 5M.1 и 5.1 не менялись. Светлый фон, скруглённые карточки, основное действие залито цветом. Меню 2003 скрыто, статусная строка осталась.
- Проверка: подписи и кнопки на месте. Запрос 5003 загрузил Maria Bauer, Check interactions дал `Interactions checked: none critical`, Approve refill записал журнал. В окне 960×1040 кнопки на y=874, страница без прокрутки. 720 и 1440 без горизонтального скролла. На сервере `DOMAIN=med` список счетов FinanzDesk недоступен, вёрстка проверена через `/static/finanzdesk.html`.
- Скриншоты: `/opt/cursor/artifacts/praxisdesk_modern_960.png`, `/opt/cursor/artifacts/praxisdesk_modern_960_loaded.png`, `/opt/cursor/artifacts/praxisdesk_modern_720.png`, `/opt/cursor/artifacts/finanzdesk_modern_1440.png`, `/opt/cursor/artifacts/finanzdesk_modern_720.png`
- Коммит: ветка fe/design
- Проблемы и решения: TZ 5.1 и 5M.1 всё ещё описывают стиль 2003 года. Пользователь явно выбрал новый вид для обеих программ, подписи и кнопки оставлены дословно.
- Ключевые запросы: «давай поменяем дизайн. Сделай его не таким старомодным»; область — обе программы.

## 14:09 — Коуч: плитки экзамена больше не закрыты
- Сделано: панель «Agent · live» стоит в потоке сразу под экзаменом. На ширине до 980 px она больше не закреплена поверх страницы. На широком экране остаётся справа и держится при прокрутке.
- Проверка: на 720 и 960 видны все плитки C1–C12, панель их не перекрывает, горизонтального скролла нет. На 1440 после прокрутки к экзамену видны C1–C12 и лента справа. Logs по-прежнему прячут ленту.
- Скриншоты: `/opt/cursor/artifacts/coach_live_720.png`, `/opt/cursor/artifacts/coach_live_960.png`, `/opt/cursor/artifacts/coach_live_1440_scrolled.png`, `/opt/cursor/artifacts/coach_live_720_open.png`
- Коммит: 6709337 (ветка cursor/coach-live-tiles-8a94)
- Проблемы и решения: закреплённая снизу лента закрывала нижний ряд плиток, даже когда была свёрнута в одну строку.
- Ключевые запросы: Dev A — «Agent · live» перекрывает плитки C10–C12.

## 14:56 — Коуч: ответ на вопрос Lehrling
- Сделано: в блоке «Lehrling asks» поле Your answer и кнопка Answer. В режиме answering форма видна и шлёт `POST /api/tools/answer_question` с `{text}`.
- Проверка: в idle форма скрыта. При `answering` вопрос и поле видны на 720, отправка ушла с текстом ответа, горизонтального скролла нет. Живой ответ Grok на этой машине не гонял: ключа нет.
- Скриншот: `/opt/cursor/artifacts/coach_answer_720.png`
- Коммит: ветка cursor/coach-answer-8a94
- Проблемы и решения: ответить на вопрос после урока можно было только голосом.
- Ключевые запросы: Dev A — поле ответа на «Lehrling asks» до 15:15.

## 15:00 — Коуч: объяснение под провалом экзамена
- Сделано: под раскрытым провалом в шаге 3 поле Your explanation и кнопка Teach. В режиме teaching оно видно рядом с вопросом. Поле в шаге 5 осталось.
- Проверка: при провале C9 и вопросе «Why is C9 Reject, not Approve refill?» поле видно на 720 под карточкой провала. Teach шлёт `{text}`. Горизонтального скролла нет.
- Скриншот: `/opt/cursor/artifacts/coach_exam_teach_720.png`
- Коммит: ветка cursor/coach-exam-teach-8a94
- Проблемы и решения: после экзамена поле объяснения было только внизу шага 5.
- Ключевые запросы: Dev A — показать поле объяснения под провалом до 15:15.

## 15:00 — Коуч: таблица провала экзамена
- Сделано: раскрытый провал показывает таблицу `snapshot.fields`. Строки «I did» и «Master expected» берут `actual_button` и `expected_button`, например Reject.
- Проверка: мок C9 на 720 и 1440. Таблица читается, «Master expected: Reject», горизонтального скролла нет.
- Скриншоты: `/opt/cursor/artifacts/coach_fail_table_720.png`, `/opt/cursor/artifacts/coach_fail_table_1440.png`
- Коммит: ветка cursor/coach-fail-table-8a94
- Проблемы и решения: карточка провала показывала сырой JSON.
- Ключевые запросы: Dev A — таблица полей и ожидаемая кнопка мастера до 16:00.

## 15:02 — Коуч: карточка правила судьи
- Сделано: карточка пишет кнопки, например «C12 Approve refill → Send to doctor», и строку «Live: 7003 → Send to doctor» из `proposal.live_changes`.
- Проверка: мок предложения на 720 и 1440. Обе строки видны, горизонтального скролла нет.
- Скриншоты: `/opt/cursor/artifacts/coach_rule_card_720.png`, `/opt/cursor/artifacts/coach_rule_card_1440.png`
- Коммит: ветка cursor/coach-rule-card-8a94
- Проблемы и решения: карточка показывала коды исходов вместо названий кнопок и не показывала живой запрос.
- Ключевые запросы: Dev A — карточка правила судьи до 16:00.

## 15:04 — Коуч: причина решения
- Сделано: карточка решения берёт «because» из `pending.because_text`.
- Проверка: мок на 720 и 1440 показывает «because Patients over 75 always go to the doctor», без id правила. Горизонтального скролла нет.
- Скриншоты: `/opt/cursor/artifacts/coach_because_720.png`, `/opt/cursor/artifacts/coach_because_1440.png`
- Коммит: ветка cursor/coach-because-8a94
- Проблемы и решения: карточка показывала id правил вместо текста.
- Ключевые запросы: Dev A — because из because_text до 16:00.

## 15:06 — Коуч: серый индикатор untested
- Сделано: точка здоровья со значением `untested` серая. `ok` и `open` остаются зелёными, ошибка красная.
- Проверка: мок `grok_voice: untested` на 720 и 1440. Увеличенный ряд точек: зелёная, серая, красная. Горизонтального скролла нет.
- Скриншоты: `/opt/cursor/artifacts/coach_health_720.png`, `/opt/cursor/artifacts/coach_health_1440.png`, `/opt/cursor/artifacts/coach_health_dots.png`
- Коммит: ветка cursor/coach-health-gray-8a94
- Проблемы и решения: `untested` красился красным, как ошибка.
- Ключевые запросы: Dev A — серый индикатор grok_voice untested до 16:00.

## 15:10 — Коуч: Thinking with Grok
- Сделано: на время Stop & Learn видна плашка «Thinking with Grok…» с точками. Кнопка Stop & Learn на это время выключена. Если урок уже остановлен, а режим ещё lesson, плашка тоже видна.
- Проверка: запрос обучения задержан на 6 с. Плашка видна на 720 и 1440 и скрывается, когда запрос кончается. Горизонтального скролла нет.
- Скриншоты: `/opt/cursor/artifacts/coach_thinking_720.png`, `/opt/cursor/artifacts/coach_thinking_1440.png`
- Коммит: ветка cursor/coach-thinking-8a94
- Проблемы и решения: холодный кеш может думать до 40 с, а на экране ничего не менялось.
- Ключевые запросы: Dev A — заметный индикатор на время Stop & Learn до 16:00.

## 15:12 — Коуч: меню, живые запросы, действие «иначе»
- Сделано: в меню больше нет слова домена. Кнопки 7001–7004 собираются из `/api/praxisdesk/requests?mode=live`: номер, пациент, лекарство. В шаге 2 под правилами строка «Otherwise» из `skill.default_actions`.
- Проверка: живой список на этой машине дал четыре открытых запроса 7001–7004. Мок навыка показал «Otherwise: Approve refill». Открытое меню: Reset demo, Reset cache, Logs. 720 и 1440, горизонтального скролла нет.
- Скриншоты: `/opt/cursor/artifacts/coach_bits_live_720.png`, `/opt/cursor/artifacts/coach_bits_rules_720.png`, `/opt/cursor/artifacts/coach_bits_menu_720.png` и те же кадры на 1440.
- Коммит: ветка cursor/coach-demo-bits-8a94
- Проблемы и решения: подписи живых кнопок были захардкожены, меню показывало «med», действие по умолчанию не было видно.
- Ключевые запросы: Dev A — мелочи шага 2, меню и живых кнопок до 16:00.



