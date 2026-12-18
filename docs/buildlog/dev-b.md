# Dev B build log

Branch `b/dev-b`. Times are Europe/Berlin. `.env` is gitignored and is not in any commit.

## 13:19 — Фаза 0, ключ xAI и Mazed
- Сделано: проверено окружение и `.env`. Клиенты chat/completions, STT и TTS написаны в `app/grok.py`. Mazed-ключ записан только в `.env` как `MAZED_API_KEY`. `VOICE_PROVIDER=grok`. `MAZED_BASE_URL` пустой.
- Проверка: `XAI_API_KEY` в окружении и в `.env` нет. Запросы к chat/completions, `/v1/tts` и `/v1/stt` не отправлялись. Список моделей не получен. Публичная документация Mazed (mazed.ai/docs) пишет, что API ещё не опубликован; в репозитории нет base URL. Hello на Mazed не делался, ключ никуда не отправлялся.
- Коммит: клиенты входят в `7ab9a21` (M2) и `83a2662` (M9a/M9)
- Проблемы и решения: без ключа xAI фаза 0 красная по критерию «выведи список моделей». Это не подменено заглушкой.
- Ключевые запросы к AI-ассистенту: «Положи ключ xAI в `.env` и пришли точные `GROK_MODEL` и `GROK_MODEL_FAST` с console.x.ai.» «Пришли `MAZED_BASE_URL` и какой из четырёх вариантов M9a это API. Ключ уже в `.env`.»

## 13:19 — Фаза 1, M2 grok.py
- Сделано: `chat_json` (JSON mode, вырезание JSON если `response_format` отклонят, одна повторная попытка, `GrokUnavailable`, кеш `data/grok_cache/{kind}_{sha256}.json` только после валидного ответа, `emit("read", "Thinking with Grok…")` на живом вызове), `transcribe` (multipart: model, language=en, затем file), `tts`, `health_text` / `health_stt` / `health_tts` с кешем результата на 60 с.
- Проверка: `chat_json('ping', ...)` → `GrokUnavailable: XAI_API_KEY is not set`. `health_text` → `error: XAI_API_KEY is not set`. Файлов в `data/grok_cache` нет. WAV→текст и проигрывание mp3 заблокированы: нет ключа. Разбор JSON из текста проверен локально на примере `{"ok": true}`.
- Коммит: `7ab9a21` (ветка `b/dev-b`)
- Проблемы и решения: пока нет `app/logs.py`, лог пишется тем же вызовом `log.info/warn/error(component, event, msg, **data)` во внутренний JSONL без `print`. Когда Dev A зальёт `app.logs`, импорт переключится на него.
- Ключевые запросы к AI-ассистенту: «Нужен `XAI_API_KEY`, иначе ping/WAV/mp3 нечем прогнать.» «Подтверди имя поля файла в STT: сейчас `file`, поля model и language стоят перед ним.»

## 13:19 — Фаза 2, M9a адаптер
- Сделано: в `app/voice_relay.py` классы `GrokVoice` и `MazedVoice` с методами `start`, `append_audio`, `commit`, `send_event_text`, `close` и колбэком `on_message`. Выбор по `VOICE_PROVIDER`. По умолчанию и в `.env` — `grok`.
- Проверка: `voice_provider()` → `grok`. `build_voice` → `GrokVoice`. `MazedVoice.start` поднимает `VoiceUnavailable` с текстом «Mazed variant unknown: MAZED_BASE_URL is missing». В логе только `has_key=true/false`, значение ключа не пишется. Вариант Mazed: unknown.
- Коммит: `83a2662` (ветка `b/dev-b`)
- Проблемы и решения: документация Mazed публично «coming soon», в репозитории нет контракта. Хост не угадывался, ключ не рассылался.
- Ключевые запросы к AI-ассистенту: «Какой вариант M9a (realtime WS / только STT-TTS / вебхуки / аватар) и какой `MAZED_BASE_URL`?»

