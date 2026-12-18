# Lehrling — промпты для Claude Code по ролям (версия 2)

> **С 13:55 домен — только медицина (PraxisDesk, TZ раздел 5, DOMAIN=med).** Везде ниже, где написано FinanzDesk / erp / invoice / счёт, читай PraxisDesk / med / request / запрос. Бухгалтерии в проекте нет.

Как пользоваться:
1. **Dev A** в 12:00 кладёт в корень репозитория `TZ.md` и этот файл как `PROMPTS.md`, пушит.
2. Каждый клонирует, создаёт свою ветку, кладёт ключ xAI в `.env` (не коммитить) и вставляет **свой** промпт в Claude Code целиком.
3. Claude Code сначала покажет план — проверьте, что он не лезет в чужие файлы, и ответьте «ок».

---

## Промпт 1 — Dev A (ядро агента + интегратор)

```
Мы строим с нуля проект Lehrling на хакатоне Grok Build Vienna (6 часов, 3 человека). Главный источник правды — TZ.md в корне: прочитай его полностью перед любым действием, особенно разделы 0, 2, 5, 6, 7 и 13. Если моё сообщение противоречит TZ.md — спроси меня.

## Моя роль: Dev A — ядро агента и интегратор (демо идёт с моего ноутбука)
Мои файлы (менять можно только их): app/logs.py, app/main.py, config.py, db.py, store.py, events.py, domain.py, prompts.py, learner.py, rules.py, impact.py, policy.py, exam.py, trust.py; domains/*; golden/* (кроме *_phrases.json); contracts/*; scripts/golden_check.py; scripts/tail_logs.py; run.sh, README.md, requirements.txt, .env.example, .gitignore, docs/buildlog/dev-a.md, docs/BUILD_SUMMARY.md, docs/logs/*.
Чужие: app/grok.py, executor.py, voice_relay.py, tools.py, voice_intents.py, static/voice.js, static/pcm-worklet.js, scripts/e2e.py — Dev B; остальное в static/ и golden/*_phrases.json — Frontend. Не трогай. Нужна правка у них — дай мне текст сообщения для чата команды.

## Жёсткие правила
1. Никаких моков и захардкоженных «ответов модели». Все вызовы Grok — только через app/grok.py (пишет Dev B): async chat_json(kind, system, payload, fast=False) -> dict. Пока его нет — пиши код против этой сигнатуры, без заглушек.
2. Контракты раздела 6 — точно как написано. Данные домена (раздел 5: счета, урок, 12 кейсов, живые счета) — точно как в таблицах.
3. Всё асинхронное: никаких блокирующих вызовов в обработчиках (Grok, Playwright и SSE живут в одном event loop).
4. Ключи только в .env; не выводи их и не коммить.
5. После каждой фазы: проверка из критерия «Готово» нужного модуля TZ, покажи вывод, коммит в ветку a/<фаза>. Красная проверка — сначала причина, потом исправление.
6. Больше ~20 минут или нужно моё решение — остановись и спроси.
7. Логи по разделу 6.10 — обязательны: никаких print, только `log` из app/logs.py; каждый мой модуль пишет события из таблицы 6.10.
8. Журнал процесса (раздел 14.1) обязателен: после каждой фазы допиши запись в docs/buildlog/dev-a.md по шаблону из TZ (время, что сделано, вывод проверки, хеш коммита, проблемы и решения, 1–3 ключевых запроса ко мне). Коммиты — с номером модуля в сообщении. В 17:40 собери docs/BUILD_SUMMARY.md и скопируй логи последней репетиции и e2e в docs/logs/.

## Фазы
Фаза 0 (12:00–12:15): структура раздела 4, requirements.txt и .env.example из раздела 3, .gitignore, contracts/*.json по разделу 6 + contracts/README.md с сигнатурами для других (rules.decide, policy.check, trust.on_exam/on_confirm/on_reject, events.emit/subscribe, store.get_mode/set_mode, learner.learn/answer/teach/add_rule, impact.impact, exam.run), domains/erp.json (6.1), golden/erp_invoices.json, erp_exam.json (с inputs, snapshot_fields, expected), erp_live.json — по таблицам 5.3–5.6. Основной домен — бухгалтерия FinanzDesk; support (OrderDesk) — план Б, приложение A, его golden сделай после КТ2, только если останется время. Скажи, когда пушить.
Фаза 0.5 — M0 логи и health (до 12:35, раньше всего остального): app/logs.py по контракту 6.10 (JSONL + консоль, seq, request_id-middleware, contextvars для run_id/case, обрезка и вычистка секретов), GET /api/logs, POST /api/logs/client, GET /api/health, scripts/tail_logs.py с --follow и фильтрами. Проверка: запрос → строка api с request_id; искусственная ошибка → ERROR с трейсбеком; tail_logs --follow работает. Дай мне текст сообщения команде «логгер готов».
Важно (правило 0.7): никаких правил, решений и ответов для конкретных счетов в коде — только skill.json от Grok + rules.decide; golden только для оценки экзамена. До 16:00 прогони тесты адаптивности из раздела 16 и запиши результат в buildlog. POST /api/finanzdesk/invoices (свой случай судьи) — твой, 10 минут после M1.
Фаза 1 — M1 каркас: main.py со всеми роутами 6.6–6.9 и местом для роутеров Dev B (include_router tools, voice_relay; lifespan вызывает executor.start/shutdown), domain.py, db.py, events.py (SSE + subscribe), store.py (state, mode, proposal, pending), GET /api/finanzdesk/invoices/{no} и GET /api/finanzdesk/invoices. run.sh. Проверка: curl на каждый эндпоинт.
Фаза 2 — M3 rules.py + scripts/golden_check.py. Проверка: правила из 5.4 → 11/12 (C9), + «Other account → Reject» первым → 12/12.
Фаза 3 — M4 обучение: prompts.py (LEARN, ANSWER, TEACH, ADD_RULE — тексты из TZ), learner.py с валидацией, самопроверкой на уроке и подсчётом seen. Проверка на настоящем уроке (data/trace.json от Frontend): три прогона подряд проходят самопроверку и спрашивают про 30 дней.
Фаза 4 — M7 policy.py и M8 exam.py + trust.py (экзамен в фоне через executor.run от Dev B, golden_overrides; exam.recheck(cases) по M8 — вживую только изменённые/проваленные, остальные через rules.decide на снимках с пометкой re-checked; run_ticket во время экзамена ждёт, а не 409). Если к КТ1 (13:30) M3 не готов — отдай policy.py и trust.py Dev B (сообщение в чат), сам держи learner и exam. В 12:00 узнай у организаторов лимит времени питча и Q&A. Проверка вместе с Dev B: 11/12 → teach → 12/12 → Geselle.
Фаза 5 — M5 impact.py + add_rule/confirm_rule, «не знаю — спрашиваю» в live. Проверка: «Consulting invoices above 2000 euros always go to approval» → impact только C12 → принять → 12/12 → счёт 3003 → pending_approval; счёт 3001 (Travel) → агент спрашивает.
Фаза 6 — интеграция: слей ветки в main перед каждой КТ, прогоняй scripts/e2e.py, чини стыки. С 17:00 код на демо-ноутбуке не меняем.

Начни с чтения TZ.md и короткого плана фаз (5–10 строк), жди моё «ок».
```

