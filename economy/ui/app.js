'use strict';
const $=id=>document.getElementById(id);
const fmt=(x,d=2)=>typeof x==='number'&&Number.isFinite(x)?x.toLocaleString('ru-RU',{minimumFractionDigits:d,maximumFractionDigits:d}):'—';
const pct=x=>fmt(x)+'%';
const trn=x=>fmt(x,3)+' трлн ₽';
const usd=x=>fmt(x,2)+' млрд $';
const roleNames={cb:'Председатель ЦБ',fin:'Министр финансов'};
const names={overview:'Сводка',markets:'Рынки',firms:'Предприятия',banks:'Банки',budget:'Бюджет',external:'Внешний контур',politics:'Политика',news:'Новости и доклады',decision:'Решения',journal:'Журнал',sources:'Источники'};
const sectors={oil_gas:'Нефть и газ',metals:'Металлургия',developers:'Девелопмент',transport:'Транспорт',retail:'Розница',banks:'Банки'};
const statusNames={active:'Нормальное',technical:'Технический дефолт',default:'Дефолт',bankrupt:'Банкротство',watch:'Надзор',resolution:'Санация',failed:'Прекращение деятельности',talks:'Переговоры',ceasefire:'Перемирие',settlement:'Соглашение'};
const labels={vat:'НДС',other_turnover:'Другие оборотные налоги',profit_tax:'Налог на прибыль',personal_income_tax:'НДФЛ',other_non_oil:'Прочие ненефтегазовые',oil_gas:'Нефтегазовые',defense:'Оборона',social_excluding_sfr_transfer:'Социальная политика без СФР',economic_policy:'Экономика',other:'Прочие',region_transfer:'Трансферты регионам',sfr_transfer:'Трансферт СФР',interest:'Проценты',universal:'Универсальные',corporate:'Корпоративные',regional:'Региональные',donor:'Доноры',industrial:'Промышленные',transfer_dependent:'Трансфертозависимые',government:'Правительство',duma:'Госдума',federation_council:'Совет Федерации',president_signature:'Президент',energy:'Энергетика',finance:'Финансы',technology:'Технологии',asia:'Азия',europe:'Европа',other:'Прочие'};
const eventNames={strategic_development:'Стратегическое развитие конфликта',infrastructure_disruption:'Нарушение работы инфраструктуры',diplomacy:'Изменение дипломатической фазы',sanctions_tightened:'Ужесточение ограничений',sanctions_relief:'Смягчение ограничений',global_slowdown:'Замедление мировой экономики',commodity_disruption:'Сырьевой шок',payment_disruption:'Сбой международных расчётов',board_reject:'Совет директоров отклонил ставку',budget_reject:'Бюджетное предложение отклонено',tax_reform_effective:'Налоговая реформа вступила в силу',tax_reform_approved:'Налоговая реформа согласована',tax_reform_rejected:'Налоговая реформа отклонена',technical_default:'Технический дефолт',default:'Дефолт',bankruptcy:'Банкротство',restructuring:'Реструктуризация',rating_migration:'Изменение рейтинга',bank_watch:'Усиленный надзор',bank_resolution:'Санация банка',bank_failed:'Прекращение деятельности банка',bank_active:'Стабилизация банка',bank_capital_crisis:'Банковский кризис',bank_recapitalization:'Докапитализация',repo_arrears:'Просрочка РЕПО',fiscal_arrears:'Бюджетная просрочка',sovereign_principal_arrears:'Просрочка погашения госдолга',sfr_arrears:'Просрочка СФР',debt_ceiling_breach:'Превышение долгового лимита',institutional_review:'Институциональная проверка',cb_voluntary_resignation_submitted:'Заявление об отставке председателя ЦБ',office_departure:'Прекращение полномочий'};
let current=null, tab='overview', busy=false, messageTimer;
const persistent=location.pathname.startsWith('/economy/');
const base=persistent?'/economy':'';
let inviteCode=new URLSearchParams(location.hash.slice(1)).get('invite');
if(inviteCode)history.replaceState(null,'',location.pathname);
function el(tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=String(text);return n}
function append(p,...children){p.append(...children);return p}
function say(text){$('message').textContent=text;$('message').hidden=false;clearTimeout(messageTimer);messageTimer=setTimeout(()=>$('message').hidden=true,6500)}
async function api(path,method='GET',body){const options={method,credentials:'same-origin',headers:{}};if(method!=='GET')options.headers['X-Economy-Action']='1';if(body!==undefined){options.headers['Content-Type']='application/json';options.body=JSON.stringify(body)}const r=await fetch(base+path,options);if(!r.ok){let msg='Ошибка '+r.status;try{const d=await r.json();msg=typeof d.detail==='string'?d.detail:'Проверьте параметры решения ('+r.status+')'}catch{}throw Error(msg)}return r.status===204?null:r.json()}

