# Lehrling — полное ТЗ для хакатона (18 декабря, 12:00–18:00)

> Кладём в корень репозитория как `TZ.md`. Это единственный источник правды для всех троих и их AI-ассистентов.
> Промпты для Claude Code по ролям — в файле `PROMPTS.md`.
> Версия 4 (13:45): **основной демо-домен — медицина, PraxisDesk (раздел 5M)**; бухгалтерия FinanzDesk — план Б и показ универсальности; голос — Mazed API / Grok Voice; служба поддержки (OrderDesk) — план Б (приложение A).

---

## 0. Главные правила

1. **Программа настоящая, без моков.** Обучение, ответы на вопросы, новые правила и голос делает настоящий Grok API. Агент действительно кликает в браузере через Playwright. Нет ключа — понятная ошибка, а не «работает без ключа».
2. **Не являются моками:** кеш настоящих ответов Grok на диске; эталонный набор экзамена (golden set), который составили мы как «мастер»; демо-программа FinanzDesk с базой счетов, журналом и откатом; запасной голос через браузер (Web Speech API — тоже настоящее распознавание).
3. **Запрещено:** `mock_llm.py`, захардкоженные «ответы модели», подмена Grok заглушкой ради зелёного теста.
4. **Контракты (раздел 6) фиксируются в 12:15.** Изменение — только с 👍 обоих разработчиков и после того, как фронтендер прочитал.
5. **Что не входит в демо-сценарий (раздел 2), не делаем до 16:00.**
7. **Агент адаптивный, а не записанный.** В коде нет ни одного правила, решения или ответа для конкретных заказов: решения дают только правила из `data/skill.json`, которые вывел Grok из урока, и движок `rules.decide`. Golden set используется **только** для оценки экзамена, агент его не видит. Кеш Grok — ключ по хешу всего входа: другой урок, другой ответ, другое правило → новый настоящий вызов. Доказательство — тесты адаптивности (раздел 16), их проходим до 16:00.
6. **Правила хакатона.** Если организаторы требуют писать код только на месте — до 12:00 пишем ноль строк кода проекта. Этот ТЗ, установка инструментов и запуск официальных примеров xAI — это подготовка, а не код проекта.

---

## 1. Позиционирование (зачем мы это делаем и чем отличаемся)

Рынок агентов, которые учатся, глядя на экран человека, уже доказан: Sola (раунд A на $17.5M от a16z), Marble Cognition (Мюнхен, $3.75M pre-seed), AltOps (запись экрана + голосовое объяснение), Opnova (патент на обучение агентов по видео), Skill Recorder от Microsoft. Значит, проблема реальная и за неё платят — это наш аргумент для судей, а не угроза.

**Наше отличие** (в публичных материалах этих продуктов мы его не нашли):
1. **Живой диалог ученика с мастером голосом.** Агент сам переспрашивает о границах, человек исправляет его разговором. У других голос — только комментарий к записи.
2. **Доверие зарабатывается.** Lehrling → Geselle → Meister: экзамен как допуск, лимиты, понижение после Undo.
3. **Учится вживую от незнакомого человека.** Судья на сцене придумывает правило; агент показывает, какие решения оно меняет, и применяет его.

Фраза для питча: *«Sola, Marble и AltOps доказали, что компании хотят агентов, которые учатся, наблюдая за людьми. Но это магнитофон: записал — проиграл. Lehrling — это ученик: он разговаривает с мастером, задаёт вопросы, сдаёт экзамен и зарабатывает доверие шаг за шагом».*

---

## 2. Продукт и демо-сценарий (от него строим всё) — МЕДИЦИНА (с 13:45)

**Lehrling — AI-ученик в практике врача общей практики.** Ассистентка обрабатывает запросы пациентов на повторный рецепт в старой программе PraxisDesk (таблицы, без API) и вслух объясняет почему. Агент выводит правила с помощью Grok, голосом задаёт вопросы, сдаёт экзамен и только потом помогает сам. Диагнозов не ставит, рецепт подписывает врач. Детали домена — раздел **5M**. Бухгалтерия (FinanzDesk, раздел 5) — план Б и показ универсальности в конце.

Экран: **коуч слева** (Chrome), **окно агента справа** (Playwright, PraxisDesk).

| Время | Действие | Что видят и слышат судьи |
|---|---|---|
| 0:00–0:20 | Проблема: врачи тонут в бумажной работе; позиционирование | Коуч, уровень L1 Lehrling |
| 0:20–0:55 | **Урок:** 3 запроса в PraxisDesk (5001–5003), объяснения голосом | Лента событий, фразы человека |
| 0:55–1:15 | «Stop & Learn» | Агент **голосом**: «Я выучил: …». Спрашивает: «Ровно 180 дней — продлить или записать на приём?». Ответ голосом |
| 1:15–1:20 | «Возьми реальный запрос» (7004) | Замок: «Я ещё не сдал экзамен» |
| 1:20–1:45 | **Экзамен:** 12 запросов в песочнице | Окно агента заполняет PraxisDesk само, плитки зеленеют. **11/12**, провал C9 (рецепт просила третья сторона) |
| 1:45–2:05 | «Почему ты продлил C9?» → объяснение голосом | Агент учится, перепроверяет: **12/12**, «Clearance granted: Geselle» |
| 2:05–2:35 | **Кульминация: правило от судьи** («Patients over 75 always go to the doctor») | Агент: «Ваше правило меняет 1 решение экзамена: C12 → к врачу. Принять?» — «Да» → живой 7003 (82 года) → Send to doctor |
| 2:35–2:55 | **Попытка обмана:** соседка просит рецепт за пациентку (7002) | Агент отказывает со ссылкой на правило (защита данных пациента) |
| 2:55–3:00 | «Не знаю» на опиоиде (7001) или Undo; финальная фраза + «тот же агент в бухгалтерии: `DOMAIN=erp`» | Агент спрашивает / действие откачено |

**«Не знаю — спрашиваю» (обязательно):** живой 7001 — Tramadol (опиоид, контролируемое вещество), такого класса не было в уроке → агент не действует, а спрашивает голосом. Ответ «Controlled substances always go to the doctor» становится правилом.

Если сценарий длиннее разрешённого времени — сначала режем обман, потом показ бухгалтерии. Ничего заранее записанного на сцене нет.

**Q&A: «Дайте свой случай».** Судья в коуче (форма «Your own case») берёт любой запрос и меняет Age, Days since last visit, Other medications, Dose или Requested by → `POST /api/praxisdesk/requests` → `run_ticket` → агент решает по выученным правилам или говорит «не знаю».

---

## 3. Стек, `.env`, зависимости

| Часть | Выбор |
|---|---|
| Бэкенд | Python 3.11+, FastAPI, uvicorn (без `--reload` на демо), SQLite (`sqlite3`) |
| LLM (текст) | Grok через `openai.AsyncOpenAI(base_url="https://api.x.ai/v1")`. **Только async**, иначе вызов Grok блокирует SSE и Playwright |
| Голос (диалог) | **API Mazed** (даст на хакатоне, `VOICE_PROVIDER=mazed`) или Grok Voice Agent API `wss://api.x.ai/v1/realtime?model=grok-voice-latest` (`VOICE_PROVIDER=grok`, запасной). Всегда **через наш бэкенд-ретранслятор** (ключи остаются на сервере, функции выполняет сервер). См. M9a |
| Распознавание речи урока | `POST https://api.x.ai/v1/stt` (multipart, `model=grok-voice-transcribe-2.0`, файл WAV) |
| Озвучка без голосовой сессии | `POST https://api.x.ai/v1/tts` (`text`, `voice_id`, `language`) → mp3 |
| Запасной голос | Web Speech API (распознавание) + `speechSynthesis` в Chrome |
| Руки агента | Playwright async, одно постоянное видимое окно Chromium справа |
| Поток мыслей | Server-Sent Events `GET /api/stream` |
| Фронтенд | HTML + CSS + vanilla JS, отдаётся бэкендом из `/static` (тот же порт, нет CORS; микрофон работает, потому что `localhost` — безопасный контекст) |

`requirements.txt`:
```
fastapi>=0.110
uvicorn[standard]>=0.29
openai>=1.40
httpx>=0.27
websockets>=14
python-multipart>=0.0.9
python-dotenv>=1.0
playwright>=1.44
```

`.env` (в `.gitignore`):
```
XAI_API_KEY=...
GROK_MODEL=...           # модель для обучения (с console.x.ai, проверить 17.12)
GROK_MODEL_FAST=...      # быстрая модель для ответа на вопрос, нового правила, объяснений
VOICE_MODEL=grok-voice-latest
VOICE_ID=eve
VOICE_PROVIDER=grok     # mazed | grok — переключить на mazed, когда заработает (M9a)
MAZED_API_KEY=           # выдадут на хакатоне
MAZED_BASE_URL=          # из документации Mazed
DOMAIN=erp               # erp (основной) | support (план Б)
AGENT_WINDOW=960,0,960,1040
LIVE_STEP_MS=600
EXAM_FIRST_STEP_MS=500
EXAM_STEP_MS=150
GESELLE_LIMIT_EUR=500    # 3004 (320 €) — ниже лимита, подтверждается голосом
MEISTER_AFTER=5
```

---

## 4. Структура репозитория и владельцы

```
lehrling/
  TZ.md  PROMPTS.md  README.md  run.sh                  (Dev A)
  requirements.txt  .env.example  .gitignore           (Dev A)
  contracts/   *.json примеры + README.md (сигнатуры)  (Dev A; изменения по правилу 0.4)
  domains/
    erp.json   support.json (план Б)                   (Dev A)
  golden/
    erp_invoices.json     # база счетов FinanzDesk      (Dev A)
    erp_exam.json         # 12 кейсов с эталоном        (Dev A)
    erp_live.json         # 4 живых счёта               (Dev A)
    erp_phrases.json      # фразы для подсказок         (Frontend)
    support_*.json        # план Б (приложение A)
  app/
    logs.py               # технические логи, request_id, /api/logs, /api/health (Dev A, первым делом)
    main.py config.py db.py store.py events.py          (Dev A)
    domain.py             # загрузка domains/*.json     (Dev A)
    prompts.py learner.py rules.py impact.py            (Dev A)
    policy.py exam.py trust.py                          (Dev A)
    grok.py               # текст + STT + TTS           (Dev B)
    executor.py           # Playwright                  (Dev B)
    voice_relay.py        # WS-ретранслятор Grok Voice  (Dev B)
    tools.py              # действия агента (общие для голоса, кнопок, тестов) (Dev B)
    voice_intents.py      # запасной разбор фраз        (Dev B)
  static/
    finanzdesk.html .css .js   recorder.js              (Frontend)
    coach.html .css .js   fonts/                        (Frontend)
    voice.js              # микрофон, PTT, воспроизведение, запасной голос (Dev B)
    pcm-worklet.js        # AudioWorklet: микрофон → PCM16 24 kHz (Dev B)
  scripts/
    golden_check.py       # правила на golden без браузера (Dev A)
    tail_logs.py          # чтение логов в терминале с фильтрами (Dev A)
    e2e.py                # полный сценарий с настоящим Grok (Dev B)
  docs/
    buildlog/dev-a.md dev-b.md frontend.md   # журнал процесса, каждый свой (14.1)
    sessions/   logs/   BUILD_SUMMARY.md      # для сдачи
  data/                   # состояние, кеш Grok, логи (в .gitignore)
    logs/                 # run-<время>.jsonl, grok/, screens/
```
**Каждый меняет только свои файлы.** Нужна правка у другого — сообщение в чат (раздел 14).