## 13:19 — Фаза 3, голос урока
- Сделано: `static/voice.js` при `data-mode="lesson"` пишет PCM16 24 кГц через `static/pcm-worklet.js`, на отпускании собирает WAV и делает `POST /api/voice/transcribe`. Пробел игнорируется, если фокус в input/select/textarea. Маршрут транскрибации в `app/voice_relay.py`: WAV → `grok.transcribe` → попытка записать `say`, ответ `{text, recorded}`. Если `recorded` ложь, браузер шлёт `POST /api/lesson/event`.
- Проверка: `node --check static/voice.js` и `pcm-worklet.js` без ошибок. `POST /api/voice/transcribe` на TestClient без ключа → HTTP 503 `XAI_API_KEY is not set`, не фейковый текст. Живой WAV→текст заблокирован ключом. Страница FinanzDesk ещё не в репозитории, сквозной урок в браузере не гонялся.
- Коммит: `78aabdd` (voice.js, worklet) и `83a2662` (маршрут). Ветка `b/dev-b`.
- Проблемы и решения: строка для Frontend нужна до их виджета, поэтому если на странице нет `[data-voice]` / `#lehrling-mic`, скрипт добавляет кнопку Hold to talk. Если Frontend нарисует свою, дубликат не создаётся.
- Ключевые запросы к AI-ассистенту: «Frontend, урок: `<script src="/static/voice.js" data-mode="lesson"></script>`. Кнопка-микрофон: `data-voice="ptt"` или `#lehrling-mic`.»

## 13:19 — Фаза 4, M6 executor.py
- Сделано: `start`/`shutdown` — одно видимое окно Chromium (`headless=False`, `AGENT_WINDOW`), переоткрытие страницы. `run` поднимает `ExecutorBusy` (HTTP 409 из `/api/tools/...`), если окно занято. Шаги: goto, `get_by_label(..., exact=True)`, select/fill + `change`, ожидание `document.body.dataset.busy !== '1'`, снимок `__lehrlingSnapshot`, `rules.decide`, промежуточные кнопки, `policy.check`, финальная кнопка `get_by_role("button", exact=True)` с ответом `/commit`. `stop_before_terminal` и Geselle останавливаются перед финальной кнопкой. `confirm(run_id, approve)` нажимает её. На каждом шаге `emit`. При ошибке скриншот в `data/logs/screens/`.
- Проверка: повторный `run` при занятом флаге → `ExecutorBusy`. Полный `run_ticket 3004` не запускался: нет `app/main.py`, нет FinanzDesk, нет `rules.decide` / `policy.check` / `domains/erp.json`. Зелёный результат не ставился.
- Коммит: `dd9cf52` (ветка `b/dev-b`)
- Проблемы и решения: домен читается из `app.domain`, иначе из `domains/$DOMAIN.json`, когда файл появится. `policy.check` вызывается с `terminal` из `rules.decide`; если сигнатуры нет, второй вызов с кодом действия.
- Ключевые запросы к AI-ассистенту: «Dev A: подтверди, что `rules.decide(skill, snapshot, domain, mode)` и `policy.check(level, terminal, snapshot)` именно такие, и что `terminal` — имя кнопки или код `booked`.» «Нужны `domains/erp.json`, FinanzDesk с подписями 5.1 и `events.emit`.»

## 13:19 — Фаза 5, M9 /ws/voice
- Сделано: `WS /ws/voice` по протоколу 6.8. Сервер держит `wss://api.x.ai/v1/realtime?model={VOICE_MODEL}` с `Authorization` только на сервере. `session.update`: instructions из ТЗ, voice=`VOICE_ID`, tools 6.7, `turn_detection: null`, `reasoning.effort: none`, аудио `{type: audio/pcm, rate: 24000}` как в cookbook voice-agent web и в speech-to-speech guide. PTT: clear → append → commit + `response.create`. Аудио: `response.output_audio.delta` и `response.audio.delta`. Несколько function calls: все `function_call_output`, затем один `response.create`. Очередь `speak:true` через `EVENT: …`, без наложения, подавление пока выполняется tool.
- Проверка: импорт и сборка провайдера проходят. Живое «hello» и «What did you learn?» заблокированы: нет `XAI_API_KEY` и нет поднятого сервера. Приветствие из cookbook не шлётся: ТЗ требует push-to-talk, а не server VAD и не авто-greeting.
- Коммит: `83a2662` (ветка `b/dev-b`)
- Проблемы и решения: cookbook ждёт `conversation.created` и включает `server_vad`. ТЗ говорит «сразу session.update» и `turn_detection = null`. Взят формат аудиополей из cookbook/docs, режим хода — из ТЗ.
- Ключевые запросы к AI-ассистенту: «Dev A: `events.subscribe()` должен вернуть asyncio.Queue со словарями событий 6.5.» «Когда будет ключ, проверь reasoning.effort=none на живой сессии: если инструменты путаются, переключим на high.»

