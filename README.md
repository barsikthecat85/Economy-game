# Economy Game — Web v0.7.0 / Engine v0.5.0


Экспериментальная российская экономическая стратегия, старт 8 декабря 2026 года. Python 3.12, стандартная библиотека, без платных API. Все будущие события и показатели — игровые, не финансовый прогноз. Отдельный проект, не зависит от Stocks Lab и Bond Lab.

## Запуск локально

```sh
python -m unittest discover -s tests -v
python -m economy --seed 20261208 --months 12
python -m economy --seed 20261208 --months 12 --rate 17
```

`economy/core.py` — чистая функция месячного перехода; `economy/session.py` — правила одиночной и совместной партии; `data/start.json` — снимок фактов с источниками и отдельно модельные допущения. `docs/architecture.md` — контракт будущего сайта. CI запускает тесты и прогон кампании. Даты фактов различаются; инфляция 6,9% — октябрь, не декабрь. Бюджет 2027 — план, не исполнение. Для первого неполного декабря используется месячный прокси бюджета 2027; календарное сезонное исполнение будет добавлено отдельно. Индексы акций и облигаций нормированы к 100, а не являются котировками IMOEX/RGBI.

## Игровые правила

- Один ход — условный месяц; 49 ходов до конца 2030, первый декабрь 2026 неполный и пока считается полным месяцем.
- Председатель ЦБ предлагает ставку, временное предоставление ликвидности и направление пруденциальной политики. Минфин предлагает изменение расходов/налогов, расходование ликвидной части фонда, долю длинных заимствований.
- Крупное изменение ставки может отклонить совет; изменение бюджета требует согласования. Это игровые вероятности, не реконструкция юридической процедуры.
- В одиночной партии второе ведомство действует по прозрачному NPC-правилу. В кооперативной партии ход происходит после решений обоих игроков, порядок подачи не влияет на результат.
- Случайные потоки разделены по типу события и сектору; одинаковые seed, версия и решения дают один результат. Война, санкции и нефть воздействуют на общий фактор риска, но не контролируются игроками.
- Сценарии дефолтов относятся только к синтетическим отраслевым группам. Не приписывать дефолты реальным эмитентам.
- Окончание кампании по лимиту ходов; цели: инфляция около 4%, устойчивый рост, отсутствие банковского кризиса и бюджетных просрочек. Политическая отставка, рейтинг результатов и реструктуризация пока не реализованы.

## Статус

GAME-01 — расчётный прототип и доменный контракт. Не веб-сайт; нет сетевого API, PostgreSQL, аутентификации, опубликованной ссылки или реальной многопользовательской комнаты. Калибровка коэффициентов и отраслевых балансов экспертная, не статистическая. Не использовать для инвестиционных решений.

## GAME-04 (current)

Federal, regional and SFR fiscal subsystem with dated legislative anchors, persistent delayed reforms, budget-rule proxy, NWF, sovereign debt lots and gross auction funding. See [GAME-04 documentation](docs/game04.md) and [baseline data](data/fiscal_baseline.json). GAME-01 descriptions above are historical; current behavior is governed by newer module docs. Run the same unit tests and CLI. Still a simulation core, not a deployed web game.

## GAME-05 (current)

Fictional institutional votes, fiscal approval, role departure, strategic and diplomatic external events, sanctions and trade settlement. [Documentation](docs/game05.md) and [dated baseline](data/external_baseline.json). All future political and economic events are simulated, not forecasts. The web application is not deployed yet.

## GAME-06 (current)

Рабочий браузерный MVP, независимые временные кампании, решения ЦБ/Минфина, расчётные графики, новости и журнал. Запуск из корня:

```sh
python -m venv .venv
.venv/bin/pip install -r requirements-web.txt
.venv/bin/python -m uvicorn economy.web:app --host 127.0.0.1 --port 8765
```

Откройте http://127.0.0.1:8765. Один процесс, временное хранение в памяти. Не публиковать как production до GAME-07/08. [Документация](docs/game06.md). Устаревшие описания GAME-01–05 выше сохранены как история разработки. Версия математического ядра не изменена.

## GAME-07 (current)

Постоянные кампании, аккаунты, кооператив и турниры. PostgreSQL required. Production candidate: `economy.server:factory --factory`, path `/economy/`. Set `ECONOMY_DATABASE_URL`, initialize with `python -m economy.init_db`; use secure cookies behind HTTPS. See [GAME-07](docs/game07.md). Earlier launch instructions refer to legacy temporary demo only. VPS deployment GAME-08.

## GAME-08 (deployment candidate)

Install on existing Ubuntu VPS only after review: `bash deploy/preflight.sh` then `bash deploy/install.sh --apply`. See [GAME-08 deployment](docs/game08.md). Independent database, one worker, systemd memory cap, nginx prefix, scoped rollback and daily backups. CI measurements are not production measurements. No deployment occurs via CI.

## GAME-09 research (offline only)

`python -m economy.research --seeds 20` runs the historical CPI diagnostic and paired scenario stress tests. See [GAME-09 audit](docs/game09.md). The web game remains engine 0.5.0; research candidate 0.6.0 is not enabled for players or existing saves.

## GAME-09.2 research (offline only)

`python -m economy.research09_2 --seeds 20` compares the unchanged GAME-09 research version with the candidate 0.6.1 and reports historical reference diagnostics. See [GAME-09.2](docs/game09_2.md). Production version and saves remain unchanged.

## GAME-09.3 / GAME-10 offline research

`python -m economy.research09_3 --seeds 20` compares 48 fictional corporate borrower cohorts with GAME-09.2 and runs four full calendar prototype campaigns. See [research design](docs/game09_3_10.md) and [GAME-11–16 roadmap](docs/roadmap_game11_16.md). Not enabled in the production web game.

## GAME-11 — events and financial sentiment (research only)

`python -m economy.research11 --seeds 4` runs 16 full calendar scenarios with 220 authored fictional event templates, heterogeneous sentiment, auction repricing and a synthetic capitalization/GDP measure. See [GAME-11](docs/game11.md). Not enabled in the deployed web game.

## GAME-12 authority (research only)

`python -m economy.research12 --seeds 2` verifies eight full calendar campaigns with daily facility settlement and primary issue accounting. `python -m economy.briefing12 --role cb > briefing.html` generates a read-only offline briefing with contextual icons. See [GAME-12](docs/game12.md) for implemented scope and limits. No production activation.

## GAME-12.1 FX and external crisis (research only)

`python -m economy.briefing12 --fx --role cb > briefing.html` previews FX actions and severe escalation indicators. See [GAME-12.1](docs/game12_fx.md). Not enabled in the production game.

## GAME-12.2 / GAME-13 (research only)

`python -m economy.research13 --seeds 1` runs four full calendar campaigns with finite portfolios, prefunding and autonomous actor decisions. `python -m economy.briefing12 --agents --role fin > briefing.html` generates an offline briefing with information icons. See [GAME-13](docs/game13.md) for precise limitations. No production activation.

## GAME-14 advisers (research only)

`python -m economy.research14 --seeds 1` runs four full calendar campaigns evaluating forecast quality and conditional monthly policy comparisons. `python -m economy.briefing12 --advisors --role cb > briefing.html` generates a read-only offline briefing with context icons. See [GAME-14](docs/game14.md). No production activation.

## GAME-15 interactive research headquarters

`python -m economy.headquarters15 --role cb` or `--role fin` starts a loopback-only browser campaign. See [GAME-15](docs/game15.md) and [GAME-16 release gates](docs/game16_release_plan.md). No production activation, persistent saves or multiplayer in this candidate.