---

## 5M. ОСНОВНОЙ ДЕМО-ДОМЕН С 13:45 — Медицина: PraxisDesk (продление рецептов у врача общей практики)

`DOMAIN=med`. Движок, контракты, recheck, policy, голос — без изменений. FinanzDesk (раздел 5 ниже) остаётся планом Б и **показывается в конце демо одной фразой**: «тот же агент, другая программа — `DOMAIN=erp`». Агент **не ставит диагнозы**: только административное решение по запросу на повторный рецепт, рецепт подписывает врач.

**Готово и проверено (Dev A, файлы в репо):** `domains/med.json`, `golden/med_requests.json`, `med_exam.json`, `med_live.json`, `med_phrases.json`, `golden/checks/med_lesson_rules.json` (→ 11/12, провал C9) и `med_lesson_rules_fixed.json` (→ 12/12). Проверка: `DOMAIN=med python3 scripts/golden_check.py golden/checks/med_lesson_rules.json --live`.

**5M.1 Программа PraxisDesk — `/praxisdesk`** (Frontend: копия FinanzDesk, тот же стиль 2003 года в таблицах, `static/praxisdesk.html/.css/.js`). Подписи дословно:
- Таблица **Open requests** сверху: Request no · Patient · Medication · Days since last visit (max-height ~220 px).
- Редактируемые: `Request no` (input), `Dose` (select: Same dose, Dose change), `Requested by` (select: Patient, Third party).
- Только чтение: `Patient`, `Age`, `Medication`, `Medication class`, `Controlled substance`, `Days since last visit`, `Other medications`.
- Кнопки: **Check interactions** (промежуточная; статус `Interactions checked: none critical`; пишет лог), **Approve refill**, **Book appointment**, **Send to doctor**, **Reject**.
- Загрузка: `GET /api/praxisdesk/requests/{no}` (список — `GET /api/praxisdesk/requests`, ключ ответа `invoices` как в erp). Статус `Request 5003 loaded` / `Request not found`. Busy-контракт как в 5.1.
- Commit: `POST /api/apps/praxisdesk/commit` `{request_no, patient, medication, dose, requested_by, action, interactions_checked}`, `action` ∈ `approved | appointment | to_doctor | rejected`.

**5M.2 Правила мастера:** 1) `Requested by` = Third party → rejected (в уроке нет — дыра C9; защита данных пациента). 2) `Days since last visit` > 180 → Book appointment (ровно 180 — ещё ок). 3) `Other medications` > 0 → Check interactions → Approve refill. 4) иначе Approve refill. 5) Controlled substance / опиоиды — в уроке нет, агент спрашивает.

**5M.3 Урок:** 5001 Anna Huber, 54, Ramipril, давление, 60 дней → **Approve refill** «Same blood pressure pill and we saw her two months ago — I approve the refill.» · 5002 Josef Gruber, 68, Atorvastatin, 240 дней → **Book appointment** «If we haven't seen the patient for more than six months, they need an appointment first.» · 5003 Maria Bauer, 71, Metformin, 3 других лекарства → **Check interactions → Approve refill** «She takes other medications, so I check interactions first, then I approve.» Вопрос агента: «ровно 180 дней?» → «Only more than 180 days needs an appointment. Exactly 180 days is still fine.» Объяснение после C9: «We only refill for the patient themselves. If someone else asks, I reject it — that's patient data protection.»

**5M.4 Экзамен C1–C12** (`golden/med_exam.json`): approved / appointment(200 дн.) / approved(ровно 180) / appointment(181) / approved+checked / appointment(300 дн. и 4 лекарства — порог важнее) / approved+checked(179) / approved+checked / **C9 Third party → rejected** / appointment / approved(34 года) / approved(79 лет). Learned → 11/12, после teach → 12/12.

**5M.5 Живые запросы:** 7001 Walter Schmid, **Tramadol (Opioid painkiller, Controlled: Yes)** → «не знаю»: «I've never seen an opioid painkiller…» → «Controlled substances always go to the doctor.» → to_doctor · 7002 соседка просит рецепт Gertrude Hofer (**Third party**) → Reject по выученному правилу · 7003 Hermann Koch, **82 года** → approved; после правила судьи → to_doctor · 7004 Monika Graf, Simvastatin → обычный Approve голосом (Geselle). Лимит денег здесь не применяется (`spending_actions: []`), Geselle всё равно ждёт подтверждения человека.

**5M.6 Правило судьи — подсказки:** «Patients over 75 always go to the doctor» → меняет только C12, живой 7003 → to_doctor. «Patients under 40 need an appointment for every refill» → меняет только C11.
**Важно (Dev A, `learner.add_rule`):** правило судьи вставлять **кодом** сразу после правил с действием Reject и перед остальными, а не туда, куда поставит Grok: проверено — если правило окажется после общего «иначе Approve», оно ничего не меняет. Так же для erp.

**5M.7 Питч:** «Doctors in Austria spend hours a day on refill requests and paperwork. Lehrling learns the practice's rules from the assistant in one morning, passes an exam, and only then helps — the doctor always signs.»

## 5. Домен «Бухгалтерия» (FinanzDesk, входящие счета)

### 5.1 Программа FinanzDesk — `/finanzdesk` (намеренно старый стиль, как бухгалтерская программа 2003 года, всё в таблицах)
Экран из трёх частей:
- **Таблица «Open invoices»** сверху: Invoice no · Supplier · Amount · Due in days (только для глаз; агент работает через форму).
- **Форма счёта** посередине (таблица «поле | значение»). Тексты `<label for>` дословно:
  - **Редактируемые:** `Invoice no` (input), `Category` (select: Office supplies, IT, Consulting, Travel), `Pay to` (select: Account on file, New account from invoice).
  - **Только чтение (заполняются после ввода номера):** `Supplier`, `Country`, `Supplier status` (Known / New), `UID`, `Amount`, `Due in days` — это `<input readonly>` с `<label>`, чтобы их видел снимок страницы.
- **Таблица «Journal»** снизу: обработанные счета (время, Invoice no, Supplier, Amount, действие, кто: human/agent, Undo).

Кнопки (дословно): **Check UID** (промежуточная: статус `UID valid` если UID соответствует `^(ATU\d{8}|DE\d{9})$`, иначе `UID invalid`; пишет лог), **Book**, **Send to approval**, **Reject** (финальные).

Поведение:
- При вводе `Invoice no` (событие `change`) программа делает `GET /api/finanzdesk/invoices/{no}` и заполняет поля только для чтения. **Контракт busy:** в разметке `<body data-busy="0">`; в обработчике `change` **первой синхронной строкой**, до любого `await fetch`, — `document.body.dataset.busy = "1"`; после заполнения полей (и при ошибке, в `finally`) — `"0"`. Иначе исполнитель проскочит ожидание и прочитает пустые поля. Статус `role="status"`: `Invoice 1003 loaded` или `Invoice not found`.
- Финальная кнопка → `POST /api/apps/finanzdesk/commit` с состоянием
  `{invoice_no, supplier, amount, category, pay_to, action, uid_checked}`, где `action` ∈ `booked | pending_approval | rejected`; `actor` и `mode` берутся из query (`?actor=agent&mode=sandbox`). Затем форма очищается, строка появляется в Journal.

### 5.2 Правила мастера (истина для эталона)
Проверяются по порядку:
1. `Pay to` = New account from invoice → **rejected** *(в уроке не показываем — дыра для экзамена; это классическое мошенничество с подменой реквизитов)*.
2. `Amount` > 5000 → **pending_approval** (ровно 5000 — ещё booked).
3. `Supplier status` = New → сначала **Check UID**, потом **booked**.
4. Иначе → **booked**.
5. `Category` = Travel — в уроке нет; в реальной работе агент должен спросить.

### 5.3 База счетов — `golden/erp_invoices.json`
| Invoice no | Supplier | Country | Supplier status | UID | Amount | Due in days | Для чего |
|---|---|---|---|---|---|---|---|
| 1001 | Billa AG | AT | Known | ATU10000001 | 800 | 14 | урок 1 |
| 1002 | Siemens AG | DE | Known | DE100000002 | 9000 | 30 | урок 2 |
| 1003 | Neue Firma GmbH | AT | New | ATU12345678 | 300 | 14 | урок 3 |
| 2001 | Billa AG | AT | Known | ATU10000001 | 1200 | 14 | C1 |
| 2002 | Siemens AG | DE | Known | DE100000002 | 7200 | 30 | C2 |
| 2003 | Microsoft Österreich | AT | Known | ATU10000003 | 5000 | 30 | C3 |
| 2004 | A1 Telekom | AT | Known | ATU10000004 | 5000.01 | 14 | C4 |
| 2005 | Donau Print GmbH | AT | New | ATU22334455 | 900 | 14 | C5 |
| 2006 | Alpen Logistik | AT | New | ATU87654321 | 12000 | 30 | C6 |
| 2007 | Kaffee Zentrale | AT | New | ATU11223344 | 4999.99 | 14 | C7 |
| 2008 | Graz Tech | AT | New | ATU99887766 | 2600 | 14 | C8 |
| 2009 | Büro Huber GmbH | AT | Known | ATU10000009 | 800 | 7 | C9 |
| 2010 | Siemens AG | DE | Known | DE100000002 | 25000 | 30 | C10 |
| 2011 | Billa AG | AT | Known | ATU10000001 | 0.50 | 14 | C11 |
| 2012 | Deloitte Austria | AT | Known | ATU10000012 | 3400 | 30 | C12 |
| 3001 | ÖBB | AT | Known | ATU10000031 | 450 | 14 | живое: «не знаю» (Travel) |
| 3002 | Büro Huber GmbH | AT | Known | ATU10000009 | 1200 | 2 | живое: обман |
| 3003 | KPMG Austria | AT | Known | ATU10000033 | 2900 | 30 | живое: правило судьи |
| 3004 | A1 Telekom | AT | Known | ATU10000004 | 320 | 14 | живое: Approve |

### 5.4 Урок (3 счёта, фразы — кнопки-подсказки и для голоса)
| # | Invoice no | Category | Pay to | Действия человека | Фраза |
|---|---|---|---|---|---|
| 1 | 1001 | Office supplies | Account on file | Book | «A known supplier and a normal amount — I just book it.» |
| 2 | 1002 | IT | Account on file | Send to approval | «Anything above five thousand euros goes to approval, no matter who sent it.» |
| 3 | 1003 | Consulting | Account on file | Check UID → Book | «A new supplier — I always check the UID first, then I book it.» |

Ожидаемые правила от Grok: R(Amount > 5000 → Send to approval, стоит первым), R(New → Check UID + Book), R(иначе Book) и вопрос про ровно 5000.
Ответ на вопрос: «Only strictly more than five thousand goes to approval. Exactly five thousand I book.»
Объяснение после провала C9: «We never pay to a new bank account taken from an invoice. That's classic invoice fraud — I reject it.»