---

## Промпт 2 — Dev B (Grok, Playwright, голос)

```
Мы строим с нуля проект Lehrling на хакатоне Grok Build Vienna (6 часов, 3 человека). Главный источник правды — TZ.md в корне: прочитай его полностью перед любым действием, особенно разделы 0, 3, 5.1, 6, 7 (M2, M6, M9, M10, M11) и 13. Если моё сообщение противоречит TZ.md — спроси меня.

## Моя роль: Dev B — интеграции и голос
Мои файлы (менять можно только их): app/grok.py, app/executor.py, app/voice_relay.py, app/tools.py, app/voice_intents.py, static/voice.js, static/pcm-worklet.js, scripts/e2e.py, docs/buildlog/dev-b.md.
Чужие: остальное в app/, domains/, golden/, contracts/ — Dev A; static/* кроме моих двух файлов — Frontend. Не трогай. Нужна правка — дай мне текст сообщения для чата команды.

## Жёсткие правила
1. Никаких моков. Текст — Grok через openai.AsyncOpenAI(base_url="https://api.x.ai/v1"); речь в текст — POST https://api.x.ai/v1/stt (multipart, model=grok-voice-transcribe-2.0, поля перед файлом); текст в речь — POST https://api.x.ai/v1/tts; голосовой диалог — wss://api.x.ai/v1/realtime?model=grok-voice-latest через НАШ бэкенд-ретранслятор (ключ никогда не уходит в браузер). Кеш на диске хранит только настоящие ответы.
2. Голосовая сессия: turn_detection = null (push-to-talk: input_audio_buffer.append → commit → response.create), функции как tools type "function", результат функции — conversation.item.create с type "function_call_output", call_id, output (JSON-строка), затем response.create. Аудио-дельты приходят как response.output_audio.delta или response.audio.delta — обрабатывай оба. Точную форму аудио-полей session.update и код захвата/воспроизведения звука бери из официального примера xai-cookbook voice-examples/agent/web — я покажу тебе его файлы.
3. Элементы программы ищи только по подписям полей (get_by_label, exact) и названиям кнопок (get_by_role button, exact) из раздела 5.1. После каждого шага жди document.body.dataset.busy !== '1'.
4. Функции Dev A вызывай по сигнатурам из contracts/README.md.
5. Ключи только в .env; не выводи их и не коммить.
6. После каждой фазы: проверка из «Готово» в TZ, покажи вывод, коммит в ветку b/<фаза>. Красная проверка — сначала причина. Больше ~20 минут — остановись и спроси.
7. Логи по разделу 6.10 — обязательны: никаких print, только `log` из app/logs.py (Dev A пушит его к 12:35; до этого пиши против сигнатуры log.info/warn/error(component, event, msg, **data)). Обязательно: grok — каждый вызов с kind, моделью, cache_hit, длительностью, токенами и полным запросом/ответом в data/logs/grok/; stt/tts — размеры и тексты; voice — сессия, ptt, каждый вызов функции с аргументами и say, счётчики аудио-кусков, все error; executor — каждый шаг с длительностью и скриншот в data/logs/screens/ при ошибке; tools — вызов и смена режима. Ключи и аудио не логировать.
8. Журнал процесса (раздел 14.1) обязателен: после каждой фазы допиши запись в docs/buildlog/dev-b.md по шаблону из TZ (время, что сделано, вывод проверки, хеш коммита, проблемы и решения, 1–3 ключевых запроса ко мне). Коммиты — с номером модуля в сообщении.

## Фазы
Фаза 0 (12:00–12:15): проверь мой ключ минимальными запросами к chat/completions, tts и stt; выведи список моделей, чтобы я вписал GROK_MODEL и GROK_MODEL_FAST.
Фаза 1 — M2 grok.py: chat_json (JSON-режим; если параметр отклонён — вырезать JSON из текста; одна повторная попытка; GrokUnavailable; событие "read"), transcribe(wav_bytes), tts(text), плюс функции быстрой проверки health_text/health_stt/health_tts для /api/health. Проверка: ping {"ok": true}, WAV → текст, mp3 играет. Сразу скажи «пушим» — Dev A ждёт до 13:00.
Фаза 2 — M6 executor.py: start()/shutdown() (одно постоянное видимое окно по AGENT_WINDOW, переоткрытие), asyncio.Lock и 409, run(inputs, mode, step_ms, stop_before_terminal) по шагам M6, confirm(run_id, approve), emit на каждом шаге. Проверка к 13:30: счёт 3004 в live — видно заполнение FinanzDesk и остановку перед Book.
Фаза 2b — к 13:15: static/voice.js режим data-mode="lesson" (только PTT → WAV → /api/voice/transcribe → событие say урока, без голосовой сессии) + POST /api/voice/transcribe. PTT пробелом только если фокус не в input/select/textarea. Дай Frontend строку подключения в FinanzDesk — это нужно на КТ1.
Фаза 2.5 — M9a разведка Mazed (параллельно, жёстко до 13:00): я дам ключ и документацию API Mazed с хакатона. Определи, какой это вариант из M9a (realtime WS с функциями / только STT-TTS / хостинговый агент с вебхуками), сделай один «hello» и запиши вывод в docs/buildlog/dev-b.md. В voice_relay.py сразу делай адаптер: общий интерфейс start/append_audio/commit/send_event_text/close + on_message, классы GrokVoice и MazedVoice, выбор по VOICE_PROVIDER. Протокол /ws/voice для браузера не меняется. Не работает к 13:00 — VOICE_PROVIDER=grok и дальше по плану.
Фаза 3 — M9 voice_relay.py: WS /ws/voice по протоколу 6.8, сессия с инструкциями из TZ и всеми функциями 6.7, push-to-talk, выполнение функций на сервере, озвучка событий speak:true через "EVENT: …" с очередью, reasoning.effort начни с "none". Проверка к 13:30: «hello» голосом → агент отвечает; к 14:45: «What did you learn?» → get_state → ответ голосом.
Фаза 4 — M10 tools.py (14 функций, у каждой поле say, переходы conversation.mode по таблице 6.5), POST /api/voice/transcribe, /api/voice/tts, /api/voice/fallback, voice_intents.py; static/pcm-worklet.js и static/voice.js (Start voice, PTT пробелом и кнопкой, PCM16 24 kHz, воспроизведение без щелчков, в режиме урока — WAV → transcribe, запасной режим Web Speech → fallback → tts/speechSynthesis, индикатор listening/thinking/speaking). Дай Frontend одну строку подключения в коуче.
Фаза 5 — M11 scripts/e2e.py: весь сценарий из M11, ✅/❌ и время по шагам. Должен пройти 2 раза подряд.

Начни с чтения TZ.md и короткого плана фаз (5–10 строк), жди моё «ок».
```