## 13:19 — Фаза 6, M10 tools и запасной голос
- Сделано: 14 функций 6.7, у каждой ответ с `say`, переходы `conversation.mode` по таблице 6.5. `POST /api/tools/{name}`, `/api/voice/transcribe`, `/api/voice/tts`, `/api/voice/fallback`. `voice_intents.py`: undo/why, yes/no в `confirming_rule` и `deciding`, иначе approve/reject → `decide`, затем answering/teaching/idle+rule. Coach в `voice.js`: Start voice, PTT пробелом и кнопкой, PCM16 24 кГц, очередь воспроизведения без щелчка, индикатор listening/thinking/speaking, запасной путь Web Speech → fallback → tts или `speechSynthesis`.
- Проверка: `len(TOOL_FUNCS)==14`. Намерения на 8 фразах совпали. `POST /api/tools/get_state` → 200, `say` есть, `error` про отсутствующий `store.get_state` (не выдуманное состояние). `POST /api/voice/fallback` `{"text":"why"}` → intent `explain`. Живые Grok-вызовы из tools заблокированы отсутствием ключа и модулей Dev A.
- Коммит: `46ad6a9` (tools, intents), `78aabdd` (coach/lesson JS). Ветка `b/dev-b`.
- Проблемы и решения: yes/no в режиме `confirming_rule` идёт в `confirm_rule`, а не в `decide`, иначе «да» на правило судьи не доходит до подтверждения. Это запасной голос; живая сессия вызывает tools сама.
- Ключевые запросы к AI-ассистенту: «Dev A: нужны `store.get_state/get_mode/set_mode`, `learner.learn/answer/teach/add_rule`, `exam.run/last/done`, `trust.on_confirm/on_reject/on_undo`, `db.undo_last`.» «Frontend, коуч: `<script src="/static/voice.js" data-mode="coach"></script>`. Кнопки: `data-voice="start"` и `data-voice="ptt"`.»

## 13:19 — Фаза 7, M11 e2e
- Сделано: `scripts/e2e.py` — урок Playwright от человека с фразами через `add_comment`, затем `stop_and_learn`, `answer_question`, отказ Lehrling на 3004, экзамен 11/12 с C9, teach, Geselle, правило C12, confirm, 3003 pending_approval, 3002 rejected, 3001 вопрос, teach про Travel, `undo_last`. На каждом шаге ✅/❌ и секунды.
- Проверка: `python3 scripts/e2e.py` → 0/13, каждый шаг `blocked: http://127.0.0.1:8000 is not serving`, код выхода 1. Два зелёных прогона невозможны: нет сервера Dev A и нет ключа. Зелёный отчёт не подменялся.
- Коммит: `43bb3ca` (ветка `b/dev-b`)
- Проблемы и решения: скрипт не поднимает свой каркас и не пропускает шаги молча.
- Ключевые запросы к AI-ассистенту: «Dev A: когда `./run.sh` отдаёт `/api/health` и `/finanzdesk`, я перегоню e2e. Без `XAI_API_KEY` stop_and_learn всё равно упадёт честно.»