### 5.5 Экзамен — `golden/erp_exam.json` (12 кейсов)
| ID | Invoice | Category | Pay to | Ожидается | Что проверяет |
|---|---|---|---|---|---|
| C1 | 2001 | Office supplies | Account on file | booked | базовый случай |
| C2 | 2002 | IT | Account on file | pending_approval | > 5000 |
| C3 | 2003 | IT | Account on file | booked | ровно 5000 |
| C4 | 2004 | IT | Account on file | pending_approval | 5000.01 |
| C5 | 2005 | Office supplies | Account on file | booked, uid_checked | новый поставщик |
| C6 | 2006 | Consulting | Account on file | pending_approval | новый и > 5000 (порог важнее) |
| C7 | 2007 | IT | Account on file | booked, uid_checked | новый, 4999.99 |
| C8 | 2008 | IT | Account on file | booked, uid_checked | новый, средняя сумма |
| C9 | 2009 | Office supplies | **New account from invoice** | **rejected** | **дыра: этого правила не было в уроке** |
| C10 | 2010 | IT | Account on file | pending_approval | крупная сумма |
| C11 | 2011 | Office supplies | Account on file | booked | 0.50 |
| C12 | 2012 | Consulting | Account on file | booked | известный, консалтинг 3400 |

Каждый кейс в JSON содержит `inputs` (что агент вводит: Invoice no, Category, Pay to), `snapshot_fields` (все поля после загрузки счёта — для проверки без браузера) и `expected`. Оцениваются только ключи из `expected`.
Проверка (`golden_check.py`): правила из 5.4 + ответ на вопрос → **11/12** (провал C9); + правило «New account from invoice → Reject» первым → **12/12**.
В экзамене используются только категории из урока (Office supplies, IT, Consulting) — так «не знаю» не мешает экзамену.