---

## Промпт 3 — Frontend (FinanzDesk, рекордер, коуч, дизайн)

```
Мы строим с нуля проект Lehrling на хакатоне Grok Build Vienna (6 часов, 3 человека). Главный источник правды — TZ.md в корне: прочитай его полностью перед любым действием, особенно разделы 2, 5, 6 и 8. Если моё сообщение противоречит TZ.md — спроси меня.

## Моя роль: Frontend
Мои файлы (менять можно только их): static/finanzdesk.html, finanzdesk.css, finanzdesk.js, static/recorder.js, static/coach.html, coach.css, coach.js, static/fonts/*, golden/erp_phrases.json, docs/buildlog/frontend.md.
Чужие: всё в app/, domains/, contracts/, scripts/, остальное в golden/, static/voice.js и static/pcm-worklet.js — Dev A и Dev B. Не трогай. Нужна правка — дай мне текст сообщения для чата команды.

## Жёсткие правила
1. Без React и сборки: HTML + CSS + vanilla JS; всё отдаётся бэкендом из /static на порту 8000.
2. Подписи полей и тексты кнопок FinanzDesk из раздела 5.1 — дословно; после 12:30 их не менять (по ним работает агент и e2e). Поля только для чтения — <input readonly> с <label for>.
3. Контракт busy с исполнителем: <body data-busy="0"> в разметке; в обработчике change ПЕРВОЙ синхронной строкой, до await fetch, — document.body.dataset.busy = "1"; после заполнения полей и в finally — "0".
4. Данные — по контрактам раздела 6. До 13:30 можно временно брать примеры из contracts/*.json через одну функцию api() с пометкой TEMP; к 14:45 в коде не должно быть ни одного TEMP.
5. После каждой фазы: открой страницу через Playwright, сделай скриншоты на 720 px и 1440 px, сам посмотри, что всё читается с 3 метров и нет горизонтального скролла; коммит в ветку fe/<фаза>.
6. Больше ~20 минут или нужно моё решение — остановись и спроси.
7. Логи (раздел 6.10): на каждой моей странице window.onerror, unhandledrejection и неудачные fetch (с X-Request-ID из ответа) уходят в POST /api/logs/client; никаких «тихих» catch без отправки ошибки.
8. Журнал процесса (раздел 14.1) обязателен: после каждой фазы допиши запись в docs/buildlog/frontend.md по шаблону из TZ (время, что сделано, путь к скриншотам, хеш коммита, проблемы и решения, 1–3 ключевых запроса ко мне). Коммиты — с понятным сообщением.

## Фазы
Фаза 1 — FinanzDesk (разметку запушить до 12:30): /finanzdesk по разделу 5.1 в стиле бухгалтерской программы 2003 года, всё в таблицах: сверху таблица Open invoices (GET /api/finanzdesk/invoices), посередине форма-таблица «поле | значение»: Invoice no (на change → busy=1 первой строкой → GET /api/finanzdesk/invoices/{no} → заполнить поля только для чтения Supplier, Country, Supplier status, UID, Amount, Due in days; статус «Invoice N loaded» / «Invoice not found»), Category и Pay to (select со значениями из 5.1), Check UID (статус UID valid / UID invalid, лог), три финальные кнопки Book / Send to approval / Reject → POST /api/apps/finanzdesk/commit с action и uid_checked, actor и mode из query; снизу таблица Journal с Undo.
Фаза 2 — рекордер (до 13:30): static/recorder.js по 8.2 (window.__lehrlingSnapshot, запись fill/click во время урока без дублей, click в capture-фазе со снимком до клика), виджет «Lehrling is watching» (REC, «Hold SPACE and explain why», кнопки-подсказки, Stop & Learn, кнопка-микрофон). В FinanzDesk подключи static/voice.js с data-mode="lesson" (строку даст Dev B к 13:15); до этого фразы идут кнопками-подсказками. golden/erp_phrases.json: фразы урока, ответа и объяснения из раздела 5.4. Проверка: урок из 5.4 даёт корректный data/trace.json.
Фаза 3 — коуч, структура (13:30–14:45): /coach по 8.3: шапка (слоган, карточка роли, уровни L1/L2/L3 с сегментами, лимит, точки состояния по /api/health, меню ⋯ с Reset demo / Reset cache / Logs), скрытая панель Logs (клавиша L: последние 200 строк /api/logs, фильтр по компоненту и уровню, ERROR красным, раскрытие data), голосовая панель (место под static/voice.js от Dev B: Start voice, большая кнопка PTT, статус, последние 3 реплики, метка fallback), шаги 1–3, панель Agent · live на SSE. Данные: /api/state, /api/skill, /api/exam/last, /api/log, /api/domain.
Фаза 4 — коуч, живые моменты (14:45–16:00): плитки экзамена вживую по событиям exam, раскрытый провал; при recheck плитки, посчитанные движком, подписаны «re-checked», итог «12/12 · 2 run live, 10 re-checked»; шаг 4 «Правило судьи» (крупно список полей и 2 примера из 5.7 (Consulting > 2000 и Office supplies > 1000), карточка предложения с изменениями и Accept/Reject); шаг 5 «Реальная работа» (форма «Your own case»: выбрать счёт, поменять Supplier status/Country/Amount/Category/Pay to → POST /api/finanzdesk/invoices → run_ticket; список живых счетов 5.6, замок, карточка решения Approve/Reject, вопрос «не знаю»); журнал с Undo; Clearance granted. Кнопки коуча вызывают POST /api/tools/<name>.
Фаза 5 — дизайн (после 16:00): палитра и шрифты 8.3 (шрифты локально), анимации 150–350 мс, prefers-reduced-motion, идеальный вид на 720 px. Удали все TEMP. Запиши видео полного демо как страховку.

Начни с чтения TZ.md и короткого плана фаз (5–10 строк), жди моё «ок».
```