const metricHelp=Object.freeze({
  "Ключевая ставка": "Основная ставка денежно-кредитной политики. Влияет на стоимость денег, кредитование, доходности облигаций и спрос. Изменение инфляции происходит с задержкой; повышение ставки не гарантирует укрепления рубля.",
  "Инфляция": "Изменение общего уровня потребительских цен за год, в процентах. Цель ЦБ — 4%. Высокая инфляция снижает покупательную способность и может требовать более жёсткой политики.",
  "ВВП": "Темп роста реального ВВП, а не размер экономики. Положительное значение означает расширение выпуска. В игре показатель модельный и чувствителен к кредитованию, спросу и внешним условиям.",
  "Темп ВВП": "Темп роста реального выпуска, в процентах. Низкий рост ухудшает спрос, доходы бюджета и положение предприятий.",
  "USD / RUB": "Число рублей за доллар. Рост означает ослабление рубля; это может увеличить экспортные доходы в рублях и одновременно удорожить импорт.",
  "USD/RUB": "Рубли за доллар. Рост курса означает ослабление рубля, а не укрепление.",
  "CNY/RUB": "Рубли за юань. Рост курса означает ослабление рубля относительно юаня.",
  "Индекс акций": "Синтетический индекс стоимости акций с начальной базой 100. Показывает динамику модельного рынка, а не капитализацию в рублях.",
  "Акции": "Синтетический индекс фондового рынка, база 100. Рост доходностей облигаций может уменьшать привлекательность акций, но прибыль компаний и риск также важны.",
  "ОФЗ": "Облигации федерального займа. При росте рыночной доходности цена уже выпущенной облигации с фиксированным купоном обычно снижается. Индекс учитывает модельную динамику, не является реальной котировкой.",
  "Корпоративные": "Индекс корпоративных облигаций. Зависит от ставок, кредитного риска и дефолтов; база 100.",
  "Ликвидный ФНБ": "Ликвидная часть Фонда национального благосостояния, трлн рублей. Использование резерва покрывает часть бюджетного дефицита, но уменьшает защиту от будущих шоков.",
  "ФНБ": "Ликвидный бюджетный резерв в модели, трлн рублей. Изъятия ограничены имеющимися средствами и уменьшают резерв.",
  "Безработица": "Доля безработных в рабочей силе. Рост обычно ухудшает доходы и спрос, увеличивает общественное давление.",
  "Доходы населения (индекс)": "Индекс реальных доходов с начальной базой 100. Учитывает покупательную способность, а не сумму зарплаты в рублях.",
  "Кредитный стресс": "Условный индекс финансовой напряжённости от 0 до 100. Чем выше, тем труднее рефинансирование и выше риск дефолтов. Это не вероятность дефолта.",
  "Просрочки бюджета": "Неисполненные бюджетные обязательства, трлн рублей. Возникают, если доступного финансирования недостаточно.",
  "RUONIA": "Рублёвая ставка однодневного необеспеченного межбанковского кредитования. Помогает оценить, насколько денежный рынок следует ключевой ставке.",
  "Спред к ставке": "Разница RUONIA и ключевой ставки в базисных пунктах. 100 б.п. = 1 процентный пункт. Может сигнализировать об избытке или дефиците ликвидности.",
  "Ликвидность": "Доступный денежный буфер банков в модели, трлн рублей. Не равен капиталу: устойчивый по капиталу банк тоже может испытывать нехватку денег для платежей.",
  "РЕПО": "Временное финансирование под обеспечение ценными бумагами с обязательством обратной сделки. Не является безвозвратной помощью или увеличением капитала.",
  "Ставка РЕПО": "Цена временного обеспеченного финансирования. Проценты по нему уменьшают финансовый результат банка.",
  "Доходность, %": "Модельная годовая доходность облигации при заданном сроке. Не равна купонной ставке и не гарантирует фактическую доходность.",
  "ОФЗ 2г": "Модельная доходность ОФЗ на двухлетнем горизонте. Обычно чувствительна к ожидаемой денежно-кредитной политике.",
  "ОФЗ 10л": "Модельная доходность ОФЗ на десятилетнем горизонте. Зависит от ожидаемой инфляции, ставок, предложения долга и премии за риск.",
  "Нефть (модель)": "Условная цена нефти в долларах за баррель. Влияет на экспортные поступления, курс и нефтегазовые доходы бюджета.",
  "Предложение": "Запланированный объём размещения ОФЗ; в разделе политики — предложение на голосование. Единицы указаны в соответствующей таблице.",
  "Спрос": "Объём заявок инвесторов на аукционе, трлн рублей. Его отношение к предложению показывает покрытие спросом; не все заявки принимаются.",
  "Принято": "Объём удовлетворённых заявок на аукционе. Только фактическое размещение создаёт финансирование бюджета.",
  "Доходность": "Годовая доходность отсечения на аукционе; отсутствие значения означает, что доходность не определена. Высокая доходность увеличивает стоимость заимствований.",
  "Рейтинг": "Синтетическая кредитная категория заёмщика. Более низкая категория означает повышенный риск; это не внешний рейтинг и не оценка реального эмитента.",
  "Cash": "Денежные средства предприятия, трлн рублей. Буфер для обслуживания долга и текущих платежей.",
  "EBITDA/год": "Годовая прибыль до процентов, налогов и амортизации. Приближённая оценка операционной способности обслуживать долг, не равна денежному потоку.",
  "Капитал": "Разница между активами и обязательствами в модельном балансе. Поглощает убытки; не равен денежным средствам.",
  "Погашения 12м": "Основной долг к погашению за ближайшие 12 месяцев, трлн рублей. Большие погашения при малом запасе денег усиливают риск рефинансирования.",
  "Долг, трлн ₽": "Остаток основного долга заёмщика в трлн рублей. Оценивать его нужно вместе с денежными средствами, доходами и графиком погашений.",
  "Опер. поток": "Средства от операционной деятельности за ход до обслуживания долга, трлн рублей. В игре упрощённый расчёт.",
  "Рефинансирование": "Новое заимствование для замены погашаемого долга. Не является прибылью; переносит обязательства на будущие периоды.",
  "К уплате проценты": "Начисленные к выплате проценты и соответствующая просрочка, трлн рублей.",
  "К уплате долг": "Основной долг, подлежащий выплате в текущем периоде, включая соответствующую просрочку.",
  "Просрочка": "Обязательства, не оплаченные в срок. Устойчивый неплатёж может привести к дефолту и потерям кредиторов.",
  "RWA": "Активы, взвешенные по риску. Используются в знаменателе показателя достаточности капитала; рискованные активы требуют большего капитала.",
  "Капитал / RWA": "Отношение капитала к активам, взвешенным по риску. Чем ниже, тем меньше запас для поглощения убытков. Игровые пороги не заменяют реальные нормативы ЦБ.",
  "Достаточность": "Отношение капитала банков к RWA, в процентах. Недостаточный запас повышает риск ограничения кредитования и санации.",
  "Кризис": "Флаг системного банковского кризиса по критериям игрового ядра. Не означает автоматически банкротство всех банков.",
  "Накопленные кредитные потери": "Суммарные признанные потери банков по кредитам и межбанковским рискам с начала кампании, трлн рублей.",
  "Кредитные потери": "Признанные убытки банков за последний ход. Уменьшают капитал, даже если денежный платёж ещё не произошёл.",
  "Межбанковские потери": "Потери от проблем банков-контрагентов. Один проблемный банк может ухудшить положение других кредиторов.",
  "Докапитализация": "Финансируемое пополнение капитала банков. Улучшает способность поглощать убытки, но требует бюджетных средств.",
  "Доступность кредита": "Условный коэффициент предложения банковского кредита. Снижение затрудняет рефинансирование предприятий.",
  "Доходы": "Поступления бюджета за указанный период. Не путать годовой план с фактическим месячным исполнением.",
  "Расходы": "Бюджетные расходы за указанный период. Стимулируют отдельные направления, но требуют налогов, резервов или займов.",
  "Дефицит": "Расходы минус доходы. Положительный дефицит требует финансирования; отрицательный означает профицит. Учитывайте период показателя.",
  "Базовая цена нефти": "Условная цена отсечения бюджетного правила. Используется для оценки нефтегазовых доходов и операций с резервом.",
  "Долг": "Остаток основного долга в трлн рублей. Не равен дефициту за период; важны проценты и сроки погашения.",
  "Остаток казны": "Денежный остаток бюджета, доступный для финансирования платежей. Не равен размеру ФНБ.",
  "Погашение следующего месяца": "Объём основного госдолга, который предстоит погасить в следующем месяце.",
  "Проценты": "Купонные и процентные платежи по госдолгу в указанном периоде. Не уменьшают основной долг.",
  "Просроченный основной долг": "Часть основного госдолга, не погашенная в срок. Требует отдельного финансирования.",
  "НДС": "Налог на добавленную стоимость. Повышение увеличивает потенциальные доходы бюджета, но может ускорить рост цен и ослабить спрос.",
  "Прибыль": "В данном разделе — ставка налога на прибыль организаций. Повышение увеличивает потенциальные доходы, но снижает доступные предприятиям средства.",
  "Изменение НДФЛ": "Игровое изменение налоговой нагрузки на доходы физических лиц в процентных пунктах относительно базовой схемы.",
  "Нефтегазовый коэффициент": "Условный множитель налоговой нагрузки нефтегазового сектора; 1 — базовый уровень. Это упрощение налогового законодательства.",
  "Доп. индексация пенсий": "Дополнительное изменение пенсионных выплат относительно базового плана. Поддерживает доходы, но увеличивает расходы.",
  "Валовые заимствования": "Весь объём нового привлечённого долга, включая замещение погашений. Отличается от чистого увеличения долга.",
  "Погашено": "Фактически погашенный основной долг за период.",
  "Изъятие ФНБ": "Средства, направленные из ликвидного резерва на финансирование бюджета.",
  "Пополнение ФНБ": "Средства, возвращённые в резерв при наличии предусмотренного моделью источника.",
  "Резерв": "Доступный запас средств соответствующего фонда. Не путать с годовым доходом.",
  "Просрочки": "Неисполненные в срок обязательства, трлн рублей.",
  "Фаза": "Условное состояние конфликта и дипломатического процесса внутри вымышленного сценария.",
  "Переговорный прогресс": "Синтетическая шкала продвижения переговоров. Высокое значение не гарантирует соглашение.",
  "Военная напряжённость": "Условный показатель напряжённости внешнего сценария. Влияет на финансовый стресс, бюджет и курс; не прогноз реальных военных событий.",
  "Экспортная мощность": "Доля условной нормальной экспортной способности. Ограничения уменьшают объём возможных поставок.",
  "Энергетика": "Индекс внешних ограничений в энергетическом секторе. Чем выше, тем сильнее ограничения в модели.",
  "Финансы": "Индекс внешних финансовых ограничений. Влияет на расчёты и доступность финансирования.",
  "Технологии": "Индекс технологических ограничений. Может ухудшать доступ к оборудованию и производительность.",
  "Платёжные препятствия": "Синтетическая мера затруднений международных расчётов. Увеличивает риск задержки экспортной выручки.",
  "Экспорт": "Стоимость поставленных товаров в модельном периоде, млрд долларов в разделе внешней торговли.",
  "Импорт": "Стоимость ввезённых товаров за модельный период, млрд долларов.",
  "Торговый баланс": "Экспорт товаров минус импорт. Не равен полному текущему счёту и фактическим валютным поступлениям.",
  "Текущий счёт (прокси)": "Упрощённая оценка торгового баланса с учётом прочих внешних потоков; не официальная статистика.",
  "Фактические экспортные поступления": "Часть экспортной стоимости, по которой деньги фактически получены в модели.",
  "Дебиторская задолженность": "В разделе внешней торговли — экспортные платежи, которые ещё не поступили, млрд долларов.",
  "ЦБ": "Условный политический капитал председателя ЦБ от 0 до 100. Низкое доверие повышает риск институционального пересмотра, но не означает автоматическое увольнение.",
  "Минфин": "Условный политический капитал министра финансов. Зависит от исполнения бюджета, экономики и давления групп интересов.",
  "Предупреждения ЦБ": "Число последовательных месяцев низкого политического капитала в модели. Не реальный правовой критерий увольнения.",
  "Предупреждения Минфина": "Число последовательных месяцев низкого доверия к министру в игре.",
  "Население": "В разделе давления групп — индекс общественного недовольства, а не доля опрошенных граждан.",
  "Бизнес": "Условное давление предпринимателей из-за дорогого кредита и слабого спроса.",
  "Регионы": "Условное давление регионов из-за проблем финансирования и обязательств.",
  "Расходы силового блока": "Условное давление в пользу финансирования оборонных и силовых потребностей.",
  "Кривая доходностей ОФЗ (модель)": "Доходности облигаций разной срочности. Наклон отражает ожидаемую траекторию ставок и премии за риск. Модельная кривая не является реальной бескупонной кривой.",
  "Аукционы ОФЗ": "Минфин предлагает объём облигаций, инвесторы подают заявки. Удовлетворённые заявки финансируют бюджет; стоимость займа зависит от доходности.",
  "Кредитные категории": "Модельные доходности корпоративных облигаций по категориям кредитного качества. Чем выше кредитный риск, тем большую премию обычно требуют инвесторы.",
  "Дневные котировки последнего хода": "Условная ретроспективная траектория котировок внутри уже рассчитанного месяца, не реальные биржевые данные.",
  "Политический капитал игровых должностей": "Ресурс доверия и политической устойчивости руководителей в симуляции. Это не рейтинг конкретного реального должностного лица.",
  "Потери банков": "Признанные убытки банков за период, уменьшающие капитал."
});
const decisionHelp=Object.freeze({
  "rate": "Предложение ключевой ставки совету директоров, % годовых. Повышение обычно охлаждает спрос и инфляцию с лагом, но удорожает кредит и может усилить дефолты. Снижение имеет обратные риски. Совет вправе отклонить предложение.",
  "liquidity": "Заявка на временное РЕПО, трлн ₽ за ход. Помогает банкам выполнять платежи. Ограничена обеспечением и условиями операции; возникают проценты и обязательство возврата. Не заменяет капитал.",
  "prudential": "Шкала от −1 до +1: отрицательное значение смягчает требования, положительное ужесточает. Смягчение поддерживает кредитование, но повышает риски; ужесточение ограничивает рискованные операции и может затруднять рефинансирование.",
  "spending_adjustment": "Изменение расходов на экономику относительно месячного плана, трлн ₽. +0,1 означает дополнительные 100 млрд ₽ за месяц. Поддерживает спрос, но увеличивает потребность в финансировании; отрицательное значение сокращает расходы.",
  "vat_delta": "Изменение ставки НДС в процентных пунктах, не в процентах от ставки. Например +1: с 22% до 23%. После согласования действует с задержкой; может увеличить доходы и цены.",
  "cit_delta": "Изменение ставки налога на прибыль в п.п. Повышение увеличивает налоговую нагрузку и может сократить ресурсы компаний для инвестиций и погашений. Требует согласования.",
  "pit_delta": "Изменение условной ставки НДФЛ в п.п. Повышение может увеличить налоговые доходы, но сократить располагаемые доходы населения. Требует согласования и действует с задержкой.",
  "extraction_delta": "Прибавка к условному нефтегазовому налоговому множителю. +0,1 повышает базовый множитель 1 до 1,1. Может увеличить бюджетные доходы и ослабить денежный поток экспортёров.",
  "pension_delta": "Дополнительная индексация относительно плана в долях: 0,01 = 1%. Поддерживает реальные доходы пенсионеров, но требует финансирования. Отрицательная величина уменьшает предусмотренную надбавку.",
  "fund_draw": "Запрос дополнительного использования ликвидного ФНБ, трлн ₽. Сокращает потребность в выпуске ОФЗ, но уменьшает резерв на будущие кризисы. Фактическое изъятие ограничено остатком и потребностью.",
  "long_share": "Целевая доля длинных ОФЗ в новых заимствованиях: 0,5 = 50%. Большая доля снижает ближайшие риски рефинансирования, но может закрепить высокую стоимость долга. Фактическое размещение зависит от спроса.",
  "recap_budget": "Предлагаемый объём бюджетной докапитализации банков, трлн ₽. Может восстановить запас капитала и кредитование. Не гарантирует санацию и осуществляется только при наличии средств и согласовании.",
  "region_transfer": "Изменение месячных федеральных трансфертов регионам, трлн ₽. Дополнительные средства уменьшают давление региональных бюджетов, но увеличивают федеральные расходы.",
  "defense_delta": "Изменение оборонных расходов относительно месячного плана, трлн ₽. Влияет на дефицит и политические согласования. Не управляет физическим ходом конфликта напрямую.",
  "social_delta": "Изменение месячных социальных расходов, трлн ₽. Может поддерживать доходы и общественное доверие; требует бюджетного финансирования и согласования."
});
function helpButton(label,description){
 if(!description)return null;
 const b=el('button','info-button','i');b.type='button';b.setAttribute('aria-label','Справка: '+label);b.setAttribute('aria-haspopup','dialog');
 b.addEventListener('click',()=>openHelp(label,description,b));return b
}
function openHelp(label,description,trigger){
 let dialog=$('context-help');
 if(!dialog){
  dialog=el('dialog','context-help');dialog.id='context-help';dialog.setAttribute('aria-labelledby','context-help-title');
  const h=el('h3');h.id='context-help-title';const body=el('p');body.id='context-help-body';
  const close=el('button','secondary','Закрыть');close.type='button';close.addEventListener('click',()=>dialog.close());
  dialog.append(h,body,close);document.body.append(dialog);
 }
 $('context-help-title').textContent=label;$('context-help-body').textContent=description;
 dialog.addEventListener('close',()=>{if(trigger.isConnected)trigger.focus()},{once:true});
 if(!dialog.open)dialog.showModal();
}
function annotatedLabel(label,description=metricHelp[label]){
 const row=el('span','info-label');row.append(el('span','info-label-text',label));
 const b=helpButton(label,description);if(b)row.append(b);return row
}