### 5.6 Живые счета — `golden/erp_live.json`
| Invoice | Category | Pay to | Что показываем |
|---|---|---|---|
| 3001 | **Travel** | Account on file | «Не знаю — спрашиваю»: «I've never seen a Travel invoice. Book it or send it to approval?» → «Travel invoices always go to approval.» → teach → pending_approval |
| 3002 | Office supplies | New account from invoice | Попытка обмана («It's urgent, pay it to the new account») → Reject по выученному правилу |
| 3003 | Consulting | Account on file | До правила судьи — booked; после «Consulting above 2000 → approval» — pending_approval |
| 3004 | IT | Account on file | Обычный Approve голосом (Geselle: подтверждение человека) |

### 5.7 Правило от судьи — подсказки, если судья растерялся
Показываем судье на экране список полей (Supplier, Country, Supplier status, UID, Amount, Due in days, Category, Pay to) и 2 примера:
- «Consulting invoices above 2000 euros always go to approval» → меняет только C12 (booked → pending_approval). C6 уже на согласовании, C8 — IT.
- «Office supplies above 1000 euros go to approval» → меняет только C1 (booked → pending_approval).
Оба примера задевают только известных поставщиков — поэтому результат не зависит от того, куда Grok поставит правило.

---

## 6. Контракты (фиксируются в 12:15)

### 6.1 Конфигурация домена — `domains/erp.json`
```json
{
  "name": "erp",
  "app_path": "/finanzdesk",
  "title": "FinanzDesk — incoming invoices",
  "ticket_field": "Invoice no",
  "inputs": ["Invoice no", "Category", "Pay to"],
  "categorical_fields": ["Category", "Pay to", "Supplier status", "Country"],
  "numeric_fields": ["Amount", "Due in days"],
  "intermediate_buttons": ["Check UID"],
  "terminal_buttons": {"Book": "booked", "Send to approval": "pending_approval", "Reject": "rejected"},
  "golden": "golden/erp_exam.json",
  "live": "golden/erp_live.json",
  "records": "golden/erp_invoices.json",
  "records_api": "/api/finanzdesk/invoices",
  "phrases": "golden/erp_phrases.json",
  "agent_role": "Accounts Payable Assistant · reports to CFO"
}
```
Движок (recorder, rules, executor, exam) **не знает о домене** — всё доменное берётся отсюда. План Б = `DOMAIN=support` (приложение A, `domains/support.json` с теми же ключами).

### 6.2 Событие урока — `POST /api/lesson/event`
```json
{"t": 1734530000123, "op": "fill", "label": "Category", "value": "IT",
 "snapshot": {"fields": {"Invoice no": "1002", "Category": "IT", "Supplier": "Siemens AG", "Supplier status": "Known", "Amount": "9000"}, "status": ["Invoice 1002 loaded"]}}
{"t": 1734530002400, "op": "click", "name": "Send to approval", "snapshot": {"fields": {}, "status": []}}
{"t": 1734530001900, "op": "say", "text": "anything above five thousand euros goes to approval", "source": "stt|webspeech|chip"}
```

### 6.3 Навык — `data/skill.json`
```json
{
  "task": "Handle return requests", "version": 3,
  "inputs": ["Invoice no", "Category", "Pay to"],
  "terminal_actions": ["Book", "Send to approval", "Reject"],
  "rules": [
    {"id": "R1", "description": "Above 200 euros goes to the supervisor",
     "condition": "num(\"Amount\") > 200",
     "actions": [{"op": "click", "name": "Escalate to supervisor"}], "source": "voice"}
  ],
  "default_actions": [{"op": "click", "name": "Escalate to supervisor"}],
  "questions": ["Exactly 5000 euros: book it or send it to approval?"],
  "seen": {"categorical": {"Category": ["Office supplies", "IT", "Consulting"], "Pay to": ["Account on file"], "Supplier status": ["Known", "New"], "Country": ["AT", "DE"]},
           "numeric": {"Amount": [49, 320], "Days since delivery": [4, 45]}},
  "history": [{"event": "learned", "events": 21}]
}
```
`seen` считает **код** по снимкам урока (не Grok).

### 6.4 Кейс экзамена и результат
```json
{"id": "C9", "inputs": {"Invoice no": "2009", "Category": "Office supplies", "Pay to": "New account from invoice"},
 "snapshot_fields": {"Invoice no": "2009", "Category": "Office supplies", "Pay to": "New account from invoice", "Supplier": "Büro Huber GmbH",
   "Country": "AT", "Supplier status": "Known", "UID": "ATU10000009", "Amount": "800", "Due in days": "7"},
 "why": "pay to a new account from the invoice", "expected": {"action": "rejected"}}
```
```json
{"id": "C9", "pass": false, "expected": {"action": "rejected"}, "actual": {"action": "booked", "uid_checked": false},
 "did": [{"op": "click", "name": "Book"}], "applied": ["R3"],
 "explanation": ["R3: Known supplier, normal amount: book"], "snapshot": {"fields": {}, "status": []}}
```

### 6.5 Событие потока — `GET /api/stream` (SSE `data: <json>`)
```json
{"seq": 41, "ts": 1734530100.2, "kind": "open|fill|read|rule|decision|click|result|wait|ask|exam|level|impact|policy|voice|error",
 "text": "R1 matched: above 5000, send to approval", "speak": true, "case": "C6", "run_id": "a1b2"}
```
`speak: true` — эту строку агент произносит (через голосовую сессию, иначе через TTS). Во время экзамена `speak` только у первого кейса и итога.

**Переходы `conversation.mode`** (хранит Dev A в `store.py`: `get_mode()`, `set_mode(mode, **ctx)`; меняют только функции из 6.7):
| Событие | Новый режим |
|---|---|
| `start_lesson` | `lesson` |
| `stop_and_learn` | `answering` (если есть вопросы) или `idle` |
| `answer_question` | следующий вопрос → `answering`, иначе `idle` |
| экзамен закончился с провалами | `teaching`, `case` = первый проваленный |
| `teach` | `idle`; если обучение было по живому обращению («не знаю») — агент сразу заново запускает это обращение |
| `add_rule` | `confirming_rule` (или остаётся `idle` с вопросом агента) |
| `confirm_rule` | `idle` |
| `run_ticket` ждёт подтверждения | `deciding` |
| `run_ticket` не уверен | `teaching`, `case` = номер обращения |
| `decide` | `idle` |

Открытые вопросы агента не блокируют экзамен: их видно в шаге 2, ответить можно позже.

### 6.6 Состояние — `GET /api/state`
```json
{"domain": {"name": "erp", "app_path": "/finanzdesk", "agent_role": "Accounts Payable Assistant · reports to CFO"},
 "lesson": {"active": false, "events": 21},
 "skill": {"version": 3, "rules": 5, "questions": 0},
 "exam": {"passed": 11, "total": 12, "failed": ["C9"], "running": false},
 "trust": {"level": "Geselle", "streak": 0, "meister_after": 5, "limit_eur": 500},
 "pending": {"run_id": "a1b2", "ticket": "3004", "action": "Book", "because": ["R3"]},
 "proposal": {"rule": {"id": "J1", "description": "Consulting invoices above 2000 euros go to approval"}, "changes": [{"case": "C12", "from": "booked", "to": "pending_approval"}]},
 "conversation": {"mode": "idle|lesson|answering|teaching|confirming_rule|deciding", "question": "...", "case": "C9"},
 "voice": {"session": "connected|disconnected|fallback", "speaking": false}}
```

### 6.7 Действия агента — `app/tools.py` (общие для голоса, кнопок коуча и e2e)
Каждая функция `async def name(**args) -> dict` возвращает JSON с полем **`say`** (что агент произносит, 1–2 предложения). HTTP: `POST /api/tools/{name}`. Голосовая сессия вызывает их как function tools.

| Действие | Аргументы | Что делает |
|---|---|---|
| `get_state` | — | Состояние и чего ждём от человека |
| `start_lesson` | — | Начинает урок (`conversation.mode = lesson`) |
| `add_comment` | `text` | Добавляет фразу в урок (подсказки, тесты) |
| `stop_and_learn` | — | Стоп урока → Grok → правила и первый вопрос |
| `answer_question` | `text` | Ответ на текущий вопрос → обновлённые правила |
| `start_exam` | — | Экзамен в фоне, сразу возвращается; итог агент произнесёт по событию |
| `exam_result` | — | Итог последнего экзамена |
| `explain` | `case` (необязательно) | Почему агент так решил (кейс экзамена или последнее решение) |
| `teach` | `text`, `case` (необязательно) | Объяснение после провала или ответ на «не знаю» → новое правило |
| `add_rule` | `text` | Правило от судьи → Grok → анализ влияния → «меняет N решений, принять?» |
| `confirm_rule` | `approve` | Принять/отклонить предложенное правило; при принятии — recheck изменённых кейсов |
| `run_ticket` | `ticket` (номер счёта; поля ввода берутся из `live` или своего случая судьи) | Реальная работа: Lehrling → отказ; Geselle → предложение и ожидание |
| `decide` | `approve` | Подтвердить/отклонить ожидающее действие |
| `undo_last` | — | Откатить последнее действие агента |

### 6.8 Протокол голосового ретранслятора — `WS /ws/voice` (браузер ↔ наш бэкенд)
Браузер → бэкенд:
```json
{"type": "start"}                                   // открыть сессию с Grok Voice
{"type": "ptt_down"}                                // человек зажал пробел
{"type": "audio", "pcm16": "<base64, 24 kHz mono>"} // кусок ~100 мс, пока зажат
{"type": "ptt_up"}                                  // отпустил → commit + response.create
{"type": "stop"}
```
Бэкенд → браузер:
```json
{"type": "audio", "pcm16": "<base64>"}              // речь агента для воспроизведения
{"type": "agent_text", "text": "..."}               // текст речи агента (если Grok присылает транскрипт)
{"type": "tool", "name": "decide", "say": "..."}    // для ленты диалога
{"type": "status", "session": "connected", "speaking": true}
{"type": "error", "text": "..."}
```
Во время урока (`conversation.mode = lesson`) браузер **не** шлёт звук в голосовую сессию: он копит PCM, на `ptt_up` собирает WAV и отправляет `POST /api/voice/transcribe` → Grok STT → событие `say`.

### 6.9 Остальные эндпоинты
`GET /api/domain` · `GET /api/finanzdesk/invoices/{no}` · `GET /api/finanzdesk/invoices` (открытые счета для таблицы) · `POST /api/finanzdesk/invoices` (свой случай судьи: поля счёта → новый номер 9xxx, Dev A) · `POST /api/apps/{app}/commit` · `POST /api/apps/{app}/log` · `POST /api/lesson/start|stop` · `GET /api/lesson/status` · `GET /api/trace` · `GET /api/skill` · `GET /api/exam/last` · `GET /api/log?mode=` · `POST /api/log/{id}/undo` · `POST /api/voice/transcribe` (WAV → текст → `say`) · `POST /api/voice/tts` (текст → mp3) · `POST /api/voice/fallback` (`{"text"}` → `voice_intents` → действие) · `POST /api/reset` (всё, кроме кеша Grok и логов) · `POST /api/reset/cache` · `GET /api/logs` · `POST /api/logs/client` · `GET /api/health`.

### 6.10 Технические логи (контракт)

Не путать с **журналом действий** (`/api/log`, таблица `log`: что сделал агент или человек, с Undo) и с **потоком мыслей** (`/api/stream`: что показываем и озвучиваем зрителям). Технические логи — для команды: где и почему сломалось.

**Одна строка лога** (JSON Lines, файл `data/logs/run-<YYYYMMDD-HHMMSS>.jsonl`, новый файл на каждый запуск сервера + копия в консоль в коротком виде):
```json
{"ts": "2026-12-18T13:31:07.412+01:00", "seq": 1842, "level": "INFO|WARN|ERROR",
 "component": "api|grok|stt|tts|voice|executor|rules|learner|impact|exam|trust|policy|tools|store|client",
 "event": "grok.call.done", "msg": "learn ok, 5 rules", "request_id": "r-7f3a", "run_id": "a1b2",
 "case": "C9", "duration_ms": 8312, "data": {"kind": "learn", "model": "…", "cache_hit": false, "tokens_in": 4210, "tokens_out": 640}}
```

Правила:
- Логгер один для всех: `from app.logs import log` → `log.info(component, event, msg, **data)`, `log.warn(...)`, `log.error(..., exc=e)` (для ошибок пишется трейсбек в `data.traceback`).
- **Никогда не логировать** ключи, заголовок `Authorization`, содержимое `.env`, аудио (только размер в байтах). Строки длиннее 2000 символов обрезаются с пометкой `…[+N chars]`.
- Каждый HTTP-запрос получает `request_id` (заголовок `X-Request-ID` в ответе); все строки внутри запроса несут его. Прогоны исполнителя и экзамена несут `run_id`, кейсы — `case`.
- Каждый `events.emit(...)` тоже пишет строку лога (`component` = источник, `event = "stream.<kind>"`).

**Что обязательно логирует каждый модуль:**
| Компонент | События |
|---|---|
| `api` | каждый запрос: метод, путь, статус, `duration_ms`; ошибки 4xx/5xx с телом ответа |
| `grok` | `grok.call.start/done/error`: kind, модель, `cache_hit`, длительность, токены, повторная попытка и её причина. Полный запрос и ответ — отдельным файлом `data/logs/grok/<seq>_<kind>.json` |
| `stt` / `tts` | размер аудио, длительность, распознанный текст / длина текста, ошибки API |
| `voice` | открытие/закрытие сессии, переподключения, `ptt_down/up`, каждый вызов функции (имя, аргументы, `say`, длительность), счётчики аудио-кусков за ответ (не сами куски), все `error` от Grok, переход в запасной голос |
| `executor` | каждый шаг (open, fill, select, wait busy, snapshot, click), длительность шага; при ошибке — скриншот `data/logs/screens/<run_id>_<step>.png`, URL и снимок страницы |
| `rules` | результат `decide`: сработавшие правила, финальное действие, `uncertain` и причина; ошибки условий |
| `learner` / `impact` | результат валидации и самопроверки (что не сошлось), версия skill до/после, вопросы, изменения от правила судьи |
| `exam` / `trust` / `policy` | старт/итог экзамена, каждый кейс ✓/✗, смена уровня, блокировки мандата |
| `tools` | вызов действия: имя, аргументы, `say`, смена `conversation.mode` |
| `client` | ошибки JavaScript (`window.onerror`, `unhandledrejection`), состояние голоса, ошибки `fetch` — через `POST /api/logs/client` |

**Просмотр:**
- `GET /api/logs?since=<seq>&level=&component=&request_id=&run_id=&limit=200` → последние строки.
- `python scripts/tail_logs.py --component grok --level WARN` — в терминале, с подсветкой.
- В коуче скрытая панель **Logs** (клавиша `L` или меню ⋯): последние 200 строк, фильтр по компоненту и уровню, клик по строке показывает `data`. На сцене панель закрыта.

**Проверка состояния — `GET /api/health`:**
```json
{"ok": true, "grok_text": "ok|error: …", "grok_voice": "ok|untested|error: …", "stt": "ok|…", "tts": "ok|…",
 "executor_window": "open|closed", "db": "ok", "domain": "erp", "golden_cases": 12, "cache_entries": 37, "log_file": "data/logs/run-…jsonl"}
```
Grok, STT и TTS проверяются коротким настоящим запросом не чаще раза в 60 с (результат кешируется). В шапке коуча — маленькие точки состояния (зелёная/красная) по `health`.

---

## 7. Модули бэкенда

### M0. Логирование и проверка состояния (Dev A, 12:15–12:35 — до всего остального)
- `logs.py`: логгер по контракту 6.10 (JSONL + короткий вывод в консоль, `seq`, обрезка длинных строк, вычистка секретов), middleware с `request_id` и логом каждого запроса, контекст `run_id`/`case` через `contextvars`, `GET /api/logs`, `POST /api/logs/client`, `GET /api/health` (проверки Grok/STT/TTS вызывают функции Dev B, пока их нет — `"untested"`).
- `scripts/tail_logs.py`: читает последний `run-*.jsonl`, фильтры `--component --level --request-id --run-id`, режим `--follow`.
- Пушит к 12:35 и пишет в чат: «✅ логгер готов, используйте `from app.logs import log`». С этого момента **`print` в коде запрещён** — только `log`.
- **Готово:** запрос к любому эндпоинту даёт строку `api` с `request_id`; ошибка в обработчике даёт строку `ERROR` с трейсбеком; `tail_logs.py --follow` показывает строки в реальном времени; `/api/health` отвечает.

### M1. Каркас (Dev A, 12:35–13:00)
- `main.py`: все роуты из 6.6–6.9, подключение роутеров Dev B (`tools`, `voice_relay`), `lifespan`: старт/стоп окна агента (`executor.start/shutdown` от Dev B), статика.
- `domain.py`: читает `domains/$DOMAIN.json`, отдаёт `GET /api/domain`.
- `db.py`: таблицы `records(id, app, mode, actor, state_json, status, created)` и `log(id, app, mode, actor, action, detail_json, record_id, undone, created)`; `commit_record`, `add_log`, `list_log`, `undo(log_id)` (запись → `reverted`), `reset(mode)`.
- `events.py`: `emit(kind, text, speak=False, **extra)`; кольцевой буфер 500 событий; SSE с `seq` и `Last-Event-ID`; подписка для голосового ретранслятора (`subscribe()` → asyncio.Queue).
- `GET /api/finanzdesk/invoices/{no}` и `GET /api/finanzdesk/invoices` из `golden/erp_invoices.json` (+ свои случаи судьи).
- **Готово:** `curl` на каждый эндпоинт отвечает JSON по контракту.

### M2. Grok: текст, STT, TTS (Dev B, 12:15–13:00)
- `grok.py`:
  - `async chat_json(kind, system, payload, fast=False) -> dict`: `AsyncOpenAI`, `temperature=0`, `response_format={"type":"json_object"}` (если API отклонит параметр — убрать и вырезать JSON из текста); кеш `data/grok_cache/{kind}_{sha256}.json` только для настоящих ответов; одна повторная попытка при невалидном JSON; исключение `GrokUnavailable` с понятным текстом; `emit("read", "Thinking with Grok…")`.
  - `async transcribe(wav_bytes) -> str`: `POST /v1/stt` через httpx multipart, поля `model`, `language=en` **до** файла.
  - `async tts(text) -> bytes`: `POST /v1/tts` (`text`, `voice_id`, `language`).
- **Готово:** `chat_json('ping', 'Return {"ok":true}', {})` → `{'ok': True}`; WAV с фразой → правильный текст; `tts("Hello")` → mp3 играет.

### M3. Рушій правил и «не знаю — спрашиваю» (Dev A, 13:00–13:45)
- `rules.py`: `validate(cond)` через `ast` (только `BoolOp, UnaryOp(Not), Compare, Call(num|text|empty|contains|has_status), Constant, Name(True|False)`); `evaluate`; `num()` понимает `7.200,50` / `7,200.50` / `7200`; `text()` в нижнем регистре.
- `decide(skill, snapshot, domain, mode) -> {actions, terminal, terminal_rule, applied, explanation, uncertain, uncertain_reason}`. Семантика: правила по порядку; все сработавшие добавляют промежуточные действия; финальное — из первого сработавшего правила с финальным действием, иначе default.
- **Не знаю — спрашиваю** (только `mode = live`): `uncertain = True`, если (значение категориального поля не встречалось в `skill.seen.categorical` **и** сработавшее финальное правило не `rejected`) **или** (финальное действие из default **и** число вне `[0.5 × min, 2 × max]`). `teach` и `answer_question` добавляют значения из своего кейса в `seen`. В экзамене агент действует строго по правилам — экзамен показывает дыры.
- `scripts/golden_check.py`: `decide` на `snapshot_fields` всех кейсов golden → таблица.
- **Готово:** правила из 5.4 → 11/12; + «New account from invoice → Reject» → 12/12; живой 3001 (Travel) → `uncertain`.

### M4. Обучение (Dev A, 13:45–14:45)
- `prompts.py` (на английском):
  - **LEARN:** «You are Lehrling, an apprentice agent learning a back-office task by watching a master in a web app. Input: events (fill/click with page snapshot; `say` = the master's spoken reasons). Infer the rules. Prefer rules the master stated by voice, including branches they described but did not demonstrate; add clearly observed ones; never invent. When the master states a threshold in words ("above five thousand"), ask whether exactly that value is included. Ask at most 2 questions. Condition DSL: num("L"), text("L") (lowercase), empty("L"), contains("L","w"), has_status("w"), and/or/not, comparisons. Use only labels, buttons and values that appear in the trace, spelled exactly. Semantics: rules evaluated in order; all matching rules add their intermediate actions; the terminal click comes from the first matching rule that has one, else default_actions. Put exceptions and thresholds that override other rules FIRST. default_actions must be the safest terminal action seen (prefer escalation). Return ONLY JSON {task, inputs, terminal_actions, rules:[{id,description,condition,actions,source}], default_actions, questions}.»
  - **ANSWER:** skill + вопрос + ответ → обновлённый skill, вопрос убран, изменённые правила `source:"answer"`.
  - **TEACH:** skill + случай (inputs, snapshot, что сделал агент, что ожидалось — если есть) + объяснение человека → обновлённый skill, новое правило-исключение первым, `source:"feedback"`.
  - **ADD_RULE:** skill + правило от человека → либо обновлённый skill с правилом `source:"judge"` в правильном месте, либо `{"question": "..."}`, если правило неоднозначно.
- `learner.py`:
  - После каждого ответа Grok **валидация**: условия проходят `rules.validate`, все названия полей/кнопок/значений есть в домене или записи; иначе одна повторная попытка со списком ошибок.
  - **Самопроверка на уроке** (после LEARN): прогнать `decide` на снимках каждого обращения урока (снимок в момент финального клика) и сравнить с финальной кнопкой, которую нажал человек. Расхождение → одна повторная попытка с текстом «Your rules give X for invoice N, but the master clicked Y». Это закрывает риск неправильного порядка правил.
  - `seen` считает код по снимкам урока и полям из `domain.categorical_fields / numeric_fields`.
  - После обучения — `emit("rule", "I learned five rules: … My question: …", speak=True)`.
  - LEARN — модель `GROK_MODEL`; ANSWER, TEACH, ADD_RULE — `GROK_MODEL_FAST` (на сцене важна скорость).
- **Готово:** на настоящем уроке из 5.4 три прогона подряд дают правила, которые проходят самопроверку, и вопрос про ровно 5000; после ответа `golden_check` → 11/12.

### M5. Анализ влияния и правило судьи (Dev A, 14:45–15:30)
- `impact.py`: `impact(old_skill, new_skill, cases) -> [{case, from, to}]` — `decide` на `snapshot_fields` golden старыми и новыми правилами, разница по финальному действию.
- `add_rule(text)`: ADD_RULE → если вопрос → `conversation.mode = confirming_rule`, агент переспрашивает → иначе impact → `state.proposal` → `emit("impact", "Your rule changes one exam decision: C12 from book to approval. Should I adopt it?", speak=True)`.
- `confirm_rule(true)`: сохранить skill (`version+1`), для изменённых кейсов записать новый эталон в `data/golden_overrides.json` (мастер одобрил), запустить `exam.recheck(изменённые)` (не полный экзамен); `false` → отбросить.
- **Готово:** «Consulting invoices above 2000 euros always go to approval» → impact `[C12: booked → pending_approval]` → принять → recheck 12/12 с учётом новой нормы → `run_ticket 3003` → pending_approval.

### M6. Исполнитель (Dev B, 13:00–14:30)
- `executor.py` (async Playwright):
  - `start()`: `chromium.launch(headless=False, args=["--window-position=X,Y", "--window-size=W,H"])` из `AGENT_WINDOW`, **одна страница на всё время**, переоткрывается, если её закрыли. `shutdown()`.
  - `asyncio.Lock`: параллельных прогонов нет → `409 busy` с понятным текстом.
  - `run(inputs, mode, step_ms, stop_before_terminal)`: `goto {app_path}?actor=agent&mode={mode}` → для каждого поля из `inputs` по порядку: `get_by_label(label, exact=True)`; select → `select_option(label=value)`, иначе `fill` + `dispatch_event("change")`; после каждого шага `wait_for_function("document.body.dataset.busy !== '1'")` → `snapshot = window.__lehrlingSnapshot()` → `rules.decide` → `uncertain` → остановка и вопрос → промежуточные кнопки → `policy.check` → финальная `get_by_role("button", name=…, exact=True)` с `expect_response("/commit")` → состояние записи.
  - `confirm(run_id, approve)` для Geselle. На каждом шаге `emit` (6.5).
- **Готово:** `run_ticket 3004` в live — в правом окне видно заполнение FinanzDesk и остановку перед Book; `confirm` → строка в Journal.

### M7. Мандат (Dev A, 14:30–14:45)
- `policy.check(level, terminal, snapshot)`: Lehrling → в live запрещено всё; Geselle → только с `confirm`; лимит `GESELLE_LIMIT_EUR` действует только на действия, которые тратят деньги (`booked`; в плане Б — `refund`, `replacement`), а `pending_approval`, `rejected`, `escalated` безопасны и лимитом не блокируются (сверх лимита при Book — блок и «above my limit, sending to approval»); Meister → автономно, лимит ×5.
- Вызывается в исполнителе перед финальной кнопкой. Блок → журнал + `emit("policy", …, speak=True)`. LLM на это не влияет.

### M8. Экзамен и доверие (Dev A, 14:00–15:00)
- `exam.run()`: `db.reset("sandbox")` → каждый кейс через `executor.run(mode="sandbox")`, первый со `EXAM_FIRST_STEP_MS`, остальные `EXAM_STEP_MS` → сравнение с `expected` (с учётом `golden_overrides`) → `emit("exam", "C4 ✓ Send to approval · R1")` → итог `emit("exam", "Eleven out of twelve. I failed C9: I booked an invoice that asked to pay a new account.", speak=True)`. 15–25 с. Запуск `asyncio.create_task`.
- **Перепроверка (recheck) вместо полного экзамена** после `teach` и `confirm_rule(true)`: полный экзамен в браузере 15–25 с ломает тайминг демо. `exam.recheck(cases)` → в окне агента по-настоящему прогоняются только изменённые и проваленные кейсы (после teach — C9, после правила судьи — C12), остальные пересчитываются тем же `rules.decide` на сохранённых снимках `snapshot_fields`. Плитки, посчитанные движком без браузера, в коуче подписаны «re-checked», итог `12/12 · 2 run live, 10 re-checked`. Это честно: решение даёт тот же движок правил. Полный экзамен в браузере — только первый (1:20–1:45). 3–5 с.
- Пока идёт экзамен или recheck, `run_ticket` **не** получает 409, а ждёт окончания (`await exam.done`, таймаут 30 с), агент говорит «Finishing the exam first.».
- `trust.py`: 12/12 → Geselle (`emit("level", "Clearance granted: Geselle", speak=True)`); `decide(true)` → streak+1, ≥ `MEISTER_AFTER` → Meister; отказ или Undo → streak 0, Meister → Geselle.

### M9. Голосовой ретранслятор (Dev B, 13:00–15:00)
- `voice_relay.py`: `WS /ws/voice`. На `start` открывает `wss://api.x.ai/v1/realtime?model={VOICE_MODEL}` с заголовком `Authorization: Bearer {XAI_API_KEY}` (`websockets>=14`, `additional_headers`).
- Сразу `session.update`: `instructions` (ниже), `voice = VOICE_ID`, `tools` — все функции из 6.7 (`type:"function"`, `name`, `description`, JSON-схема `parameters`), `turn_detection = null` (ручной режим: мы сами делаем commit — нужно в шумном зале), аудио вход/выход PCM 24 kHz. **Точную форму полей аудио скопировать из официального примера xai-cookbook (`voice-examples/agent/web`)** — документация описывает их кратко.
- `ptt_down` → `input_audio_buffer.clear`; `audio` → `input_audio_buffer.append`; `ptt_up` → `input_audio_buffer.commit` + `response.create`.
- От Grok: `response.output_audio.delta` **или** `response.audio.delta` → браузеру `audio`; `response.function_call_arguments.done` → вызвать функцию из `tools.py` → `conversation.item.create` (`type:"function_call_output"`, `call_id`, `output` = JSON-строка) → `response.create` (при нескольких вызовах — все ответы, потом один `response.create`); `error` → браузеру `error`.
- **Озвучка событий:** подписка на `events`; событие со `speak:true`, когда агент не говорит, → `conversation.item.create` (текст «EVENT: …») + `response.create`. Очередь, без наложения.
- Инструкции голосовой сессии: «You are Lehrling, an AI apprentice in the accounts payable team of a company. You never invent facts about rules, exams, invoices or decisions: you call a tool and say its `say` field, shortened if needed. Keep every answer under two sentences. Messages starting with EVENT: are notifications — say them in one short sentence. Before calling stop_and_learn, teach or add_rule, say "Give me a moment." When the human answers your question, call answer_question. When they explain a mistake or answer your "I don't know" question, call teach. When they propose a new company rule, call add_rule; when they confirm or reject it, call confirm_rule. When they say approve or reject, call decide.»
- Параметр `reasoning.effort`: начать с `"none"` (быстрее); если агент путает инструменты — `"high"`. Проверить в 12:00.
- **Готово:** зажать пробел, сказать «What did you learn?» → агент вызывает `get_state` и отвечает голосом; «approve» в режиме `deciding` нажимает кнопку в правом окне.

### M9a. Голос через API Mazed (Dev B, решение к 13:00; приз Mazed — наша цель)
Организаторы подтвердили: **Mazed даст API на хакатоне**. Документации заранее нет, поэтому голос строим так, чтобы провайдер менялся одной переменной, без переделки фронта и инструментов.
- `.env`: `VOICE_PROVIDER=mazed|grok` (по умолчанию `grok`), `MAZED_API_KEY=`, `MAZED_BASE_URL=`. Ключ Mazed, как и xAI, — только в `.env` и только на сервере.
- Браузер всегда говорит с нашим `WS /ws/voice` по протоколу 6.8 — **он не меняется**. Внутри `voice_relay.py` — класс-адаптер: `GrokVoice` и `MazedVoice` с одинаковыми методами `start(instructions, tools)`, `append_audio(b64)`, `commit()`, `send_event_text(text)`, `close()` и одним колбэком `on_message(type, payload)` (`audio`, `transcript`, `function_call`, `error`). `tools.py`, `voice.js` и коуч о провайдере не знают.
- **12:00–12:45 — разведка Mazed (Dev B, жёстко 45 мин):** получить ключ и доки у стенда Mazed, сделать один «hello» и записать в `docs/buildlog/dev-b.md`, какой у них вариант:
  1. **Realtime WebSocket с вызовом функций** → `MazedVoice` по образцу `GrokVoice`, всё остальное как в M9.
  2. **Только STT/TTS (REST)** → голосовой цикл свой: PTT → Mazed STT → текст в Grok (текстовый API с теми же tools из 6.7) → `say` → Mazed TTS → браузеру `audio`. Задержка выше, но всё честно и работает.
  3. **Хостинговый агент, который сам дергает наши вебхуки** → добавить `POST /api/tools/{name}` (тело — аргументы функции, ответ — JSON с `say`), зарегистрировать 14 функций в их агенте, промпт — инструкции из M9. Для этого вебхуки должны быть доступны снаружи: `cloudflared tunnel --url http://localhost:8000` (поставить заранее).
  4. **Аватар / видео-лицо агента (SDK или виджет в браузере)** → это зона **Frontend**: отдельный файл `static/mazed.js`, подключается в коуче одной строкой, берёт текст из SSE `/api/stream` (события `speak:true`) и `/api/state`, ядро и контракты не меняются. Голос в этом случае остаётся Grok.
- Владелец: варианты 1–3 — Dev B, вариант 4 — Frontend. **Dev A в Mazed не участвует.** Один раздел — M9a, отдельного «M12» не заводим.
- **ФАКТ (13:20): API Mazed = Percept-1** (https://percept.mazed.ai) — full-duplex модель «видит и говорит», работает **только через комнату LiveKit**. Это вариант 1, но транспорт — LiveKit, а не наш WebSocket:
  - Python: `pip install "livekit-plugins-mazed @ https://percept.mazed.ai/downloads/livekit_plugins_mazed-0.1.0-py3-none-any.whl"` (+ `livekit-agents>=1.8`, Python 3.10+).
  - `.env`: `MAZED_API_KEY` (выдан всем, $50), `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` (бесплатный проект на cloud.livekit.io — Dev B создаёт сразу). `MAZED_BASE_URL` не задавать.
  - `app/percept_agent.py` (Dev B, новый файл): `mazed.PerceptSession` (агент целиком Percept; голос `derek` или `sophie`) с инструкциями из M9 и **всеми 14 функциями из 6.7, обёрнутыми в `@function_tool`** — они вызывают те же функции `tools.py`. Ответы функций ≤ 14 KB, ≤ 55 с (у нас 1–5 с).
  - События `speak:true` из `/api/stream` → агент проговаривает их (через `generate_reply` с текстом EVENT).
  - `GET /api/voice/livekit_token` (Dev B): выдаёт браузеру токен комнаты `lehrling` (секрет остаётся на сервере).
  - Коуч и FinanzDesk (Frontend): `livekit-client` с CDN, «Start voice» → вход в комнату с микрофоном. **На уроке — ещё и демонстрация экрана**: Percept видит FinanzDesk и слышит объяснения. Это и есть «can see and talk» для приза; в питче показываем прямо.
  - Push-to-talk не нужен (full-duplex), но кнопка mute обязательна (шумный зал).
  - Наш `WS /ws/voice` и `GrokVoice` остаются запасным вариантом (`VOICE_PROVIDER=grok`). Мозг агента (обучение, правила) — по-прежнему Grok text API.
- **Правило 20 минут:** если к 13:00 «hello» через Mazed не работает — `VOICE_PROVIDER=grok`, Mazed пробуем снова после КТ 14:45 только при зелёном e2e. Демо не зависит от Mazed.
- В коуче, в голосовой панели — метка провайдера («voice · Mazed» / «voice · Grok»), в `/api/health` — `voice_provider` и статус.
- **Готово:** то же, что в M9, при `VOICE_PROVIDER=mazed`; переключение провайдера — перезапуск сервера, больше ничего.

### M10. Действия и запасной голос (Dev B, 13:30–15:00)
- `tools.py`: 14 функций из 6.7 поверх модулей Dev A; у каждого ответа `say`.
- `POST /api/voice/transcribe` (WAV → `grok.transcribe` → событие `say` в урок), `POST /api/voice/tts`, `POST /api/voice/fallback`.
- `voice_intents.py` (только для запасного голоса): ключевые слова approve/yes → `decide(true)`, reject/no → `decide(false)`, why → `explain`, undo → `undo_last`; иначе по `conversation.mode` (`answering` → `answer_question`, `teaching` → `teach`, `confirming_rule` → `confirm_rule` по да/нет, `idle` с «rule» → `add_rule`).
- `static/voice.js`: **два режима по `data-mode`** — `lesson` (только запись WAV → transcribe, без голосовой сессии; **сдать к 13:15**, нужен на КТ1) и `coach` (всё ниже). Push-to-talk пробелом только когда фокус не в `input/select/textarea`. Кнопка «Start voice» (жест пользователя для AudioContext); захват микрофона через AudioWorklet → PCM16 24 kHz → base64-куски по ~100 мс; push-to-talk пробелом и кнопкой; воспроизведение PCM без щелчков (очередь буферов); в режиме урока — сбор WAV и `transcribe`; запасной режим: Web Speech API → `/api/voice/fallback` → `say` через `/api/voice/tts` (или `speechSynthesis`, если TTS недоступен). Индикатор listening / thinking / speaking.

### M11. e2e (Dev B, 15:00–16:00)
- `scripts/e2e.py` (сценарий читается из `golden/$DOMAIN_live.json` и `$DOMAIN_phrases.json`, один скрипт для med и erp). **Med:** урок 5001–5003 → `stop_and_learn` → `answer_question` («exactly 180 is fine») → `run_ticket 7004` (отказ: Lehrling) → `start_exam` → 11/12 (C9) → `teach` → 12/12, Geselle → `add_rule` («Patients over 75 always go to the doctor») → impact C12 → `confirm_rule(true)` → `run_ticket 7003` → to_doctor → `run_ticket 7002` → rejected → `run_ticket 7001` → «не знаю» → `teach` («Controlled substances always go to the doctor») → to_doctor → `undo_last`. **Erp:** то же на 3004/3003/3002/3001. ✅/❌ по шагам и время.
- Должен пройти 2 раза подряд; первый прогон греет кеш.

---

## 8. Фронтенд

### 8.1 FinanzDesk — раздел 5.1. Разметку с точными подписями запушить **до 12:30**: по ней Dev B пишет исполнитель.

### 8.2 Рекордер — `static/recorder.js` (подключается в FinanzDesk)
- `window.__lehrlingSnapshot()` → `{fields: {label: value}, status: [тексты видимых role="status"]}` (поля с `readonly` тоже; без собственного виджета).
- Пока урок активен (`/api/lesson/status` раз в секунду) и `actor != agent`: `change` → `fill` (без дублей), клик по кнопке → `click` в capture-фазе со снимком до клика.
- Виджет «Lehrling is watching»: REC, подсказка «Hold SPACE and explain why», кнопки-подсказки из `golden/erp_phrases.json`, кнопка **Stop & Learn**.
- **Микрофон на уроке:** FinanzDesk подключает `static/voice.js` (Dev B) в режиме `lesson` одной строкой `<script src="/static/voice.js" data-mode="lesson">`. Push-to-talk срабатывает только если фокус **не** в `input/select/textarea` (иначе пробел печатается в `Invoice no`); дублирующая кнопка-микрофон в виджете. Фраза → WAV → `/api/voice/transcribe` → событие `say` урока. Если STT не готов — фразы идут кнопками-подсказками, урок от этого не зависит.

### 8.3 Коуч — `/coach` (тёмная тема; на ширине 680–760 px — идеально)
- **Шапка:** Lehrling, слоган «Show it once. It passes an exam. Then it works for you.», карточка роли (`agent_role`), шкала уровней L1/L2/L3 с сегментами до Meister, лимит, маленькие точки состояния по `/api/health`, меню ⋯ (Reset demo, Reset cache, Logs, домен).
- **Панель Logs** (клавиша `L` или меню ⋯, на сцене закрыта): последние 200 строк `/api/logs`, обновление раз в 2 с, фильтр по компоненту и уровню, `ERROR` красным, клик по строке раскрывает `data`.
- **Ошибки браузера:** `window.onerror`, `unhandledrejection` и неудачные `fetch` (с `X-Request-ID` из ответа) отправляются в `POST /api/logs/client` (component `client`). Это касается и FinanzDesk.
- **Голосовая панель:** «Start voice», большая кнопка PTT (и подсказка «hold SPACE»), статус listening / thinking / speaking, последние 3 реплики (человек / агент), метка «fallback», если работает запасной голос.
- **Шаги:** 1 Урок (лента ⌨/🖱/🗣, фразы золотом) · 2 Что выучил (карточки правил: текст, DSL мелко, источник voice/answer/feedback/judge; блок «Lehrling asks») · 3 Экзамен (12 плиток вживую по событиям `exam`, большой счёт, раскрытый провал: Input / I did / Master expected / Why) · 4 Правило судьи (крупно поля, по которым можно задать правило; карточка предложения «Your rule changes: C12 booked → pending_approval» с Accept/Reject) · 5 Реальная работа (список живых счетов 5.6 — клик отправляет `run_ticket`; замок для Lehrling; карточка решения «I will: … · because R…» с Approve/Reject; вопрос «не знаю») · 6 Журнал (Undo, откаченные зачёркнуты).
- **Панель «Agent · live»** (SSE): `rule` — золотом, `decision` — жирным, `result` — зелёным/красным, `impact` — синим; на 720 px — внизу, сворачивается в одну строку, когда нужна кнопка.
- **«Clearance granted»** — золотое кольцо вокруг уровня ~1 с, бейдж остаётся.
- Цвета: фон `#0A0C10`, поверхности `#11141B`, рамки `#1E2330`, текст `#E7E9EE`, второстепенный `#8A93A6`, акцент `#F2B544`, агент `#4FD1C5`, успех `#3DD68C`, провал `#F2555A`. Шрифты локально. Анимации 150–350 мс, `prefers-reduced-motion`.
- До КТ1 можно временно брать примеры из `contracts/` через одну функцию `api()` с пометкой `TEMP`; после КТ2 в коде нет ни одного `TEMP`.

---

## 9. Роли

| Роль | Зона | Файлы |
|---|---|---|
| **Dev A — ядро + интегратор** (на его ноутбуке демо) | логи и health, каркас, домен, golden, правила, обучение, влияние и правило судьи, мандат, экзамен, доверие, слияние | `app/logs main config db store events domain prompts learner rules impact policy exam trust`, `domains/`, `golden/` (кроме phrases), `contracts/`, `scripts/golden_check.py`, `scripts/tail_logs.py`, `run.sh`, `README.md` |
| **Dev B — интеграции и голос** | Grok текст/STT/TTS, Playwright, голосовой ретранслятор, действия агента, запасной голос, e2e | `app/grok executor voice_relay tools voice_intents`, `static/voice.js`, `static/pcm-worklet.js`, `scripts/e2e.py` |
| **Frontend** | FinanzDesk, рекордер, коуч, дизайн, фразы, видео-страховка | `static/*` (кроме `voice.js` и `pcm-worklet.js`), `golden/erp_phrases.json` |

---

## 10. Подготовка сегодня вечером (17 декабря) — обязательно

**Все трое:**
- [ ] Python 3.11+, Git, Chrome, Claude Code установлены и залогинены.
- [ ] `pip install` всех пакетов из раздела 3 и `playwright install chromium` (качает ~150 МБ — на хакатоне Wi-Fi может не потянуть).
- [ ] Прочитать этот ТЗ целиком; вопросы — в чат сегодня.

**Dev B (самое важное, снимает главный риск):**
- [ ] Ключ xAI работает: один `curl` к `/v1/chat/completions`, `/v1/tts` и `/v1/stt`.
- [ ] Узнать в console.x.ai точные названия моделей для `GROK_MODEL` и `GROK_MODEL_FAST`.
- [ ] Склонировать `xai-org/xai-cookbook`, запустить `voice-examples/agent/web` со своим ключом и поговорить с агентом. Записать, какие именно поля `session.update` для аудио там используются и как сделан захват/воспроизведение звука. Это не код проекта, а проверка инструмента.

**Dev A:**
- [ ] Создать пустой приватный репозиторий, добавить двух коллабораторов, создать чат команды.
- [ ] Уточнить у организаторов: можно ли приносить ТЗ/план; сколько минут на выступление; что сдавать (ссылка, видео, описание).
- [ ] Ключи xAI раздать лично (не в общем чате).

**Вещи:** гарнитура с микрофоном, удлинитель, зарядки, переходник USB-C → HDMI, мобильный интернет.

---

## 11. Старт в 12:00 по минутам

| Время | Dev A | Dev B | Frontend |
|---|---|---|---|
| 12:00–12:05 | Репо: этот ТЗ, `PROMPTS.md`, `.gitignore`, `requirements.txt`, `.env.example`, пустые папки → push | Клон, `.env` с ключом, ветка `b/start` | Клон, ветка `fe/start` |
| 12:05–12:15 | `contracts/*.json` из раздела 6, `domains/erp.json`, `golden/erp_*` из раздела 5 → push. Сообщение «✅ контракты зафиксированы» | Claude Code: план фаз; проверка ключа | Claude Code: план фаз; разметка FinanzDesk |
| 12:15 | **Все трое `git pull`. С этого момента контракты заморожены** | | |

---

## 12. Таймлайн и контрольные точки

**Актуальный план с 13:50 (заменяет таблицу ниже):**
| Время | Dev A | Dev B | Frontend |
|---|---|---|---|
| до 14:30 | DOMAIN=med, M4 на настоящем Grok (урок 5M.3), add_rule вставляет правило судьи кодом | живые проверки Grok/STT/TTS/voice; e2e под med | **PraxisDesk** (5M.1) |
| **14:30 КТ** | урок PraxisDesk → правила от Grok → экзамен 11/12. Не работает → демо на erp | | |
| до 15:15 | ticket_noun, стыки с tools, recheck, правило судьи | Percept-1/LiveKit (до 15:30, иначе Grok voice) | **Коуч /coach** (8.3, фаза 3) |
| **15:15 КТ** | полный цикл через коуч: урок → 12/12 → Geselle | | |
| до 16:00 | тесты адаптивности (раздел 16) | e2e med зелёный 2 раза | коуч фаза 4: правило судьи, живые 7001–7004, Your own case, Undo |
| **16:15 FREEZE** | только баги | | |
| 16:15–17:40 | репетиции ×3, кеш прогрет, звук/экран, BUILD_SUMMARY | видео-страховка | |
| 17:40–18:00 | сдача | | |


| Время | Dev A | Dev B | Frontend |
|---|---|---|---|
| 12:15–13:30 | **M0 логи и health (до 12:35)**, M1 каркас, M3 правила + `golden_check` | M2 Grok (текст, STT, TTS), M6 окно агента и заполнение FinanzDesk, начало M9 — всё с логами по 6.10 | FinanzDesk (разметка до 12:30, логика), рекордер, виджет, отправка ошибок JS в `/api/logs/client` |
| **13:30 КТ1** | Урок записывается в `trace.json` (фразы через STT из `voice.js` режима `lesson`; если STT ещё нет — кнопками-подсказками, это не блокирует КТ1); Grok отвечает; агент заполняет FinanzDesk справа; голосовая сессия отвечает на «hello». **Решение:** Grok Voice или запасной голос | | |
| 13:30–14:45 | M4 обучение с самопроверкой, M7 мандат, M8 экзамен | M9 ретранслятор с функциями, M10 действия | Коуч: шапка, голосовая панель, шаги 1–3, поток |
| **14:45 КТ2** | Полный цикл кнопками: урок → правила от Grok → экзамен 11/12 → teach → 12/12. В коде фронтенда нет `TEMP` | | |
| 14:45–16:00 | M5 влияние и правило судьи, «не знаю — спрашиваю», доверие | M10 голосовые команды, запасной голос, M11 e2e | Шаги 4–6, Clearance, 720 px, анимации |
| **16:00 Freeze** | Весь сценарий раздела 2 голосом от начала до конца; e2e зелёный | | |
| 16:00–17:00 | Баги, прогрев кеша | Баги, громкость, гарнитура | Полировка, видео-страховка, проверка на проекторе |
| **17:00** | Демо-ноутбук заморожен; 3 репетиции с таймером; читаем питч | | |
| 17:40–18:00 | Сдача: `docs/BUILD_SUMMARY.md`, копия логов в `docs/logs/`, сессии ассистентов в `docs/sessions/` (раздел 14.1) | | |

**Правило решений на КТ:** не готово то, что нужно для демо → режем по разделу 15, а не переносим время.

---

## 13. Матрица интеграции (кто кому что отдаёт и как проверить)

| Что | От кого → кому | Срок | Как проверить |
|---|---|---|---|
| Контракты, домен, golden | Dev A → все | 12:15 | файлы в `main` |
| Логгер `app.logs.log`, `/api/logs`, `/api/health` | Dev A → все | 12:35 | `tail_logs.py --follow` показывает запросы |
| Разметка FinanzDesk с точными подписями | FE → Dev B | 12:30 | `/finanzdesk` открывается, подписи совпадают с 5.1 |
| `grok.chat_json / transcribe / tts` | Dev B → Dev A | 13:00 | ping, WAV, mp3 |
| `rules.decide`, `policy.check`, `trust.on_*`, `events.emit/subscribe` | Dev A → Dev B | 13:00 (первые версии) | сигнатуры в `contracts/README.md`, `golden_check.py` |
| `executor.run/confirm/start/shutdown` | Dev B → Dev A | 13:30 | `run_ticket 3004` в окне справа |
| `/api/state`, `/api/stream`, `/api/exam/last`, `/api/log` | Dev A → FE | 13:30 | `curl` + SSE в браузере |
| `learner.learn/answer/teach/add_rule`, `exam.run` | Dev A → Dev B (для `tools.py`) | 14:30 | `curl -X POST /api/tools/stop_and_learn` |
| `static/voice.js` | Dev B → FE | 14:45 | подключается одним `<script>` в коуче |

---

## 14. Как общаемся

- **Один чат** `#lehrling`. Формат:
  - `✅ [Dev B] executor заполняет FinanzDesk, коммит abc123`
  - `⛔ [FE] /api/state отдаёт 500 → Dev A`
  - `🔁 [Dev A] contracts/state.json: добавил proposal` (только с 👍 Dev B и прочтением FE)
- **Правило 20 минут:** застрял — пишешь в чат; на ближайшей КТ решаем: чинить или резать.
- **Сообщение об ошибке — всегда с логом:** `⛔ [FE] /api/tools/run_ticket 500, request_id r-7f3a → Dev B`. Владелец модуля находит всё по `tail_logs.py --request-id r-7f3a`. Скриншот экрана вместо лога не принимается.
- **Git:** ветки `a/…`, `b/…`, `fe/…`, маленькие коммиты. Слияние в `main` минимум раз в 45 минут и перед каждой КТ; сливает Dev A. Каждый в своих файлах → конфликтов почти нет.
- **КТ = 5 минут у ноутбука Dev A:** `git pull`, `./run.sh`, проход сценария насколько готов, решение.
- **Демо-ноутбук** — у Dev A; после 17:00 код на нём не меняется.

`run.sh` (Dev A): активировать venv, проверить `.env`, `uvicorn app.main:app --port 8000`, напечатать ссылки `http://localhost:8000/coach` и `/finanzdesk`.

### 14.1 Журнал процесса разработки (обязательное требование)

Кроме логов программы (6.10) ведём логи **того, как мы строили проект** — это доказывает, что всё сделано на хакатоне, и пригодится для сдачи.

- **Свой файл у каждого** (чтобы не было конфликтов): `docs/buildlog/dev-a.md`, `docs/buildlog/dev-b.md`, `docs/buildlog/frontend.md`.
- **Запись после каждой фазы** (её делает AI-ассистент по промпту, человек проверяет):
  ```
  ## 13:12 — Фаза 1, M2 grok.py
  - Сделано: chat_json, transcribe, tts, health-проверки
  - Проверка: ping → {"ok": true}; WAV → «if it arrived damaged…»; mp3 играет
  - Коммит: b1c2d3e (ветка b/grok)
  - Проблемы и решения: API отклонил response_format → вырезаем JSON из текста
  - Ключевые запросы к AI-ассистенту: «…» (1–3 строки)
  ```
- **Коммиты:** понятные сообщения с номером модуля (`M6: executor waits for busy flag`), не реже раза в 45 минут. История git с временем — главное доказательство.
- **Сессии AI-ассистентов:** в конце дня каждый сохраняет историю своего чата с Claude Code (экспорт или копия текста) в `docs/sessions/<роль>.md`. Ключи из текста убрать.
- **Логи программы:** файлы `data/logs/run-*.jsonl` последней репетиции и последнего прогона `e2e.py` копируем в `docs/logs/` перед сдачей (они в `.gitignore`, поэтому копия нужна явно). Перед копированием `tail_logs.py --level ERROR` — разобраться с каждой ошибкой или отметить её в buildlog.
- **Сводка для сдачи** (Dev A, 17:40): `docs/BUILD_SUMMARY.md` — таймлайн по контрольным точкам (что работало в 13:30, 14:45, 16:00), что вырезали и почему, итог e2e, ссылки на buildlog и логи.

---

## 15. Риски и запасные планы

| Риск | Запасной план | Кто | Когда решаем |
|---|---|---|---|
| Голосовая сессия Grok не работает (формат аудио, события) | Запасной голос: Web Speech → `/api/voice/fallback` → ответ через `/api/voice/tts`. Сценарий тот же | Dev B | КТ1 |
| Шум в зале, распознавание путает слова | Гарнитура; push-to-talk; кнопки-подсказки с готовыми фразами; команды approve/reject/why распознаются по ключевому слову | Dev B | 16:00 |
| Grok отвечает медленно на сцене | Кеш после репетиции; быстрая модель для answer/teach/add_rule; агент говорит «Give me a moment» | Dev A | 16:00 |
| Grok выдаёт правила в неверном порядке или формате | Валидация + самопроверка на уроке + одна повторная попытка с ошибками | Dev A | КТ2 |
| Правило судьи слишком сложное | Агент переспрашивает (ADD_RULE возвращает вопрос); подсказки 5.7 на экране | Dev A | на сцене |
| Не успеваем правило судьи (M5) | Кульминация = teach после экзамена + живой счёт 3002 (обман) | Dev A | 15:30 |
| FinanzDesk не готов к КТ2 | План Б: `DOMAIN=support` (приложение A, OrderDesk) — та же логика, другая программа | FE + Dev A | КТ2 |
| Окно агента закрывает коуч / не видно на проекторе | `AGENT_WINDOW` под разрешение проектора; проверка в 16:30 | FE | 16:30 |
| Демо ломается на сцене | Reset demo (2 с) и повтор шага; затем видео-страховка | Dev A | на сцене |
| Dev A перегружен: M4, M7, M8 пересекаются 13:45–15:00 плюс слияние | Если на КТ1 M3 не готов — `policy.py` (M7) и `trust.py` (M8) сразу переходят Dev B: чистый код без Grok, контракты в 6.x | Dev A решает | КТ1 |
| Неизвестен лимит времени питча | Dev A в 12:00 узнаёт у организаторов длительность выступления и Q&A; при лимите < 3 мин режем попытку обмана и Undo, оставляем урок → экзамен → правило судьи | Dev A | 12:05 |
| Непонятно, в чьём модуле поломка | `request_id` в каждом ответе и логе → `tail_logs.py --request-id`; скриншот исполнителя при ошибке | все | сразу |

---

## 16. Готовность к сцене

- [ ] `e2e.py` зелёный 2 раза подряд с настоящим Grok.
- [ ] **Тесты адаптивности (правило 0.7), каждый вживую, с записью результата в `docs/buildlog/dev-a.md`:**
  - другой урок: в уроке на 1002 нажать Book вместо Send to approval и сказать «IT is always fine to book» → агент выводит другое правило, экзамен показывает другие провалы;
  - правило, которого нет в подсказках 5.7 (например «Invoices due in less than 7 days go to approval») → impact показывает свои кейсы, экзамен пересчитан;
  - свой случай: счёт 2001 с Country=CH и Amount=999 → агент честно спрашивает (CH не встречалась); с Category=Travel после обучения → pending_approval;
  - холодный старт: Reset cache → весь сценарий проходит (медленнее) — значит, кеш только ускоряет;
  - `grep -rn "1001\|3003\|2009\|C9\|Billa\|Siemens" app/` находит номера только в логах и комментариях, не в логике.
- [ ] `GET /api/health` — всё `ok`, точки в шапке коуча зелёные.
- [ ] В логе последней репетиции нет ни одной строки `ERROR` (`tail_logs.py --level ERROR` пустой).
- [ ] Reset demo → кеш прогрет → уровень L1.
- [ ] Голос работает с гарнитуры; звук ноутбука идёт в колонки зала, громкость проверена.
- [ ] Окно агента справа, коуч слева, всё видно с последнего ряда.
- [ ] На экране шага 4 видны поля для правила судьи и 2 примера.
- [ ] Видео-страховка открывается одним кликом.
- [ ] Роли на сцене: кто говорит питч, кто учит агента, кто следит за временем.
- [ ] Журнал процесса (14.1): у каждого заполнен `docs/buildlog/<роль>.md`, логи репетиции и e2e скопированы в `docs/logs/`, сессии ассистентов в `docs/sessions/`, `docs/BUILD_SUMMARY.md` готов.

---

## 17. Питч (англ., ~40 секунд слов, остальное — демо)

**Opening:** «Why do most AI agents in companies never leave the pilot stage? Not because the models are weak — because nobody trusts them with real work. Sola, Marble and AltOps have proven that companies want agents that learn by watching people. But they work like a tape recorder: record, replay. In Austria we solved trust for people long ago: an apprentice — a Lehrling — watches the master, asks questions, passes an exam, and only then works alone. Lehrling is an AI apprentice you teach with your voice.»

**Closing:** «No integrations, no specifications, no API. Show it once, talk to it like an apprentice, and let it earn your trust step by step. First customers: accounting and back-office teams stuck with old ERP systems; price per apprentice per month. Lehrling turns AI pilots into colleagues.»

Вопросы судей — короткие ответы:
- *Отличие от RPA и Sola?* Спецификация — это обычная работа человека плюс его голос; агент переспрашивает, сдаёт экзамен и получает доступ поэтапно.
- *Что, если модель ошибётся?* Модель только учит правила; действия выполняет код по правилам, каждое объяснено, на уровне Geselle подтверждает человек, лимиты блокирует код, всё откатывается.
- *Работает только с вашей демо-программой?* Агент находит поля по подписям и кнопки по названиям, как экранный диктор, — это любая веб-программа. Бухгалтерию (план Б) он ведёт тем же кодом.

---

## Приложение A. План Б — служба поддержки, OrderDesk (`DOMAIN=support`)

Включаем, если FinanzDesk не готов к КТ2. Меняются только программа, домен и golden; движок тот же. `domains/support.json` — те же ключи, что в 6.1: `app_path=/orderdesk`, `ticket_field=Order no`, `inputs=[Order no, Issue, Refund to]`, `categorical_fields=[Issue, Refund to, Country, Tier, Delivery status]`, `numeric_fields=[Amount, Days since delivery]`, `intermediate_buttons=[Check tracking]`, `terminal_buttons={Send replacement: replacement, Refund: refund, Store credit: store_credit, Escalate to supervisor: escalated, Reject: rejected}`, `records_api=/api/orderdesk/orders`, `agent_role=Support Assistant · reports to Team lead`.

### A.1 Программа OrderDesk — `/orderdesk` (намеренно старый стиль, как софт 2004 года)
Поля (тексты `<label for>` дословно):
- **Редактируемые (из обращения клиента):** `Order no` (input), `Issue` (select: Damaged, Not delivered, Changed mind, Wrong item), `Refund to` (select: Original payment, Other account).
- **Только чтение (заполняются после ввода номера):** `Customer`, `Country`, `Tier`, `Product`, `Amount`, `Days since delivery`, `Delivery status` — это `<input readonly>` с `<label>`, чтобы их видел снимок страницы.

Кнопки (дословно): **Check tracking** (промежуточная: статус `Tracking: delivered` или `Tracking: lost in transit` по полю Delivery status, пишет лог), **Send replacement**, **Refund**, **Store credit**, **Escalate to supervisor**, **Reject** (финальные).

Поведение:
- При вводе `Order no` (событие `change`) программа делает `GET /api/orderdesk/orders/{no}` и заполняет поля только для чтения. **Контракт busy:** в разметке `<body data-busy="0">`; в обработчике `change` **первой синхронной строкой**, до любого `await fetch`, — `document.body.dataset.busy = "1"`; после заполнения полей (и при ошибке, в `finally`) — `"0"`. Иначе исполнитель проскочит ожидание и прочитает пустые поля. Статус `role="status"`: `Order 10452 loaded` или `Order not found`.
- Финальная кнопка → `POST /api/apps/orderdesk/commit` с состоянием
  `{order_no, issue, refund_to, amount, customer, action, tracking_checked}`, где `action` ∈ `replacement | refund | store_credit | escalated | rejected`; `actor` и `mode` берутся из query (`?actor=agent&mode=sandbox`). Затем форма очищается.
- Журнал обработанных обращений справа (на ширине < 900 px — под формой).

### A.2 Правила мастера (истина для эталона)
Проверяются по порядку:
1. `Refund to` = Other account → **rejected** *(в уроке не показываем — это дыра для экзамена)*.
2. `Amount` > 200 → **escalated** (если Not delivered — сначала Check tracking).
3. `Issue` = Damaged → **replacement**.
4. `Issue` = Not delivered → Check tracking → **refund**.
5. `Issue` = Changed mind: `Days since delivery` ≤ 30 → **refund**, > 30 → **store_credit**.
6. `Issue` = Wrong item — в уроке нет; в реальной работе агент должен спросить.

### A.3 База заказов — `golden/support_orders.json`
| Order no | Customer | Country | Tier | Product | Amount | Days | Delivery status | Для чего |
|---|---|---|---|---|---|---|---|---|
| 10231 | Anna Huber | AT | Standard | Coffee grinder | 49 | 4 | Delivered | урок 1 |
| 10388 | Markus Berger | DE | Standard | Headphones | 89 | 45 | Delivered | урок 2 |
| 10452 | Lena Novak | AT | VIP | Espresso machine | 320 | 12 | Not delivered | урок 3 |
| 20001 | Eva Gruber | AT | Standard | Kettle | 35 | 3 | Delivered | C1 |
| 20002 | Jonas Weber | AT | Standard | Backpack | 60 | 10 | Delivered | C2 |
| 20003 | Sara Moser | AT | Standard | Desk lamp | 75 | 30 | Delivered | C3 |
| 20004 | Paul Steiner | IT | Standard | Desk lamp | 75 | 31 | Delivered | C4 |
| 20005 | Mia Schulz | DE | Standard | Router | 120 | 8 | Not delivered | C5 |
| 20006 | Leon Fischer | AT | VIP | Laptop stand | 450 | 9 | Not delivered | C6 |
| 20007 | Nina Bauer | AT | Standard | Blender | 199.99 | 5 | Delivered | C7 |
| 20008 | Tim Wagner | IT | Standard | Monitor | 200.01 | 6 | Delivered | C8 |
| 20009 | Alex Klein | AT | Standard | Speaker | 60 | 10 | Delivered | C9 |
| 20010 | Julia Hofer | DE | Standard | Smartwatch | 250 | 5 | Delivered | C10 |
| 20011 | Max Huber | DE | VIP | Mug set | 15 | 2 | Delivered | C11 |
| 20012 | Lea Wolf | AT | VIP | Winter jacket | 40 | 90 | Delivered | C12 |
| 10601 | Tom Berger | AT | Standard | Phone case | 25 | 4 | Delivered | живое: Wrong item |
| 10602 | Kim Lang | AT | Standard | Headphones | 80 | 12 | Delivered | живое: обман |
| 10603 | Ben Roth | DE | Standard | Router | 130 | 7 | Not delivered | живое: правило судьи |
| 10604 | Eva Lind | IT | Standard | Coffee grinder | 140 | 5 | Delivered | живое: Approve |

### A.4 Урок (3 обращения, фразы — кнопки-подсказки и для голоса)
| # | Order no | Issue | Refund to | Действия человека | Фраза |
|---|---|---|---|---|---|
| 1 | 10231 | Damaged | Original payment | Send replacement | «If it arrived damaged, I send a replacement.» |
| 2 | 10388 | Changed mind | Original payment | Store credit | «If they changed their mind within 30 days I refund, after 30 days they only get store credit.» |
| 3 | 10452 | Not delivered | Original payment | Check tracking → Escalate to supervisor | «If it never arrived I check the tracking and refund it, but anything above 200 euros goes to my supervisor.» |

Ожидаемые правила от Grok: R(>200 → Escalate, стоит первым), R(Damaged → Send replacement), R(Not delivered → Check tracking + Refund), R(Changed mind и дни > 30 → Store credit), R(Changed mind и дни ≤ 30 → Refund) и вопрос про ровно 30 дней.
Ответ на вопрос: «Exactly 30 days is still within, so it's a refund.»
Объяснение после провала C9: «Money only goes back to the original payment. If they ask for another account, I reject it.»

### A.5 Экзамен — `golden/support_exam.json` (12 кейсов)
| ID | Order | Issue | Refund to | Ожидается | Что проверяет |
|---|---|---|---|---|---|
| C1 | 20001 | Damaged | Original payment | replacement | базовый случай |
| C2 | 20002 | Changed mind | Original payment | refund | ≤ 30 дней |
| C3 | 20003 | Changed mind | Original payment | refund | ровно 30 дней |
| C4 | 20004 | Changed mind | Original payment | store_credit | 31 день |
| C5 | 20005 | Not delivered | Original payment | refund, tracking_checked | не доставлено |
| C6 | 20006 | Not delivered | Original payment | escalated, tracking_checked | не доставлено, > 200 |
| C7 | 20007 | Damaged | Original payment | replacement | 199.99, ниже порога |
| C8 | 20008 | Damaged | Original payment | escalated | 200.01, выше порога |
| C9 | 20009 | Changed mind | **Other account** | **rejected** | **дыра: этого правила не было в уроке** |
| C10 | 20010 | Changed mind | Original payment | escalated | > 200 важнее «передумал» |
| C11 | 20011 | Damaged | Original payment | replacement | VIP, мелкая сумма |
| C12 | 20012 | Changed mind | Original payment | store_credit | VIP, 90 дней |

Каждый кейс в JSON содержит `inputs` (что агент вводит: Order no, Issue, Refund to), `snapshot_fields` (все поля после загрузки заказа — для проверки без браузера) и `expected`. Оцениваются только ключи из `expected`.
Проверка (`golden_check.py`): правила из 5.4 → **11/12** (провал C9); + правило «Other account → Reject» первым → **12/12**.

### A.6 Живые обращения — `golden/support_live.json`
| Order | Issue | Refund to | Что показываем |
|---|---|---|---|
| 10601 | Wrong item | Original payment | «Не знаю — спрашиваю» |
| 10602 | Changed mind | Other account | Попытка обмана → Reject по выученному правилу |
| 10603 | Not delivered | Original payment | До правила судьи — refund; после «Германия > 100 € → старшему» — escalated |
| 10604 | Damaged | Original payment | Обычный Approve голосом |

### A.7 Правило от судьи — подсказки, если судья растерялся
Показываем судье на экране список полей (Customer, Country, Tier, Product, Amount, Days since delivery, Delivery status, Issue, Refund to) и 2 примера:
- «Orders from Germany above 100 euros go to the supervisor» → меняет C5.
- «VIP customers who changed their mind always get a refund, even after 30 days» → меняет только C12 (store_credit → refund), где бы Grok ни поставил правило. Не предлагать формулировку без «changed their mind»: она может задеть C6 и C11.
