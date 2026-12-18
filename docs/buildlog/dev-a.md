# Dev A build log

## 13:05 — Фаза 0, структура і контракти
- Зроблено: структура розділу 4 (app/, scripts/, contracts/, domains/, golden/, docs/), requirements.txt і .env.example з розділу 3, .gitignore (data/, .env, .venv); contracts/*.json за розділом 6 + contracts/README.md із сигнатурами (logs, config, domain, events, store, rules, policy, trust, learner, impact, exam, db) і тим, що Dev A чекає від Dev B (grok, executor, tools/voice routers); domains/erp.json (6.1 + службові ключі для політики й golden_check); golden/erp_invoices.json (19 рахунків), erp_exam.json (12 кейсів з inputs, snapshot_fields, expected), erp_live.json (4) — згенеровано з таблиць 5.3–5.6; run.sh, README.md.
- Перевірка: усі JSON парсяться; 19 рахунків, 12 кейсів, 4 живі; snapshot_fields кожного кейсу = рахунок + inputs.
- Коміт: див. git log («Phase 0: …»)
- Проблеми і рішення: FE (fe/phase-1) уже читає записи з ключами-підписами або snake_case → API рахунків віддає ключі-підписи (`"Invoice no"`), список — `{"invoices": [...]}`, журнал — `{"log": [...]}`. У domains/erp.json додав службові ключі (`input_options`, `intermediate_flags`, `spending_actions`, `amount_field`, `over_limit_outcome`, `custom_ticket_start`), щоб рушій не знав про домен.
- Ключові запити: «прочитай TZ.md і PROMPTS.md, починай розробку».

## 13:03 — M0, логи і health
- Зроблено: app/logs.py за 6.10 (JSONL `data/logs/run-<час>.jsonl` + короткий вивід у консоль, `seq`, обрізка рядків > 2000 символів, вичистка ключів/`Authorization`/`Bearer`, байти → розмір, `run_context` на contextvars для run_id/case, `log.dump()` для повних запитів Grok), чистий ASGI-middleware (request_id, заголовок `X-Request-ID`, рядок `api` на кожен запит, 4xx/5xx з тілом, необроблена помилка → ERROR з трейсбеком і JSON 500), `GET /api/logs`, `POST /api/logs/client`, `GET /api/health` (Grok/STT/TTS/voice через функції Dev B, поки їх нема — `untested`, кеш 60 с). scripts/tail_logs.py (фільтри component/level/request-id/run-id/case/grep, `--follow` з переходом на новий файл після рестарту). Заодно app/config.py, app/domain.py, app/db.py (потрібні для health).
- Перевірка: GET /api/domain → 200 + `X-Request-ID`; штучна помилка → 500 `{"error", "request_id"}` і рядок ERROR з трейсбеком (`RuntimeError: artificial failure…`); клієнтський лог з `Authorization: Bearer xai-…` → `***`; `/api/logs?level=WARN` → WARN+ERROR; `tail_logs.py --follow` бачить нові рядки; `/api/health` → db ok, golden_cases 12, Grok `untested`.
- Коміт: «M0: logger, request_id middleware, /api/logs, /api/health, tail_logs»
- Проблеми і рішення: трейсбек довший за 2000 символів обрізався з кінця і губив рядок з помилкою → обрізаю з початку. Успішні GET-опитування (`/api/logs`, `/api/lesson/status`, `/api/health`, `/api/state`, `/api/stream`) не пишу, бо вони заб'ють панель Logs; помилки на них пишуться.

## 13:05 — M1, каркас
- Зроблено: app/main.py (усі роути 6.6–6.9 мого боку: state, skill, exam/last, trace, lesson start/stop/status/event, apps/{app}/commit і /log, log + undo, reset, reset/cache; сторінки /coach і app_path із static/; lifespan викликає executor.start/shutdown, роутери tools і voice_relay підключаються, якщо модулі Dev B є: відсутній файл → WARN, падіння імпорту → ERROR з трейсбеком), app/events.py (emit → кільцевий буфер 500 → SSE з `id:` і Last-Event-ID, keepalive 15 с, subscribe()/unsubscribe() для ретранслятора, кожен emit пише рядок `stream.<kind>`), app/store.py (conversation.mode з таблиці 6.5, pending, proposal, voice, trace уроку, skill, /api/state), app/trust.py (рівні й streak, `Clearance granted`), POST /api/finanzdesk/invoices (свій випадок судді → 9001…), «Open invoices» ховає рахунки з активним записом.
- Перевірка (curl на живому uvicorn): /api/state за 6.6; рахунок 3004; урок start → event → status 1 → trace; commit агента → log → 3004 зник з Open invoices → undo → `Undone: booked 3004` у SSE; свій випадок 2001+CH+999+Travel → 9001; /api/health db ok; X-Request-ID у кожній відповіді; reset і reset/cache відповідають.
- Коміт: «M1: app skeleton, routes 6.6–6.9, SSE stream, store, trust, own-case invoices»
- Проблеми і рішення: .env на ноутбуці ще нема — сервер стартує і пише ERROR `config.no_key` (без ключа нічого не підробляємо). /coach і /finanzdesk → 404, поки FE не в main.

## 13:12 — M3, рушій правил і «не знаю — питаю»
- Зроблено: app/rules.py — `validate` через `ast` (лише BoolOp, Not, Compare, виклики num/text/empty/contains/has_status з рядковими аргументами, константи, True/False; помилки людською мовою, щоб віддати їх Grok на повторну спробу), `evaluate` (власний інтерпретатор AST, без eval), `num()` розуміє `7.200,50` / `7,200.50` / `7200` / `€ 1 200`, рядки порівнюються без урахування регістру (text() і так у нижньому), поле, якого нема, ніколи не спрацьовує; `decide(skill, snapshot, domain, mode)` за семантикою M3 + «не знаю» тільки в live (невідоме категоріальне значення і фінал не rejected, або фінал із default і число поза [0.5×min, 2×max]); `simulate/score/case_snapshot` для перевірки кейсів без браузера (спільне для golden_check, recheck, impact). scripts/golden_check.py (таблиця, `--expect`, `--overrides`, `--live`). Еталонні навички для перевірки рушія — golden/checks/ (агент їх не бачить).
- Перевірка: golden/checks/erp_lesson_rules.json → **11/12, провал C9**; erp_lesson_rules_fixed.json (+ «New account from invoice → Reject» першим) → **12/12**; live 3001 (Travel) → `UNCERTAIN: I've never seen Category = Travel in the lesson`; після правила про Reject 3002 → rejected. Юніт-перевірки парсингу чисел і валідатора пройшли. `grep "1001|3003|2009|C9|Billa|Siemens" app/` → нічого.
- Коміт: «M3: rules engine, golden_check (11/12 → 12/12)»
- Проблеми і рішення: Grok може написати `text("Category") == "IT"` при тому, що text() у нижньому регістрі → порівняння рядків роблю без урахування регістру. `true`/`&&`/`||` нормалізуються.

## 13:25 — M4, навчання (код; прогону з Grok ще не було)
- Зроблено: app/prompts.py — LEARN дослівно з M4 + DSL, семантика, форма skill; ANSWER, TEACH, ADD_RULE за описом M4 (англійською). app/learner.py — `learn()` (trace → компактні події без часових міток, щоб однаковий урок давав однаковий вхід і влучав у кеш → Grok LEARN, модель GROK_MODEL), `answer(text)` і `teach(text, case)` (GROK_MODEL_FAST); після кожної відповіді валідація (умови через rules.validate, мітки полів, кнопки, значення категоріальних полів, default_actions має фінальну кнопку) і самоперевірка на уроці (decide на знімку в момент фінального кліку → «Your rules give X for invoice N, but the master clicked Y», плюс проміжні кліки); проблеми → одна повторна спроба зі списком проблем. Для teach додатково: кейс екзамену має пройти з очікуваним результатом, а живий рахунок («не знаю») більше не має бути «uncertain». `seen` рахує код за знімками уроку; teach додає значення свого кейсу. Перемикання conversation.mode за 6.5 (answering / idle), emit("rule", …, speak=True). Для Grok у контексті тільки варіанти select-ів і значення з показаних сторінок, а не вся база.
- Перевірка: синтетичний trace уроку 5.4 у форматі рекордера FE (fe/phase-2) → 3 рахунки (1003 з Check UID), seen = Category [Office supplies, IT, Consulting], Pay to [Account on file], Amount [300, 9000]; еталонні правила проходять валідацію і самоперевірку; навмисно погані правила → помилки «unknown field label 'Vendor'», «value 'new supplier' never appears», «unknown button 'Pay now'»; неправильний порядок → «Your rules give Book for Invoice no 1002, but the master clicked Send to approval».
- **Не перевірено:** критерій «Готово» M4 (три прогони уроку з настоящим Grok проходять самоперевірку і питають про рівно 5000) — у main ще нема app/grok.py (Dev B), а в .env нема XAI_API_KEY.
- Коміт: «M4: prompts, learner with validation, lesson self-check, seen»
- Проблеми і рішення: подія `say` не має знімка — seen і самоперевірка беруть тільки події зі знімком.

## 13:24 — Інтеграція FE + маршрут фраз
- Зроблено: злив PR #1 (fe/phase-1, FinanzDesk) і PR #2 (fe/phase-2, рекордер) у main (`gh` не авторизований → злиття через git, PR закриються як злиті); перед пушем у main з'явився коміт TZ про Percept-1/LiveKit → злиття переробив поверх нього. `GET /golden/{name}_phrases.json` у main.py: віддає тільки `*_phrases.json` (ім'я `[a-z0-9-]+`, без `_` і `/`), решта golden → 404. `.env.example` і config.py: LIVEKIT_URL / LIVEKIT_API_KEY / LIVEKIT_API_SECRET (за оновленим M9a), ключі LiveKit додано до вичистки в логах.
- Перевірка: /finanzdesk → 200, таблиця Open invoices із сервера; /golden/erp_phrases.json → 200; erp_exam.json, erp_invoices.json, checks/…, `erp_exam_phrases`, `..%2F…` → 404. Урок у вбудованому браузері: 1002 → Category IT → фраза-підказка → Send to approval → data/trace.json: fill, fill, say, click зі знімком (усі 9 полів + `Invoice 1002 loaded`); Journal показав рядок human/pending_approval; learner.lesson_tickets на справжньому trace → [(1002, Send to approval)], seen порахувався.
- Коміт: «M1: serve golden *_phrases.json only; LiveKit env»

## 13:27 — M7 policy, M8 exam + recheck
- Зроблено: app/policy.py — `check(level, terminal, snapshot, mode)`: sandbox → завжди можна; live: Lehrling → заборонено («I haven't passed my exam yet…»); Geselle → лише з підтвердженням; Meister → сам; ліміт (GESELLE_LIMIT_EUR, Meister ×5) тільки для `spending_actions` домену (booked): понад ліміт Book → перенаправлення на «Send to approval»; pending_approval / rejected лімітом не блокуються; блок/перенаправлення → журнал (`policy_block` / `policy_limit`) + emit("policy", speak=True). app/exam.py — `start()` (фонова задача), `run()` (усі 12 кейсів через executor.run у sandbox, перший EXAM_FIRST_STEP_MS, далі EXAM_STEP_MS, db.reset("sandbox"), плитки `C4 ✓ Send to approval · R1`, speak лише в першого кейсу й підсумку), `recheck(cases)` (передані + раніше провалені — наживо у вікні агента, решта — rules.simulate на snapshot_fields, позначка re-checked, підсумок «N run live, M re-checked»), `golden_overrides`, `wait_done()` для run_ticket («Finishing the exam first.»), trust.on_exam, режим teaching з першим проваленим кейсом. learner.teach для кейсу екзамену сам запускає recheck.
- Перевірка: policy на 9 комбінаціях (Lehrling live → блок, sandbox → можна, Geselle 320 → з підтвердженням, Geselle Book 2900 → Send to approval, Geselle Send to approval 9000 / Reject 1200 → без блоку, Meister 2400 → сам, 2600 → перенаправлення, без суми → перенаправлення). Exam: recheck з правилами уроку → 11/12, C9, режим teaching(C9); з виправленими правилами → 12/12 → «Clearance granted: Geselle», режим idle; override C12 → 11/12 (C12); раніше провалений C9 без executor → status error + ERROR у лозі; start() без executor → «The exam stopped: app/executor.py is not available yet (Dev B)».
- **Не перевірено:** повний екзамен у браузері — чекає executor.run від Dev B.
- Спостереження: 3003 (2900 €) на рівні Geselle до правила судді теж піде на погодження через ліміт 500 €; у сценарії M11 3003 запускається тільки після правила судді, тож демо це не ламає.
- Коміт: «M7: policy; M8: exam, recheck, golden overrides»

## 13:30 — Стики з кодом Dev B (b/dev-b, ще не в main)
- Зроблено: прочитав executor.py і tools.py з b/dev-b і підігнав свій бік (так швидше, ніж міняти їхній код): policy.check повертає ключі executor (`allow`, `needs_confirm`, `redirect`, `reason`), понад ліміт → `allow: False` + `redirect: "Send to approval"`, режим береться з `policy.mode_var` (exam ставить "sandbox", бо executor не передає mode), подію "policy" емітить executor (у policy лише журнал); exam викликає `executor.run(inputs, "sandbox", step_ms, False)` без `case`, оцінює `commit.state`, рішення для плиток рахує тим самим rules.decide на повернутому знімку; `exam.done` (asyncio.Event) для tools._wait_exam; аліаси `store.start_lesson / add_comment / add_lesson_event / ticket_inputs / get_skill`, `db.undo_last()`; health бачить `executor.window_status()` і `voice_relay.health_voice()`; learner більше не озвучує stop_and_learn (tools.py вже емітить "rule" speak=True), answer/teach — подія без speak. contracts/README.md оновлено під фактичний інтерфейс.
- Перевірка: policy з новими ключами (Lehrling live → allow False; sandbox через mode_var → allow; Geselle 2900 Book → redirect Send to approval; pending_approval 9000 → allow + confirm); аліаси є; ticket_inputs 3004; recheck 12/12 → Geselle.
- Знайшов би без цього: (1) повний екзамен на рівні Lehrling блокувався б policy (mode не передається → live); (2) `_policy_view` не бачив `allowed` → реальна робота без жодного обмеження; (3) TypeError через `case=` у executor.run; (4) усі кейси екзамену з action=None (нема `record`).
- Коміт: «M7/M8: fit policy, exam, store to Dev B executor and tools»

## 13:33 — Перевірка M8 у браузері разом з executor Dev B
- Зроблено: окреме тестове дерево (main + b/dev-b, не пушилось, після перевірки видалене), сервер на :8001 з `APP_BASE`, навичка — еталонні правила з golden/checks (Grok недоступний без ключа). Питання «не знаю» переформульовано як питання: «I've never seen Category 'Travel' before. What should I do: Book, Send to approval or Reject?».
- Перевірка (справжні кліки Playwright у вікні агента): `POST /api/tools/start_exam` з правилами уроку → **11/12, провал C9**, ~10 с, uid_checked збігається з кліками Check UID (C5–C8), режим teaching(C9); run_ticket 3004 як Lehrling → «I haven't passed the exam yet.»; з виправленими правилами → **12/12 → Geselle**; run_ticket 3004 → pending_confirm «I will Book, because R3…», режим deciding → decide(true) → рядок booked у Journal; 3002 → Reject за правилом про шахрайство (з підтвердженням, Geselle); 3001 → uncertain «Travel»; undo_last → reverted, streak 0. golden_check 11/12 і 12/12 після зміни.
- Не перевірено: recheck у браузері окремо (шлях той самий, що в повного екзамену: `_run_live`), teach і learn — потрібен Grok.
- Коміт: «M3: ask a real question when unsure»

## 13:55 — b/dev-b у main; M4 на справжньому Grok
- Зроблено: злив b/dev-b у main (без конфліктів, після підгонки 13:30). Ключ xAI бачить grok-4.3/4.5/4.6/4.7 і grok-4.20 (reasoning / non-reasoning). Заміряв LEARN на справжньому trace уроку (1001 Book, 1002 Send to approval, 1003 Check UID → Book):
  - grok-4.7: 3/3 ок, але 98–124 с на навчання — забагато для демо;
  - grok-4.6: 2/2 ок, ~53 с;
  - **grok-4.5: 7/7 ок з першої відповіді, 15–24 с** → `GROK_MODEL`;
  - grok-4.20-non-reasoning: ~2.5 с, але 2 з 6 з помилкою (раз не виправилось і після повтору) → тільки `GROK_MODEL_FAST` (answer / teach / add_rule).
- Перевірка (сервер, `POST /api/tools/stop_and_learn` 3 рази поспіль, без кешу, grok-4.5): 15 с / 21 с / 19 с; щоразу R1 `num("Amount") > 5000` → Send to approval, R2 new → Check UID, Book, R3 known → Book; самоперевірка 0 проблем; питання про рівно 5000 є всі 3 рази. Далі ланцюжок на Grok + Playwright: answer «exactly 5000 I book» (2 с) → іспит 11/12 провал C9 (15 с) → teach C9 (2 с, R5 `text("Pay to") == "new account from invoice"` → Reject, першим) → recheck 1 live + 11 rules → 12/12 → Geselle.
- Не перевірено: голосом (тільки через /api/tools), add_rule / M5 ще нема.
- Коміт: «M4: verified on real Grok, pick models»

## 14:05 — Домен med, M5 (правило судді), M4 на уроці 5M.3
- Зроблено: `DOMAIN=med` у `.env`. У domains/*.json додав `ticket_noun` / `ticket_noun_plural` (request / invoice) і `priority_outcomes: ["rejected"]`; `domain.noun()`, `ticket_key()`, `ticket_of()` — усі мої тексти й ключі журналу без «invoice» (policy, exam, learner, rules, db, main, prompts). `impact.py`: `impact`, `live_impact`, `place_judge_rules`, `propose`, `confirm_rule` (golden_overrides + recheck змінених). `learner.add_rule`: ADD_RULE на швидкій моделі, рівно одне нове правило, решта без змін; правило судді код ставить одразу після правил Reject (5M.6), позиція від Grok ігнорується.
- Перевірка без Grok: med golden 11/12 (C9) і 12/12, erp 11/12 без змін; ping `{"ok": true}`. «Over 75 → doctor» у кінці списку змінює 0 кейсів, після place_judge_rules — тільки C12 (Approve refill → Send to doctor) і живий 7003; «under 40 → appointment» — тільки C11.
- Перевірка M4 на справжньому Grok (урок 5M.3 записаний через API уроку у форматі recorder, знімки з `/api/praxisdesk/requests/{no}`, бо сторінки /praxisdesk ще нема; кеш чистився перед кожним прогоном):

  | прогін | learn (grok-4.5) | самоперевірка | питання про 180 | answer → golden | teach C9 → golden |
  |---|---|---|---|---|---|
  | 1 | 21.9 с | 0 проблем | так | 1.8 с → 11/12 (C9) | 2.3 с → 12/12 |
  | 2 | 70.1 с | 0 проблем | так | 1.7 с → 11/12 (C9) | 2.2 с → 12/12 |
  | 3 | 55.0 с | 0 проблем | так | 1.5 с → 11/12 (C9) | 1.7 с → 12/12 |

  Правила щоразу: `num("Days since last visit") > 180` → Book appointment; `num("Other medications") > 0` → Check interactions, Approve refill; default Approve refill; після teach першим `text("Requested by") == "third party"` → Reject. add_rule на Grok (~2 с): «Patients over 75 always go to the doctor» → J1 `num("Age") > 75` → Send to doctor, поставлено після правила Reject, змінює тільки C12, живий 7003 → to_doctor; «under 40» → тільки C11.
- Ризик: learn на grok-4.5 для med 17–70 с (розкид у xAI). grok-4.20-non-reasoning на тому ж уроці 4/4 ок за ~2 с.
- Не перевірено: recheck у браузері для med (нема /praxisdesk), голос.
- Коміт: «M5: judge rule placed after reject rules; domain nouns; M4 verified on med»

## 14:10 — LEARN: спершу швидка модель, запасна — основна
- Зроблено: `learner.learn` спершу питає `GROK_MODEL_FAST` (з одним повтором), і лише якщо правила не пройшли перевірки — `GROK_MODEL`; у skill.history і результаті є `model: fast|main`, у стрічці «Let me think about that a bit longer…» при переході. Для швидкої моделі дві додаткові перевірки: є хоч одне питання; кнопка за замовчуванням — одна з тих, що майстер натискав на уроці.
- Чому друга перевірка: перша версія (лише самоперевірка) на med давала за ~6 с правила, що проходять самоперевірку, але перенавчені — `text("Medication class") == "blood pressure" and …` → Approve, за замовчуванням Send to doctor (майстер цієї кнопки не натискав) → golden 8–10/12 замість 11/12. Самоперевірка такого не ловить: урок вона відтворює. Мій ранній замір «4/4 ок» міряв тільки самоперевірку — помилковий висновок.
- Перевірка (справжній Grok, кеш чистий, кожен прогін — learn → answer → golden → teach C9 → golden):
  - med: прогін 1 — fast не пройшов, main 63.0 с → 11/12 → 12/12; прогін 2 — fast 5.5 с → 11/12 → 12/12; прогін 3 — fast 5.3 с → 11/12 → 12/12; питання про 180 — 3/3; add_rule «over 75» → тільки C12, «under 40» → тільки C11.
  - erp (урок 5.4 з браузера): fast 5.0 с; main 33.9 с; main 20.6 с; самоперевірка 3/3 ок.
- Висновок: приблизно в половині випадків навчання ~5 с, інакше як раніше (+~5 с на спробу швидкої моделі). Найгірше — розкид основної моделі (до ~70 с).
- Коміт: «M4: learn on the fast model first, main model as fallback»

## 14:20 — med повністю в браузері (урок → іспит → C9 → правило судді → живі запити)
- Перевірка (сервер main з PR #6–#8, DOMAIN=med, справжній Grok, справжні кліки):
  - урок 5M.3 на /praxisdesk у вбудованому браузері (5001 Approve, 5002 Book appointment, 5003 Check interactions → Approve, фрази-чипи) → trace 10 подій, `lesson_tickets` правильні, статус «Interactions checked: none critical» у знімку;
  - stop_and_learn 39 с (швидка модель не пройшла перевірки → grok-4.5): `Days since last visit > 180` → Book appointment, `Other medications > 0` → Check interactions, Approve; default Approve; питання про рівно 180;
  - answer 2 с; run_ticket 7004 як Lehrling → відмова;
  - іспит у вікні агента (Playwright) 15 с → **11/12, провал C9**, interactions_checked збігається з кліками (C5–C8, C6, C10);
  - teach C9 2 с → R3 `Requested by == third party` → Reject; recheck 1 live + 11 → **12/12 → Geselle**;
  - add_rule «Patients over 75 always go to the doctor» 3 с → J1 `Age > 75` → Send to doctor, стоїть після R3 (Reject), змінює тільки C12, живий 7003; confirm → overrides `{C12: to_doctor}` → recheck 12/12;
  - живі: 7001 → «I've never seen Medication class 'Opioid painkiller' before…»; 7002 → Reject за R3; 7003 → Send to doctor за J1; 7004 → Approve (approve → рядок у журналі); teach 7001 «Controlled substances always go to the doctor» → R4 → Send to doctor.
- Виправлено: фраза пояснення за замовчуванням («nothing special applies, so …» замість «no rule decided»), з `why` C9 прибрано «(hole: not in the lesson)» — його агент казав уголос.
- Коміт: «M8: med end-to-end in the browser; spoken wording»

## 14:26 — КТ 15:15: сцена кнопками коуча (DOMAIN=med, теплий кеш)
Reset demo → /coach (вбудований браузер, 1024 px) + окно агента (Playwright, AGENT_WINDOW) → урок у /praxisdesk (окрема вкладка) → далі кнопки коуча.

| крок | результат | час |
|---|---|---|
| Reset demo (Menu) | «Demo reset. I'm a Lehrling again.», L1 | <1 с |
| Start lesson → урок 5001–5003 з фразами-чипами | стрічка кроку 1: ⌨/🗣/🖱 усі 10 подій | ~20 с рук |
| Stop & Learn | 2 правила + питання про 180 (кеш; холодний — 39 с) | 0.2 с |
| відповідь «Exactly 180 days is still fine» | **у коучі нема поля відповіді** → через `/api/tools/answer_question`; «Got it.» | 0.0 с |
| 7004 як Lehrling | сервер відмовив, **але в коучі нічого не видно і не чути** | <1 с |
| Start exam | 12 плиток наживо, 11/12, C9 розкритий | 15.2 с |
| пояснення C9 | **поле пояснення сховане** (mode teaching без question) → через API; recheck → 12/12, «Clearance granted: Geselle» | 0.1 + ~3 с |
| правило судді «over 75» → Propose | картка «C12 approved → to_doctor» (сирі коди, без 7003) | 0.2 с |
| Accept | J1 після правила Reject, recheck C12 live → 12/12 | ~3 с |
| 7003 / 7002 | картка «I will: Send to doctor · because J1» / «Reject · because R3» → Approve → журнал | ~6–8 с кожен |
| 7001 | «I've never seen Medication class 'Opioid painkiller' before…», **поле пояснення сховане** → через API; правило R4 → картка Send to doctor → Approve | ~6 с + 3.5 с |
| 7004 | картка «I will: Approve refill · because» (порожньо) → Approve | ~6 с |
| Undo (7004) | рядок закреслено, «Undone: approved 7004» | <1 с |

Логи за прогін: 0 ERROR; WARN — favicon 404 ×3, learn.retry (швидка модель, очікувано).

Що зламалось / незрозуміло судді:
1. (FE) нема поля відповіді на «Lehrling asks» — без голосу сцена стоїть.
2. (Dev A + FE) поле пояснення після провалу і після «не знаю» не з'являється: коуч чекає `question`, а режим teaching ставили лише з `case`.
3. (Dev B) відмова Lehrling і «Should I go ahead?» не потрапляють у стрічку — без голосу їх не видно.
4. (FE) провал C9: Input і Master expected — сирий JSON.
5. (FE) картка правила: «approved → to_doctor», нема живого 7003.
6. (FE + Dev B) картка рішення: «because J1» / порожньо для default.
7. (Dev B) стрічка шумна: «Page is ready» після кожного поля, сирі коди «approved», «to_doctor»; «Done. approved.».
8. (FE) червоний індикатор grok_voice: це «untested» (голос ще не відкривали) — має бути сірим.
9. (Dev A) плитки «· default», «Undone: approved 7004», «Got it.» без змісту, favicon 404 у лозі.
10. (FE, дрібне) у меню слово «med»; живі 7001–7004 захардкожені в coach.js; крок 2 не показує дію «інакше» (default).

## 14:27 — виправлення після прогону (свої файли)
- teaching завжди з question (store.set_mode; exam: «Why is C9 Reject, not Approve refill?») → коуч показує поле пояснення; `pending.because_text`; `expected_button` / `actual_button` у кейсах іспиту; плитка «· otherwise» замість «· default»; «Undone: Approve refill on request 7004»; answer без змін → «Got it. My rules already work that way.»; favicon → 204.
- Перевірка в коучі: Start exam → 11/12 (14.7 с) → поле «Why is C9 Reject, not Approve refill?» видно → Teach кнопкою → 12/12, Geselle (5.4 с). Golden 11/12 без змін.
- Коміт: «M8: coach fixes — teaching question, readable tiles, undo text»

## 14:32 — Тести адаптивності (TZ 16), наживо, DOMAIN=med
| тест | що робив | результат | ок |
|---|---|---|---|
| інший урок | /praxisdesk: 5001 Approve (чип), **5002 Approve refill** + «Cholesterol pills are fine without a visit.» (подія say через /api/lesson/event — мікрофона в автоматизації нема), 5003 Check interactions → Approve; Stop & Learn | інші правила за 5 с (fast): `Other medications > 0` → Check, Approve; `Medication class` blood pressure/cholesterol → Approve; diabetes без ліків → Approve; **правила 180 днів нема**. Іспит наживо (14 с): **7/12, провали C2, C4, C6, C9, C10** (замість лише C9) | ✅ |
| правило не з підказок | стандартний урок → 12/12 Geselle → «Patients taking more than 3 other medications go to the doctor» | J1 `Other medications > 3` → Send to doctor, після правила Reject; impact: **тільки C6** (Book appointment → Send to doctor; єдиний кейс із 4 ліками), живих змін нема; Accept → overrides {C6: to_doctor}, recheck 12/12 | ✅ |
| свій випадок судді | коуч «Your own case»: 6001 + Dose change; потім 6001 + Age 90 (після «over 75») | 9001: «I've never seen Medication class 'Thyroid' or Dose 'Dose change' before. What should I do…», поле пояснення з цим текстом; 9002: «I will: Send to doctor · because J2» без питань | ✅ (після виправлення нижче) |
| холодний старт | Reset cache (16 файлів видалено, кеш 0) → `scripts/e2e.py` | **13/13 за 52 с**: урок 2.7 с, learn 4.8 с, answer 2.4 с, 7004 відмова, іспит 11/12 C9 15.1 с, teach → 12/12 Geselle 6.3 с, add_rule C12 3.6 с, 7003 to_doctor, 7002 rejected, 7001 питання, teach → Send to doctor, undo | ✅ |
| grep | `grep -rn "5001\|7003\|6009\|C9\|Huber\|Tramadol" app/` | 2 збіги, обидва в docstring (impact.py:51, learner.py:394); у логіці нема | ✅ |

Виправлено під час тестів (rules.py, store.py, domains/*.json): перша версія на 6001 + Dose change питала лише про «Thyroid»; а з Age 90 агент питав би, навіть коли правило судді вже відправляє до лікаря. Тепер `_unseen` повертає всі незнайомі значення (у питанні до двох), незнайоме значення не викликає питання, якщо рішення обережне (`safe_outcomes` у домені: med rejected / to_doctor / appointment, erp rejected / pending_approval); питання режиму teaching для живого чи власного запиту — власна причина агента з rules.decide. Golden: med 11/12 і 12/12, erp 11/12, live-рішення 7001–7004 і 3001–3004 без змін. golden_check: заголовок «ticket» замість «invoice».
- Коміт: «M3: ask about every unseen value, no question for cautious outcomes; adaptivity tests»

## 14:56 — злиття PR команди
- Злито: FE `cursor/coach-exam-teach-8a94` (разом з `coach-answer`): поле відповіді на «Lehrling asks» і поле пояснення під провалом іспиту; Dev B `cursor/med-e2e-percept-d4be`: голосова сесія чекає `session.updated`. Емітів відмови / «Should I go ahead?» від Dev B ще нема.
- Перевірка в коучі: питання про 180 → «Your answer» + Enter → «Got it. My rules already work that way.», режим idle; Start exam → 11/12 (14.7 с) → поле «Why is C9 Reject, not Approve refill?» одразу під провалом → Teach → 12/12 (5.0 с).

## 14:58 — голос
- Перевірка `/ws/voice` (Grok Voice) без мікрофона: фраза озвучена через `/api/voice/tts` → `afconvert` у PCM16 24 кГц → `start`, `ptt_down`, `audio`, `ptt_up` як у voice.js.
  - «What did you learn?» → за 0.8 с виклик `get_state`, через 1.8 с голосова відповідь (~12 с аудіо). Зміст слабкий: get_state у режимі idle віддає лише «I'm ready. What should we do?» → агент сказав «I haven't started a lesson yet… my current skill has 4 rules».
  - режим deciding (run_ticket 7004) → «Approve.» → `decide` за 2.4 с → «Done — the action has been approved.», рядок 7004 approved у журналі, режим idle.
  - `tail_logs.py --component voice --level WARN`: порожньо.
- Запасний голос `/api/voice/fallback` (текст від Web Speech): «approve» → decide, «undo that» → undo_last ✓; «What did you learn?», «start the exam», «run request 7003» → «I didn't catch that» (у voice_intents нема цих шаблонів). Сам Web Speech у браузері автоматизацією не перевірити.

## 15:00 — Reset demo
- Зроблено: `/api/reset` додатково скидає непідтверджене правило судді (`impact._pending`) і буфер подій (перезавантажений коуч не показує минулий прогін). `scripts/reset_check.py` — 11 перевірок.
- Перевірка 2 рази: (1) після голосових тестів — 31 мс; (2) кнопкою Reset demo у коучі після повного e2e — 112 мс у браузері (71 мс сервер). Обидва рази: L1 streak 0, журнал порожній (live і sandbox), skill / trace / exam_last / golden_overrides / власні випадки видалені, conversation idle, pending і proposal порожні, кеш Grok на місці (10 файлів).
- Помічено (FE): без перезавантаження сторінки коуч лишає старі рядки в «Agent · live».

## 15:03 — прогрів кешу
- Після Reset: `scripts/e2e.py` 13/13 за 34 с (кеш від холодного прогону). Але сцена йде з уроку, записаного руками в `/praxisdesk`, а його трейс інший (порядок fill/say), тому прогрівав ще й ним: урок 5001–5003 з фразами-чипами в /praxisdesk → решта сцени тими самими викликами, що й кнопки коуча, з текстами з `golden/med_phrases.json`.
- Перевірка: Reset → той самий урок руками → **Stop & Learn 4 мс** (з кешу); answer 0.0 с, teach C9 0.0 с, add_rule 0.0 с; іспит 13.2 с і recheck 2 с (Playwright, не Grok); живі запити по 2.5 с; teach 7001 3.2 с (Grok з кешу + повтор у браузері). Кеш: 13 файлів, Reset їх не чіпає.
- Увага для сцени: кеш спрацьовує на тих самих текстах. Інша фраза відповіді чи пояснення — запит до Grok (fast-модель ~3–5 с).

## 15:21 — main 5bd8228 (6 PR фронтенду), перевірка
- `git pull` → 5bd8228, сервер перезапущено. `scripts/reset_check.py`: 11/11, 57 мс. `scripts/e2e.py` на теплому кеші: 13/13 за 37 с. Після мержу FE нічого не зламалося, виправлень не треба.

## 15:23 — сцена в коучі очима (Playwright-скриншоти)
- `scripts/stage_screens.py`: Reset demo (через «Menu ⋯») → Start lesson → урок 5001–5003 у /praxisdesk чипами-фразами → Stop & Learn → відповідь → 7004 (замок) → іспит → пояснення → правило судді → Accept → 7003 → Approve. Скриншоти в `docs/screens/`, хронологія в `docs/screens/notes.txt`. Весь прохід 40 с на теплому кеші.
- Працює: «Thinking with Grok…» видно (03; на теплому кеші відповідь 4 мс, тож для знімка скрипт притримав відповідь на 2 с); питання про 180 днів і поле відповіді (04); «Otherwise: Approve refill» (04); замок «Locked: Lehrling has not passed the exam.» на 7004 (05); живі 7001–7004 з API з іменами й ліками (05); 11/12, таблиця полів C9, «I did: Approve refill / Master expected: Reject», поле пояснення під провалом (06); 12/12 «1 run live, 11 re-checked», «Clearance granted: Geselle» (07); картка правила «C12 Approve refill → Send to doctor», «Live: 7003 → Send to doctor» (08); 7003 «I will: Send to doctor · because Patients over 75 always go to the doctor» (09).
- Проблеми (для FE, не блокують):
  1. У кроці 2 під кожним правилом сирий DSL (`num("Days since last visit") > 180`) і слово «voice» — судді це не читатимуть; DSL дрібніше/сховати, «voice» → «from your words».
  2. Картка правила не показує сам текст правила й питання «Should I adopt it?» — лише зміни.
  3. Reset demo схований у «Menu ⋯» — на сцені це зайвий клік; можна лишити, але знати.
  4. Після Teach сторінка не прокручується до рахунку 12/12 і рівня — бачимо тільки стрічку праворуч (07).
  5. У стрічці агента досі сирі коди («rejected», «to_doctor») — це Dev B (executor).

## 15:26 — кеш для уроку з 2 запитів (5001 + 5002)
- Урок у /praxisdesk кнопками коуча: 5001 + чип 1 → Approve refill; 5002 + чип 2 → Book appointment. Перший Stop & Learn (кешу нема): 22.2 с, 2 правила і питання «Does 'more than six months' include exactly 180 days?». Далі прогріто відповідь (1.8 с), пояснення C9 (5.6 с), правило судді (2.6 с).
- Перевірка після Reset, той самий урок: **Stop & Learn 0.02 с** з кешу. Кеш 13 → 17 файлів.
- **Увага:** без 5003 агент не знає про перевірку взаємодій. Іспит **6/12**, після пояснення C9 **9/12** — Geselle не буде; правило судді все одно показує C12. Без відповіді на питання — 5/12 (C1, C3, C5, C7, C8, C9, C11).

## 15:26 — docs/STAGE.md
- Шпаргалка: розкладка вікон, дослівні фрази з `golden/med_phrases.json`, правило судді + 2 запасних (over 75 → C12; under 40 → лише C11, перевірено в тестах адаптивності; controlled → у іспиті нема controlled-кейсів, усі 12 «No», змін нема, живий 7001), порядок кнопок, тайминг 2/3/5 хв, дії при збоях. У 2-хв версії попередження: без 5003 іспит 6/12 → 9/12.

## 15:26 — BUILD_SUMMARY: причина зміни домену
- Додано причину переходу на медицину (рішення о 13:40) зі слів команди.

## 15:27 — STAGE: 2-хв версія на повному уроці
- Рішення команди: 2 хв = повний урок 5001–5003 (кеш теплий), без замка 7004 і без правила судді; іспит 11/12 → 12/12, Geselle. Короткий урок 5001+5002 прибрано зі шпаргалки (давав 6/12 → 9/12).

## 15:37 — PR #19 Dev B (f38d2dc): перевірка, мерж лишаємо
- `git pull` → f38d2dc; `pip install -r requirements.txt` (пакет `mcp` імпортується); сервер перезапущено.
- `reset_check.py` 11/11 (59 мс); `e2e.py` **13/13** за 53 с. Learn у e2e 5.1 с замість 0.0: кеш на трейсі e2e не спрацював (PR ключ кешу не чіпає). Сценічний урок 5001–5003 із /praxisdesk після Reset — **0.02 с з кешу**, тож на сцену не впливає.
- Голос (`/ws/voice`, фрази через TTS → PCM):
  - «What did you learn?» → `get_state` → «I'm at level Lehrling. I know 3 rules: …» → голосом перелік правил ✅ (раніше «I'm ready»).
  - «Start the exam.» → `start_exam` 0.7 с, далі голосом хід іспиту → 11/12 ✅.
  - «Run request 7004.» як Lehrling → «I haven't passed the exam yet» — у стрічці коуча ✅.
  - після пояснення C9 (12/12, Geselle): «Run request 7004.» → у стрічці коуча «I will Approve refill, because default: nothing special applies, so Approve refill. Should I go ahead?» ✅; «Yes.» → `decide` → «Done: Approve refill.», голосом «Done — the refill for request 7004 has been approved.», 7004 approved у журналі ✅.
- Запасний голос: «What did you learn?» → get_state з підсумком, «run request 7003» → run_ticket, «start the exam» → start_exam ✅.
- Дрібне (Dev B): «Done: Approve refill.» лише голосом — у стрічці коуча після Yes видно «Approve refill» і сирий «approved»; фраза «because default: nothing special applies, so Approve refill» задовга для голосу.
- Відкат f38d2dc не потрібен.

## 15:39 — коротше пояснення для «інакше»
- `rules.py`: пояснення default-гілки «default: nothing special applies, so Approve refill» → «nothing special applies». Тепер: «I will Approve refill, because nothing special applies. Should I go ahead?».
- Перевірка: e2e 13/13 (кеш спрацював, learn 0.0 с), golden_check з overrides 12/12, reset_check OK. Ключ кешу Grok не залежить від цього тексту.

## 15:56 — PR #20 Dev B (c5e0160): Percept-1 через LiveKit, без ключів
- Сервер перезапущено. `reset_check.py` 11/11 (69 мс), `e2e.py` **13/13**.
- `LIVEKIT_*` у .env порожні → `/api/health`: `percept: missing`, `voice_provider: grok`. Коуч: «voice · Grok»; Start voice просить лише мікрофон (getDisplayMedia не викликається — перевірено підміною в сторінці), статус «ready».
- Голос `/ws/voice`: «Run request 7004.» → «I will Approve refill, because nothing special applies. Should I go ahead?» ✅; «What did you learn?» в idle → «I'm at level Geselle. I know 8 rules: …» ✅ (у режимі deciding — «I am waiting for you to approve…», як і має бути).
- SPACE на уроці: **не перевірено наживо.** Playwright із фейковим мікрофоном (headless і видиме вікно): SPACE ловиться, Percept пропущено (`perceptAvailable=false`), `getUserMedia` викликано — але проміс мікрофона в автоматизації на macOS не повертається, тож запису й транскрипції нема. Потрібна ручна перевірка зі справжнім мікрофоном (30 с). За кодом: якщо відпустити SPACE раніше, ніж браузер дасть мікрофон (перший раз — вікно дозволу), запис стартує після і закінчиться лише наступним натисканням.
- П.3 (LiveKit з ключами) не робився: ключів у .env нема.
- STAGE.md: розділ «Mazed» — коли вмикаємо, яке вікно шарити, як вимкнути на сцені.

## 18:13 — термінова перевірка голосу і підказки для зйомки
- 18:01: `./run.sh` на main 02e044b (він зупинив сервер, що вже був на :8000). LIVEKIT_* тепер задані → health `percept: configured`, токен 200, «Percept-1 joined». Голос Grok на `/ws/voice`: «What did you learn?» → get_state 0.7 с + відповідь голосом. e2e 13/13 за 36 с, Reset. Голос Percept наживо не перевірено (нема мікрофона в автоматизації).
- Підказки на прохання (для зйомки): `static/hints.js` (новий файл; у coach.html і praxisdesk.html по рядку `<script>` — це файли FE, правка на пряме прохання). Коуч: кнопка «Use: …» під полями Your answer / Your explanation / Rule / пояснення «не знаю» вставляє точний текст (кнопку дії натискаєш сам); під Start lesson — план уроку; біля голосу — «After Accept, say: Run request 7003.». PraxisDesk (лише вкладка майстра; у вікні агента `?actor=agent` нічого) — план уроку зверху. Сховати/показати: H поза полем вводу або Menu → Hide hints. Тексти: answer/explanation з `golden/med_phrases.json`, план, правило, «не знаю» і голос — `domains/med.json` → `stage_hints` (у Grok не йдуть: learner шле лише app_context).
- Перевірка: 6 підказок у коучі на місці, «Use:» заповнює поле, H ховає і повертає; на сторінці агента 0 підказок і рівно одна кнопка «Approve refill» (executor клацає get_by_role exact). reset_check 11/11. Повний e2e після підказок не ганяв, щоб не збити зйомку; логіка сервера не змінювалась.

## 19:03 — обрив інтернету, перезапуск, кеш прогріто заново
- ~18:59: на ноутбуці зник інтернет → health ok=false (Grok «Connection error», STT/TTS DNS «nodename nor servname»), LiveKit «failed to reconnect to the livekit room». Через хвилину мережа повернулась; 19:00 `./run.sh` начисто → health ok, `percept: configured`; голос `/ws/voice` «What did you learn?» → відповідь за ~2 с.
- Кеш Grok був порожній: о 18:18 натиснули Reset cache (28 записів видалено).
- Прогрів сценічного уроку (5001–5003 чипами в /praxisdesk, решта тими ж викликами, що кнопки коуча, тексти з med_phrases.json і підказок коуча): прохід 1 — 61 с, learn 5.5 с (3 правила + питання про 180), іспит 11/12 C9, пояснення → 12/12 Geselle, правило «over 75» → тільки C12, 7003 → Send to doctor, 7002 → Reject, 7001 → питання → teach → Send to doctor. Прохід 2 після Reset — **Stop and learn 0.01 с**, answer/teach/add_rule 0.0 с, нових записів у кеші нема (6). Reset demo → reset_check 11/11.

## 19:09 — запуск у суддів з репозиторію (чистий клон)
- Репозиторій публічний (github.com 200). У git нема `.env`, `data/`, ключів; у `.env.example` ключі порожні.
- Чистий клон з GitHub (a214517) у тимчасову теку, як суддя: `python3 -m venv` (3.14), `pip install -r requirements.txt` 19 с, `playwright install chromium` OK; `.env` з `.env.example` + лише XAI_API_KEY; `PORT=8010 ./run.sh` → health ok (Grok, STT, TTS, вікно агента), голос Grok (LiveKit порожній), `/coach`, `/praxisdesk`, підказки 200.
- `APP_BASE=http://127.0.0.1:8010 scripts/e2e.py` на порожньому кеші: **13/13 за 96 с** (learn 47.9 с; 11/12 C9 → 12/12 Geselle → C12 → 7003/7002/7001 → undo). Голос на клоні: «What did you learn?» → get_state + відповідь голосом. Сервер клону зупинено, клон видалено (у його .env була копія ключа).
- Виправлено: `run.sh` друкує адреси з `$PORT` (було жорстко 8000) і зупиняється з поясненням, якщо Python < 3.12 (нові `av` для LiveKit і FastAPI вимагають 3.12/3.11; системний macOS 3.9 не підходить). README: вимоги (Python 3.12+, ключ xAI з доступом до моделей), розділ «Try it» на 6 кроків з підказками, перший learn 5–50 с, Reset demo, e2e з APP_BASE.