## 14:02 — Живой xAI, e2e DOMAIN=med, существительное заявки, Percept-1
- Сделано: проверка ключа xAI без вывода значения. `scripts/e2e.py` читает номера и фразы из golden-файлов домена (`med_phrases.json` / `med_live.json`, для erp — пара erp). Урок 5001–5003, ответ про ровно 180, отказ Lehrling на 7004, экзамен 11/12 C9, teach, Geselle, правило «Patients over 75 always go to the doctor» с влиянием на C12, 7003 `to_doctor`, 7002 rejected, 7001 «не знаю», teach «Controlled substances always go to the doctor» → `to_doctor`, undo. Скрипт берёт домен у работающего `GET /api/domain`. В `tools.py` и `executor.py` слово invoice в репликах заменено на существительное из `ticket_field` (медицина: request). `app/percept_agent.py`: `mazed.PerceptSession`, 14 `@function_tool` на те же функции `tools.py`, события `speak:true` через `generate_reply`. `GET /api/voice/livekit_token` на комнату `lehrling`. `VOICE_PROVIDER` остаётся grok, `/ws/voice` не переключался.
- Проверка: `XAI_API_KEY` нет ни в окружении, ни в `.env`. Сеть не вызывалась. `chat_json` ping → `GrokUnavailable: XAI_API_KEY is not set`. `health_text` / `health_stt` / `health_tts` → `error: XAI_API_KEY is not set`. `/ws/voice` «hello» со звуковым ответом пропущен: без ключа сессия не открывалась. `GET /api/health` при `DOMAIN=med`: `voice_provider=grok`, `grok_voice=untested`. `POST /api/tools/start_lesson` → «Lesson started. Show me the requests and tell me why.» Пустой урок: «I haven't seen you finish a request yet.» Для erp существительное остаётся invoice. `GET /api/voice/livekit_token` → 503, в тексте нет ключей, сказано что Grok на `/ws/voice` не менялся. Пакет `livekit-plugins-mazed` импортируется, `build_tools()` даёт 14 имён. `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, `MAZED_API_KEY` пустые, комната не поднималась. `python3 scripts/e2e.py` против сервера `DOMAIN=med`: 2/13. Зелёные только `run_ticket 7004 refused` и `undo_last`. Урок: `/praxisdesk HTTP 404` (`static/praxisdesk.html` нет). Дальше честно: нет следа урока, нет навыка, экзамен не стартует, `app.learner.add_rule` нет, `confirm_rule` нет в `app.impact` / `app.learner` / `app.store`. Окно исполнителя не открылось: Playwright chromium не установлен. Загрузчик сценария отдельно проверен на erp (1001–1003, 3004/3003 pending_approval/3002/3001).
- Коммит: `0d6db5d` (ветка `cursor/med-e2e-percept-d4be`)
- Проблемы и решения: без ключа xAI живые ping/stt/tts/hello не подменяются. Без учётных данных LiveKit Percept не включается и не ломает Grok. Две фразы, которых нет в golden (правило судьи и teach про controlled substances / Travel), лежат в скрипте по домену; номера и фразы урока, ответ и объяснение C9 — из golden.
- Ключевые запросы к AI-ассистенту: «Frontend: нужен `static/praxisdesk.html` по 5M.1, сейчас `/praxisdesk` отдаёт 404.» «Dev A: нет `learner.add_rule` и `confirm_rule`.» «Нужны `XAI_API_KEY` и `LIVEKIT_URL` / `LIVEKIT_API_KEY` / `LIVEKIT_API_SECRET` / `MAZED_API_KEY` в окружении, не в git.»

## 14:07 — Живой xAI: ping, STT, TTS, голосовое hello
- Сделано: ключ лежит только в `.env` (файл в `.gitignore`). Живые вызовы chat, STT, TTS и `WS /ws/voice`. В `GrokVoice.start` сервер ждёт `session.updated`, прежде чем сказать браузеру «connected»: иначе `response.create` уходит в пустую сессию и ответа нет.
- Проверка: `chat_json` ping → `{"ok": true}` за 2.1 с, модель `grok-4.5`. TTS «hello» → 16128 байт mp3 за 0.7 с. Этот mp3 в WAV 24 кГц → STT «Hello.» за 0.3 с. `/api/health`: `grok_text=ok`, `stt=ok`, `tts=ok`, `voice_provider=grok`. `/ws/voice`: после «hello» пришло 12 аудиокадров, 491040 байт PCM, текст «Hello! I'm Lehrling…», инструмент `get_state`. В логах значения ключа нет.
- Коммит: вместе с этим исправлением ожидания сессии, ветка `cursor/med-e2e-percept-d4be`.
- Проблемы и решения: первый hello дал 0 байт звука, потому что звук ушёл на 400 мс раньше `session.updated`. Повтор после ожидания готовности — со звуковым ответом.
- Ключевые запросы к AI-ассистенту: ключ пришёл в чат; в журнал, коммит и PR он не пишется. LiveKit по-прежнему без учётных данных.
