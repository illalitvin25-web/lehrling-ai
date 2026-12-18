# Dev A build log

## 13:05 — Фаза 0, структура і контракти
- Зроблено: структура розділу 4 (app/, scripts/, contracts/, domains/, golden/, docs/), requirements.txt і .env.example з розділу 3, .gitignore (data/, .env, .venv); contracts/*.json за розділом 6 + contracts/README.md із сигнатурами (logs, config, domain, events, store, rules, policy, trust, learner, impact, exam, db) і тим, що Dev A чекає від Dev B (grok, executor, tools/voice routers); domains/erp.json (6.1 + службові ключі для політики й golden_check); golden/erp_invoices.json (19 рахунків), erp_exam.json (12 кейсів з inputs, snapshot_fields, expected), erp_live.json (4) — згенеровано з таблиць 5.3–5.6; run.sh, README.md.
- Перевірка: усі JSON парсяться; 19 рахунків, 12 кейсів, 4 живі; snapshot_fields кожного кейсу = рахунок + inputs.
- Коміт: див. git log («Phase 0: …»)
- Проблеми і рішення: FE (fe/phase-1) уже читає записи з ключами-підписами або snake_case → API рахунків віддає ключі-підписи (`"Invoice no"`), список — `{"invoices": [...]}`, журнал — `{"log": [...]}`. У domains/erp.json додав службові ключі (`input_options`, `intermediate_flags`, `spending_actions`, `amount_field`, `over_limit_outcome`, `custom_ticket_start`), щоб рушій не знав про домен.
- Ключові запити: «прочитай TZ.md і PROMPTS.md, починай розробку».