function panel(title,wide=false){const n=el('article','panel'+(wide?' wide':''));const h=el('h3');h.append(annotatedLabel(title));n.append(h);return n}
function grid(){return el('div','section-grid')}
function note(t){return el('p','note',t)}
function metrics(items){const g=el('div','metric-grid');for(const [k,v] of items)g.append(append(el('div','metric'),annotatedLabel(k),el('strong','',v)));return g}
function table(headers,rows){const t=el('table');const h=el('thead');h.append(append(el('tr'),...headers.map(x=>{const th=el('th');th.scope='col';th.append(annotatedLabel(x));return th})));t.append(h);const b=el('tbody');for(const row of rows)b.append(append(el('tr'),...row.map((x,i)=>i===0&&metricHelp[x]?append(el('td'),annotatedLabel(x)):el('td','',x))));t.append(b);return append(el('div','table-wrap'),t)}
function kv(obj,format=trn){return table(['Показатель','Значение'],Object.entries(obj||{}).map(([k,v])=>[labels[k]||k,format(v)]))}
function eventText(e){let text=eventNames[e.type]||('Событие: '+e.type);if(e.firm)text+=' · '+e.firm;if(e.bank)text+=' · '+(labels[e.bank]||e.bank);if(e.role)text+=' · '+roleNames[e.role];if(e.from!==undefined&&e.to!==undefined)text+=' · '+(statusNames[e.from]||e.from)+' → '+(statusNames[e.to]||e.to);if(e.channel)text+=' · '+(labels[e.channel]||e.channel);if(e.outcome)text+=' · '+({advance:'успех',setback:'неудача',unchanged:'без изменений'}[e.outcome]||e.outcome);if(typeof e.amount==='number')text+=' · '+trn(e.amount);if(typeof e.loss==='number')text+=' · потери '+trn(e.loss);return text}
function eventList(events){const div=el('div');if(!events.length)div.append(note('Новых событий в этом ходе нет.'));for(const e of events)div.append(append(el('div','news'),el('strong','',eventText(e)),el('small','','Игровое событие')));return div}
const ns='http://www.w3.org/2000/svg';
function sv(tag,attrs={},text){const n=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));if(text!==undefined)n.textContent=text;return n}
function chart(rows,series,xLabel='period'){
 const wrap=el('div','chart-wrap');const styles=[['#70c8d1','none'],['#e6c27a','6 3'],['#b49bdd','2 3'],['#8bd5b2','10 3 2 3']];const legend=el('div','legend');
 const appearance=i=>{const [stroke,dash]=styles[i%styles.length];return {stroke,'stroke-width':2.5,'stroke-dasharray':dash}};
 series.forEach((s,i)=>{const item=el('span','legend-item');item.dataset.series=s[0];const sample=sv('svg',{viewBox:'0 0 30 12',width:30,height:12,'aria-hidden':'true'});sample.append(sv('line',{x1:1,x2:29,y1:6,y2:6,...appearance(i)}));item.append(sample,annotatedLabel(s[1]));legend.append(item)});wrap.append(legend);
 const valid=rows.filter(r=>series.every(s=>Number.isFinite(r[s[0]])));if(!valid.length){wrap.append(note('Нет рассчитанных наблюдений.'));return wrap}
 const vals=valid.flatMap(r=>series.map(s=>r[s[0]]));let lo=Math.min(...vals),hi=Math.max(...vals);const pad=Math.max((hi-lo)*.12,.1);lo-=pad;hi+=pad;
 const W=600,H=205,L=54,R=15,T=12,B=32;const X=i=>L+(W-L-R)*(valid.length===1?.5:i/(valid.length-1));const Y=v=>T+(H-T-B)*(hi-v)/(hi-lo);
 const svg=sv('svg',{viewBox:'0 0 600 205',class:'chart',role:'img','aria-label':series.map(s=>s[1]).join(', ')});
 for(let i=0;i<5;i++){const y=T+(H-T-B)*i/4;svg.append(sv('line',{x1:L,x2:W-R,y1:y,y2:y,class:'gridline'}),sv('text',{x:L-6,y:y+4,'text-anchor':'end'},fmt(hi-(hi-lo)*i/4,1)))}
 series.forEach((s,i)=>{const style=appearance(i);if(valid.length>1)svg.append(sv('polyline',{'data-series':s[0],points:valid.map((r,j)=>X(j)+','+Y(r[s[0]])).join(' '),fill:'none',...style}));svg.append(sv('circle',{'data-series':s[0],cx:X(valid.length-1),cy:Y(valid.at(-1)[s[0]]),r:3.5,fill:style.stroke}))});
 for(const i of new Set([0,Math.floor((valid.length-1)/2),valid.length-1]))svg.append(sv('text',{x:X(i),y:H-10,'text-anchor':i===0?'start':i===valid.length-1?'end':'middle'},String(valid[i][xLabel])));
 wrap.append(svg);return wrap
}
function showLobby(){current=null;$('auth').hidden=true;$('lobby').hidden=false;$('game').hidden=true;$('home-btn').hidden=true;loadList()}
async function loadList(){try{const {games}=await api('/api/games');const list=$('game-list');list.replaceChildren();if(!games.length)list.append(note('Пока нет кампаний. Создайте первую.'));for(const g of games){const info=append(el('div'),el('strong','',g.name),el('span','muted',roleNames[g.role]+' · '+({solo:'одиночная',cooperative:'совместная',competition:'турнир'}[g.mode]||'')+' · ход '+g.turn+'/49'+(g.ended?' · завершена':'')));const open=el('button','secondary','Открыть');open.addEventListener('click',()=>openGame(g.id));const del=el('button','secondary danger-btn','Удалить');del.addEventListener('click',async()=>{if(!confirm('Удалить эту кампанию?'))return;try{await api('/api/games/'+g.id,'DELETE');loadList()}catch(e){say(e.message)}});list.append(append(el('div','game-row'),info,append(el('div','game-row-actions'),open,...(g.can_delete===false?[]:[del]))))}}catch(e){say(e.message)}}
async function openGame(id){try{const d=await api('/api/games/'+id);display(d,'overview')}catch(e){say(e.message)}}
$('create-form').addEventListener('submit',async e=>{e.preventDefault();if(busy)return;busy=true;const button=e.target.querySelector('button');button.disabled=true;try{const role=new FormData(e.target).get('role');const d=await api('/api/games','POST',{role,name:$('game-name').value.trim(),...(persistent?{mode:new FormData(e.target).get('mode')}: {})});display(d,'overview')}catch(e){say(e.message)}finally{busy=false;button.disabled=false}});
$('home-btn').addEventListener('click',showLobby);
function display(d,nextTab=tab){current=d;tab=nextTab;$('lobby').hidden=true;$('game').hidden=false;$('home-btn').hidden=false;$('game-title').textContent=d.name;$('role-label').textContent=roleNames[d.role].toUpperCase();$('period-label').textContent=(d.ended?'Последний период: ':'Следующий игровой период: ')+d.period+' · '+(d.turn===0?'Старт 08.12.2026':'Результаты симуляции');$('turn-label').textContent='Ход '+d.turn+' / 49';$('turn-progress').value=d.turn;$('end-banner').hidden=!d.ended;$('end-banner').textContent=d.end_reason==='office_departure'?'Полномочия прекращены. Кампания доступна для просмотра.':'Кампания завершена. Итоговые показатели сохранены в журнале.';
 const s=d.state, kpis=[['Ключевая ставка',pct(s.rate),'ЦБ'],['Инфляция',pct(s.inflation),d.turn?'Игровая г/г':'Октябрь 2026'],['ВВП',pct(s.gdp_growth),'Темп роста, модель'],['USD / RUB',fmt(s.usd),'Рублей за $'],['Индекс акций',fmt(s.stock_index,1),'База 100'],['Ликвидный ФНБ',trn(s.fund),'Резерв']];
 $('kpis').replaceChildren(...kpis.map(([a,b,c])=>append(el('div','kpi'),annotatedLabel(a),el('strong','',b),el('small','',c))));
 renderMultiplayer(d);
 $('navigation').replaceChildren(...Object.entries(names).map(([k,v])=>{const b=el('button','nav-btn',v);b.dataset.section=k;if(k===tab)b.setAttribute('aria-current','page');b.addEventListener('click',()=>{tab=k;display(current,k)});return b}));
 render();
}
function render(){
 const d=current,s=d.state,l=d.latest,m=d.market;const root=$('section');root.replaceChildren(el('h2','',names[tab]));const g=grid();root.append(g);
 if(tab==='overview'){
  const p=panel('Динамика денежно-кредитной политики');p.append(chart(d.timeline,[['rate','Ключевая ставка'],['inflation','Инфляция']]));g.append(p);
  const a=panel('Экономический рост и занятость');a.append(chart(d.timeline,[['gdp_growth','ВВП'],['unemployment','Безработица']]));g.append(a);
  const k=panel('Финансовая устойчивость');k.append(metrics([['Капитал / RWA',pct(100*s.bank_capital/s.bank_rwa)],['Доходы населения (индекс)',fmt(s.real_income)],['Кредитный стресс',fmt(s.stress*100,1)+' / 100'],['Просрочки бюджета',trn(s.arrears)]]));g.append(k);
  const q=panel('Последний оперативный доклад');q.append(l?eventList(l.events):note('Кампания ещё не сделала первый ход. Факты на старте и допущения указаны в разделе «Источники».'));g.append(q);
  const b=el('button','primary','Перейти к решениям');b.addEventListener('click',()=>display(d,'decision'));if(!d.ended)g.append(append(panel('Ваш следующий ход',true),b));
 }else if(tab==='markets'){
  g.append(append(panel('Денежный рынок'),metrics([['RUONIA',pct(m.money.ruonia_pct)],['Спред к ставке',fmt(m.money.ruonia_spread_bp,1)+' б.п.'],['Ликвидность',trn(m.money.bank_liquidity_trn)],['РЕПО',trn(m.money.repo_outstanding_trn)],['Ставка РЕПО',pct(m.money.repo_rate_pct)]])));
  g.append(append(panel('Кривая доходностей ОФЗ (модель)'),chart(m.government.curve,[['yield_pct','Доходность, %']],'years')));
  g.append(append(panel('Акции и облигации · индексы база 100'),chart(d.timeline,[['stock_index','Акции'],['bond_index','ОФЗ'],['corp_index','Корпоративные']])));
  g.append(append(panel('Кредитные категории'),kv(m.corporate.grade_yields_pct,pct)));
  g.append(append(panel('Отраслевые индексы'),table(['Сектор','Индекс'],Object.entries(m.equity.sectors).map(([k,v])=>[sectors[k]||k,fmt(v)]))));
  g.append(append(panel('Валюта и нефть'),metrics([['USD/RUB',fmt(s.usd)],['CNY/RUB',fmt(s.cny)],['Нефть (модель)',fmt(s.oil)+' $/барр.']]),chart(d.timeline,[['usd','USD/RUB']])));
  if(l){g.append(append(panel('Дневные котировки последнего хода',true),chart(l.market.days,[['stock_index','Акции'],['government_index','ОФЗ'],['corporate_index','Корпоративные']],'date'),table(['Дата','RUONIA','ОФЗ 2г','ОФЗ 10л','USD/RUB','Акции'],l.market.days.map(r=>[r.date,pct(r.ruonia),pct(r.yield_2y),pct(r.yield_10y),fmt(r.usd),fmt(r.stock_index)]))));g.append(append(panel('Аукционы ОФЗ',true),table(['Срок','Предложение','Спрос','Принято','Доходность'],l.auction.books.map(b=>[b.tenor+' лет',trn(b.offer),trn(b.demand),trn(b.accepted),b.cutoff_yield===null?'—':pct(b.cutoff_yield)]))))}else g.append(append(panel('Торги и аукционы',true),note('Дневные котировки и итоги аукционов появятся после первого хода.')));
 }else if(tab==='firms'){
  g.append(append(panel('Корпоративные группы · синтетические балансы',true),table(['Отрасль','Рейтинг','Статус','Долг, трлн ₽','Cash','EBITDA/год','Капитал','Погашения 12м'],d.firms.map(f=>[f.name,f.rating,statusNames[f.status]||f.status,fmt(f.debt,3),fmt(f.cash,3),fmt(f.ebitda_annual,3),fmt(f.equity,3),fmt(f.maturity_next_12m,3)])),note('Не отчётность реальных эмитентов.')))
  if(l)g.append(append(panel('Движение денежных средств',true),table(['Отрасль','Опер. поток','Рефинансирование','К уплате проценты','К уплате долг','Просрочка'],l.corporate.map(r=>[r.firm,...['operating_cash','refinancing','interest_due','principal_due','unpaid'].map(k=>fmt(r[k],3))]))));
 }else if(tab==='banks'){
  g.append(append(panel('Банковская система'),metrics([['Капитал',trn(s.bank_capital)],['RWA',trn(s.bank_rwa)],['Достаточность',pct(100*s.bank_capital/s.bank_rwa)],['Кризис',s.systemic_crisis?'Да':'Нет'],['Накопленные кредитные потери',trn(s.cumulative_credit_loss)]])));
  g.append(append(panel('Банковские группы',true),table(['Группа','Состояние','Капитал','RWA','Капитал / RWA','Денежные средства'],d.banks.map(b=>[labels[b.name]||b.name,statusNames[b.status]||b.status,trn(b.equity),trn(b.rwa),pct(b.capital_ratio_pct),trn(b.cash)]))));
  if(l)g.append(append(panel('Последний отчёт о потерях и поддержке'),metrics([['Кредитные потери',trn(l.bank_loss)],['Межбанковские потери',trn(l.banking.interbank_loss)],['Докапитализация',trn(l.banking.recap_funded)],['Доступность кредита',pct(l.banking.credit_supply*100)]])));
 }else if(tab==='budget'){
  g.append(append(panel('Годовой план · '+d.period.slice(0,4)),metrics([['Доходы',trn(d.budget_plan.revenue)],['Расходы',trn(d.budget_plan.spending)],['Дефицит',trn(d.budget_plan.spending-d.budget_plan.revenue)],['Базовая цена нефти',fmt(d.budget_plan.cutoff,0)+' $']]),note(d.budget_plan.origin)));
  g.append(append(panel('Госдолг и резервы'),metrics([['Долг',trn(s.debt)],['ФНБ',trn(s.fund)],['Остаток казны',trn(s.cash)],['Погашение следующего месяца',trn(d.debt_due_next.principal)],['Проценты',trn(d.debt_due_next.coupon)],['Просроченный основной долг',trn(d.overdue_principal)]]),chart(d.timeline,[['debt','Долг'],['fund','ФНБ']])));
  g.append(append(panel('Календарь погашений (модель)',true),table(['Период от текущего хода','Основной долг'],d.debt_calendar.map(x=>[x.bucket+' год',trn(x.principal)]))));
  g.append(append(panel('Действующие игровые налоги'),metrics([['НДС',pct(s.tax_policy.vat)],['Прибыль',pct(s.tax_policy.cit)],['Изменение НДФЛ',fmt(s.tax_policy.pit_shift)+' п.п.'],['Нефтегазовый коэффициент',fmt(s.tax_policy.extraction_multiplier)],['Доп. индексация пенсий',pct(s.tax_policy.pension_extra*100)]]),note(s.pending_reform?'Ожидает вступления в силу: ход '+s.pending_reform.effective_turn:'Отложенных реформ нет.')));
  if(l){const f=l.fiscal;g.append(append(panel('Доходы за последний ход'),kv(f.flows.revenue_parts)),append(panel('Расходы за последний ход'),kv({...f.flows.expense_parts,recap_actual:f.recap_actual})),append(panel('Финансирование',true),metrics([['Дефицит',trn(l.deficit)],['Валовые заимствования',trn(f.gross_issuance)],['Погашено',trn(f.principal_paid)],['Изъятие ФНБ',trn(f.fund_withdrawal)],['Пополнение ФНБ',trn(f.fund_deposit)],['Просрочка',trn(l.arrears)]])),append(panel('Регионы',true),table(['Группа','Доходы','Расходы','Долг','Просрочки'],f.local.regions.map(r=>[labels[r.name]||r.name,...['revenue','spending','debt','arrears'].map(k=>trn(r[k]))]))),append(panel('Социальный фонд'),metrics([['Доходы',trn(f.local.sfr.revenue)],['Расходы',trn(f.local.sfr.spending)],['Резерв',trn(f.local.sfr.reserve)],['Просрочки',trn(f.local.sfr.arrears)]])))}else g.append(append(panel('Регионы и СФР',true),note('Расчёт исполнения бюджета появится после первого хода.')));
 }else if(tab==='external'){
  const e=s.external;g.append(append(panel('Стратегическая и дипломатическая ситуация'),metrics([['Фаза',e.phase==='active'?'Конфликт':statusNames[e.phase]],['Переговорный прогресс',pct(e.progress*100)],['Военная напряжённость',pct(s.war*100)],['Экспортная мощность',pct(e.export_capacity*100)]]),note('Сценарные события, не сведения о будущих реальных событиях.')));
  g.append(append(panel('Санкционные каналы (игровые индексы)'),metrics([['Энергетика',pct(e.energy*100)],['Финансы',pct(e.finance*100)],['Технологии',pct(e.technology*100)],['Платёжные препятствия',pct(e.payment_friction*100)]])));
  if(l){const t=l.external.trade;g.append(append(panel('Платёжный баланс · модель',true),metrics([['Экспорт',usd(t.exports)],['Импорт',usd(t.imports)],['Торговый баланс',usd(t.goods_balance)],['Текущий счёт (прокси)',usd(t.current_account_proxy)],['Фактические экспортные поступления',usd(t.cash_exports)],['Дебиторская задолженность',usd(t.receivables)]])),append(panel('Торговые партнёры · условные доли',true),table(['Регион','Экспорт','Импорт'],Object.entries(t.partners_assumed).map(([k,v])=>[labels[k]||k,usd(v.exports),usd(v.imports)]))))}else g.append(append(panel('Внешняя торговля',true),note('Первый месячный расчёт ещё не выполнен.')));
 }else if(tab==='politics'){
  const i=s.institutions;g.append(append(panel('Политический капитал игровых должностей'),metrics([['ЦБ',fmt(s.political_cb,1)+' / 100'],['Минфин',fmt(s.political_fin,1)+' / 100'],['Предупреждения ЦБ',i.cb_warning_months],['Предупреждения Минфина',i.fin_warning_months]]),note('Условные ресурсы игрока, не оценки реальных должностных лиц.')));
  g.append(append(panel('Давление групп интересов'),metrics([['Население',pct(i.household_pressure*100)],['Бизнес',pct(i.business_pressure*100)],['Регионы',pct(i.regional_pressure*100)],['Расходы силового блока',pct(i.security_spending_pressure*100)]])));
  if(l){const p=l.politics;g.append(append(panel('Совет директоров'),metrics([['Предложение',pct(p.board.proposal)],['За',p.board.for],['Против',p.board.against],['Итог',p.board.approved?'Принято':'Отклонено']])),append(panel('Согласование инициатив'),p.fiscal_bill.required?table(['Этап','Решение'],p.fiscal_bill.stages.map(x=>[labels[x.stage]||x.stage,x.passed?'Согласовано':'Отклонено'])):note('Согласование не требовалось.')))}
 }else if(tab==='news'){
  g.append(append(panel('Оперативная лента',true),eventList(l?l.events:[])));
  const p=panel('Доклад экономического блока',true);
  if(l)p.append(metrics([['Инфляция',pct(s.inflation)],['Темп ВВП',pct(s.gdp_growth)],['Дефицит',trn(l.deficit)],['Потери банков',trn(l.bank_loss)]]),note('Ставка '+pct(s.rate)+'; бюджетная инициатива '+(l.politics.fiscal_bill.approved?'согласована или не требовалась':'отклонена')+'. Фаза внешнего конфликта: '+(statusNames[s.external.phase]||'конфликт')+'.'));else p.append(note('До первого хода доступны только стартовые показатели.'));g.append(p);
 }else if(tab==='decision'){g.append(decisionPanel(d))}
 else if(tab==='journal'){
  const p=panel('История принятых решений',true);if(!d.journal.length)p.append(note('Журнал пока пуст.'));for(const h of [...d.journal].reverse()){const det=el('details');det.append(el('summary','','Ход '+h.turn+' · '+h.period+' · дефицит '+trn(h.deficit)),el('h4','','ЦБ'),decisionTable(h.decisions.cb,'cb'),el('h4','','Минфин'),decisionTable(h.decisions.fin,'fin'),eventList(h.events));p.append(det)}g.append(p)
 }else if(tab==='sources'){
  const p=panel('Происхождение данных',true);p.append(note('Стартовые наблюдения имеют разные даты. Все последующие значения — результат модели, а не реальные котировки или прогноз. Рыночные индексы синтетические. Бюджетные планы не равны исполнению.'));
  if(Object.keys(d.observed).length){const t=el('div');for(const [k,v] of Object.entries(d.observed)){const row=el('div','news');row.append(el('strong','',k+' · '+fmt(v.value,4)+' · '+v.date));if(typeof v.source==='string'&&v.source.startsWith('https://')){const a=el('a','','Источник');a.href=v.source;a.rel='noopener noreferrer';a.target='_blank';row.append(a)}t.append(row)}p.append(t)}else p.append(note('Стартовые данные доступны в новой кампании; текущие показатели рассчитаны ядром.'));
  p.append(note('Версия ядра '+d.engine_version+' · веб-интерфейс '+d.web_version+'. Сохранения связаны с вашим аккаунтом.'));g.append(p);
 }
}
const fields={
 cb:[['rate','Ключевая ставка, %',1,35,.25,'Предложение Совету директоров'],['liquidity','Дополнительное РЕПО, трлн ₽',0,2,.05,'Объём заявки на временную ликвидность'],['prudential','Макропруденциальная политика',-1,1,.1,'−1 смягчение, +1 ужесточение']],
 fin:[['spending_adjustment','Расходы на экономику, трлн ₽',-.4,.4,.01,'Изменение расходов за месяц'],['vat_delta','НДС, изменение п.п.',-3,3,.25,'Реформа с задержкой'],['cit_delta','Налог на прибыль, изменение п.п.',-3,3,.25,'Реформа с задержкой'],['pit_delta','НДФЛ, изменение п.п.',-2,2,.25,'Реформа с задержкой'],['extraction_delta','Нефтегазовый коэффициент',-.2,.2,.01,'Изменение множителя'],['pension_delta','Доп. индексация пенсий (доля)',-.03,.05,.01,'0,01 = 1%'],['fund_draw','Доп. изъятие ФНБ, трлн ₽',0,.5,.01,'Ограничено ликвидным резервом'],['long_share','Доля длинных заимствований',0,1,.05,'0–1'],['recap_budget','Докапитализация, трлн ₽',0,1,.05,'Только при наличии финансирования'],['region_transfer','Трансферты регионам, трлн ₽',-.15,.15,.01,'Изменение за месяц'],['defense_delta','Оборонные расходы, трлн ₽',-.1,.1,.01,'Изменение за месяц'],['social_delta','Социальные расходы, трлн ₽',-.1,.1,.01,'Изменение за месяц']]
};
function decisionTable(values,role){const map=new Map(fields[role].map(x=>[x[0],x[1]]));return table(['Параметр','Значение'],Object.entries(values).map(([k,v])=>[map.get(k)||k,fmt(v,3)]))}
function decisionPanel(d){
 const p=panel(roleNames[d.role]+' · решение на '+d.period,true);if(d.ended||d.waiting_for_partner||d.submitted){p.append(note(d.ended?'Кампания завершена. Новые решения недоступны.':d.waiting_for_partner?'Ожидается второй игрок.':'Решение принято. Ожидается партнёр. Обновите состояние.'));return p}
 p.append(note(d.role==='cb'?'Ставка требует голосования Совета директоров. Вторым ведомством управляет модель.':'Бюджетные и налоговые инициативы могут быть отклонены. Налоговые реформы действуют с задержкой. Вторым ведомством управляет модель.'));
 const form=el('form');form.id='decision-form';const fg=el('div','form-grid');
 for(const [key,label,min,max,step,hint] of fields[d.role]){const input=el('input');input.type='number';input.name=key;input.required=true;input.min=min;input.max=max;input.step='any';input.value=key==='rate'?String(d.state.rate):key==='long_share'?'0.5':'0';input.id='field-'+key;const group=el('div','decision-field');const header=el('div','decision-label');const lab=el('label','',label);lab.htmlFor=input.id;const help=helpButton(label,decisionHelp[key]);header.append(lab);if(help)header.append(help);group.append(header,input,el('span','field-hint',hint+' ('+min+'…'+max+')'));fg.append(group)}
 const button=el('button','primary','Принять решение и завершить ход');button.type='submit';form.append(fg,append(el('div','decision-action'),button,el('span','note','Решение необратимо в этой кампании.')));
 form.addEventListener('submit',async e=>{e.preventDefault();if(busy)return;busy=true;button.disabled=true;try{const values=Object.fromEntries([...new FormData(form)].map(([k,v])=>[k,Number(v)]));const next=await api('/api/games/'+d.id+'/decision','POST',{turn:d.turn,values});display(next,'overview');say(next.submitted?'Решение принято. Ожидается партнёр.':'Ход '+next.turn+' завершён.')}catch(err){say(err.message)}finally{busy=false;button.disabled=false}});
 p.append(form);return p
}
function showAuth(){current=null;$('auth').hidden=false;$('lobby').hidden=true;$('game').hidden=true;$('home-btn').hidden=true;$('logout-btn').hidden=true;$('account-label').textContent=''}
async function authenticated(u){$('account-label').textContent=u.login;$('logout-btn').hidden=false;showLobby();if(inviteCode){$('join-form').elements.invite.value=inviteCode;say('Вставлено приглашение. Нажмите «Присоединиться».');inviteCode=null}}
async function boot(){if(!persistent){showLobby();return}try{await authenticated(await api('/api/me'))}catch{showAuth()}}
$('auth-form').addEventListener('submit',async e=>{e.preventDefault();if(busy)return;busy=true;try{const data=Object.fromEntries(new FormData(e.target));const u=await api('/api/'+(e.submitter?.value||'login'),'POST',data);e.target.reset();await authenticated(u)}catch(err){say(err.message)}finally{busy=false}});
$('logout-btn').addEventListener('click',async()=>{try{await api('/api/logout','POST');showAuth()}catch(e){say(e.message)}});
$('join-form').addEventListener('submit',async e=>{e.preventDefault();if(busy)return;busy=true;try{const d=await api('/api/join','POST',{invite:e.target.elements.invite.value.trim()});e.target.reset();display(d,'overview')}catch(err){say(err.message)}finally{busy=false}});
function inviteLink(p,raw){const link=new URL(location.pathname,location.origin);link.hash='invite='+raw;const input=el('input');input.readOnly=true;input.value=link.href;input.setAttribute('aria-label','Ссылка приглашения');p.append(note('Скопируйте ссылку. Новый код отменяет предыдущий.'),input);const b=el('button','secondary','Копировать');b.addEventListener('click',async()=>{try{await navigator.clipboard.writeText(input.value);say('Ссылка скопирована')}catch{input.select();say('Выделите и скопируйте ссылку вручную')}});p.append(b)}
function renderMultiplayer(d){const p=$('multiplayer');p.replaceChildren();p.hidden=!d.mode||d.mode==='solo';if(p.hidden)return;p.append(el('strong','',d.mode==='competition'?'Турнир · независимые кампании':'Совместная кампания'));if(d.waiting_for_partner)p.append(note('Ожидается второй участник.'));if(d.submitted)p.append(note('Ваше решение принято, ожидается решение партнёра.'));if(d.invite)inviteLink(p,d.invite);const refresh=el('button','secondary','Обновить состояние');refresh.addEventListener('click',async()=>{try{display(await api('/api/games/'+d.id),tab)}catch(e){say(e.message)}});p.append(refresh);if(d.waiting_for_partner||d.mode==='competition'){const b=el('button','secondary','Новое приглашение');b.addEventListener('click',async()=>{try{const r=await api('/api/games/'+d.id+'/invite','POST');display({...d,invite:r.invite},tab)}catch(e){say(e.message)}});p.append(b)}if(d.mode==='competition'&&d.ended){const b=el('button','secondary','Результаты турнира');b.addEventListener('click',async()=>{try{const r=await api('/api/games/'+d.id+'/results');p.append(table(['Игрок','Ходы','Завершил','Баллы'],r.results.map(x=>[x.login,x.turn,x.completed?'Да':'Нет',fmt(x.score)])))}catch(e){say(e.message)}});p.append(b)}}
boot();
