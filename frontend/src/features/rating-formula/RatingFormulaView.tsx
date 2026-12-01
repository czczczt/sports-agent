import type { RatingNorm } from '@/shared/api';
import { parseRatingSport, paths, TRIATHLON_CLASSES, TRIATHLON_STARTS } from '@/shared/config';
import { decimal, fixed1, integer } from '@/shared/lib';
import { AsyncView, EmptyState } from '@/shared/ui';
import { Link, useSearchParams } from 'react-router-dom';
import layout from './RatingFormulaView.module.css';
import { useRatingFormula } from './useRatingFormula';

const sportTabs = [
  ['all', 'Все виды'],
  ['run', 'Бег'],
  ['ski', 'Лыжи и биатлон'],
  ['triathlon', 'Триатлон'],
  ['trail', 'Трейл'],
] as const;

const DISTANCE_TITLES: Record<string, string> = {
  '24h': '24 часа',
  half_marathon: 'Полумарафон',
  marathon: 'Марафон',
  '1mile': '1 миля',
  '100km': '100 км',
};

const distanceTitle = (cls: string) => DISTANCE_TITLES[cls] ?? cls.replace(/m/g, ' м');
const normValue = (n: RatingNorm) => fixed1(n.unit === 's' ? n.value : Math.round(n.value));

export function RatingFormulaView(): React.JSX.Element {
  const [params, setParams] = useSearchParams();
  const activeTab = parseRatingSport(params.get('sport')) ?? 'all';
  const setActiveTab = (value: (typeof sportTabs)[number][0]) =>
    setParams(value === 'all' ? {} : { sport: value }, { replace: true, preventScrollReset: true });
  const query = useRatingFormula();
  const data = query.data;

  return (
    <div className={[layout.formulaPage, layout.formulaPageSimple].join(' ')}>
      <header className={layout.formulaSimpleHeader}>
        <Link to={paths.rating} className={layout.formulaSimpleBack}>
          ← Рейтинг
        </Link>
        <h1>Как посчитано</h1>
        <p>Формулы рейтинга по видам спорта и легенда обозначений.</p>
        <nav className={layout.formulaSportsNav} aria-label="Фильтр по видам спорта">
          {sportTabs.map(([value, label]) => (
            <button
              type="button"
              key={value}
              className={layout.formulaSportBtn}
              aria-pressed={activeTab === value}
              onClick={() => setActiveTab(value)}
            >
              {label}
            </button>
          ))}
        </nav>
      </header>
      {/* Сетка формул по видам спорта */}
      <div className={layout.formulaSportsGrid}>
        {/* 1. БЕГ */}
        {(activeTab === 'all' || activeTab === 'run') && (
          <section className={layout.formulaSimpleCard} aria-labelledby="formula-run-title">
            <span className={layout.formulaBadge}>Бег</span>
            <h2 id="formula-run-title">Беговой рейтинг</h2>

            <div className={layout.formulaExpression}>баллы = (норматив / время) × 1000</div>

            <div className={layout.formulaSimpleNote}>
              <p>
                Для стандартных дистанций время берётся в секундах. В приоритете чип-время (
                <strong>chip time</strong>), при его отсутствии — выстрел (<strong>gun time</strong>).
              </p>
              <p>
                Для суточного бега (24 часа) применяется формула:{' '}
                <strong>пройденные км ÷ норматив в км × 1000</strong>.
              </p>
            </div>
          </section>
        )}

        {/* 2. ЛЫЖИ И БИАТЛОН */}
        {(activeTab === 'all' || activeTab === 'ski') && (
          <section className={layout.formulaSimpleCard} aria-labelledby="formula-ski-title">
            <span className={layout.formulaBadge}>Лыжи и биатлон</span>
            <h2 id="formula-ski-title">Лыжный рейтинг и биатлон</h2>

            <div className={layout.formulaExpression}>гонка = 100 × (N − место + 1) / N</div>
            <div className={layout.formulaExpression}>сезон = Σ баллы_гонок + очки_RL ÷ 7</div>

            <div className={layout.formulaSimpleNote}>
              <p>Биатлон входит в лыжный рейтинг и рассчитывается по той же формуле места.</p>
              <p>
                <strong>N</strong> — число финишёров того же пола на дистанции; <strong>место</strong> — среди
                того же пола.
              </p>
              <p>
                Марафоны серии Russialoppet по формуле места не считаются, а приносят{' '}
                <strong>очки RL ÷ 7</strong> (чтобы результат марафона не удваивался).
              </p>
            </div>
          </section>
        )}

        {/* 3. ТРИАТЛОН */}
        {(activeTab === 'all' || activeTab === 'triathlon') && (
          <section className={layout.formulaSimpleCard} aria-labelledby="formula-triathlon-title">
            <span className={layout.formulaBadge}>Триатлон</span>
            <h2 id="formula-triathlon-title">Триатлон</h2>

            <div className={layout.formulaExpression}>
              баллы = max(0, (Rmax × (1 − (Tа − Tл) / Tл) + Bmed) × K)
            </div>
            <div className={layout.formulaExpression}>Bmed = 2 × max(0, Tмед − Tа), в минутах</div>

            <div className={layout.formulaSimpleNote}>
              <p>
                <strong>Tа</strong> — время спортсмена, <strong>Tл</strong> — лучшее время группы,{' '}
                <strong>Tмед</strong> — медиана группы. Медленнее медианы Bmed = 0, отрицательный итог
                округляется до 0.
              </p>
              <p>
                <strong>Группа</strong> = возрастная группа + пол внутри гонки; если возрастных групп нет —
                пол. Лидер и медиана считаются по всем строкам протокола, включая обезличенные.
              </p>
              <p>
                <strong>Bgr</strong> и <strong>Kdist</strong> из TriStats не применяются и равны 1. Правило
                «стартовал в PRO — исключён» не действует.
              </p>
              <p>
                <strong>Классы дистанций (Rmax):</strong>
              </p>
              <table className={layout.formulaRmaxTable}>
                <thead>
                  <tr>
                    <th scope="col">Класс</th>
                    <th scope="col">Дистанция</th>
                    <th scope="col">Rmax</th>
                  </tr>
                </thead>
                <tbody>
                  {TRIATHLON_CLASSES.filter((c) => c.value !== 'indoor').map((c) => (
                    <tr key={c.value}>
                      <td>{c.value === 'supersprint' ? 'supersprint / indoor' : c.value}</td>
                      <td>
                        {c.value === 'supersprint'
                          ? 'Суперспринт / Индор'
                          : `${c.label}${c.distance ? ` (${c.distance})` : ''}`}
                      </td>
                      <td>{integer(c.rmax)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>

              <p>
                <strong>Коэффициент статуса старта (K):</strong>
              </p>
              <table className={layout.formulaRmaxTable}>
                <thead>
                  <tr>
                    <th scope="col">Статус</th>
                    <th scope="col">Значение</th>
                    <th scope="col">K</th>
                  </tr>
                </thead>
                <tbody>
                  {TRIATHLON_STARTS.map((st) => (
                    <tr key={st.value}>
                      <td>{st.value}</td>
                      <td>{st.label}</td>
                      <td>{decimal(st.k)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>

              <p>
                <strong>Эстафеты:</strong> лидер и медиана считаются среди команд того же типа (мужская,
                женская, смешанная). Участник получает <strong>баллы команды × этапы / 3</strong>.
              </p>
            </div>
          </section>
        )}

        {/* 4. ТРЕЙЛ */}
        {(activeTab === 'all' || activeTab === 'trail') && (
          <section className={layout.formulaSimpleCard} aria-labelledby="formula-trail-title">
            <span className={layout.formulaBadge}>Трейл</span>
            <h2 id="formula-trail-title">Трейлраннинг</h2>

            <div className={layout.formulaExpression}>
              баллы = max(0, 10 × (км + D+ / 100) × (1 − (T − Tл) / Tл) + Bmed)
            </div>

            <div className={layout.formulaSimpleNote}>
              <p>
                Базовый максимум очков трейла пропорционален длине и набору:{' '}
                <strong>Rmax = 10 × (км + D+ / 100)</strong>, коэффициент K = 1.
              </p>
              <p>
                <strong>Bmed</strong> и группа считаются так же, как в триатлоне: Bmed = 2 × max(0, Tмед − Tа)
                в минутах, группа = возраст + пол (если возрастных групп нет — пол), лидер и медиана — по всем
                строкам протокола. Отрицательный итог округляется до 0.
              </p>
              <p>
                <strong>D+</strong> — суммарный набор высоты в метрах. Без подтверждённого набора высоты старт
                является <strong>незачётным</strong>.
              </p>
              <p>Очки TopList (при наличии на toplist.run) сохраняются справочно и в рейтинг не идут.</p>
            </div>
          </section>
        )}
      </div>

      {/* Карточка Легенды */}
      <section
        className={[layout.formulaSimpleCard, layout.formulaLegendCard].join(' ')}
        aria-labelledby="legend-title"
      >
        <div className={layout.formulaSimpleCardHeading}>
          <span>Справочник</span>
          <h2 id="legend-title">Легенда обозначений</h2>
          <p>Параметры и константы формул.</p>
        </div>

        <div className={layout.formulaLegendGrid}>
          {(activeTab === 'all' ||
            activeTab === 'run' ||
            activeTab === 'triathlon' ||
            activeTab === 'trail') && (
            <div className={layout.formulaLegendItem}>
              <span className={layout.formulaLegendSymbol}>T</span>
              <span className={layout.formulaLegendDesc}>Время финиша спортсмена (в секундах).</span>
            </div>
          )}
          {(activeTab === 'all' || activeTab === 'triathlon' || activeTab === 'trail') && (
            <div className={layout.formulaLegendItem}>
              <span className={layout.formulaLegendSymbol}>Tл</span>
              <span className={layout.formulaLegendDesc}>
                Время лидера группы (пол + возрастная категория; либо только пол). Считается по всем
                финишёрам.
              </span>
            </div>
          )}
          {(activeTab === 'all' || activeTab === 'triathlon' || activeTab === 'trail') && (
            <div className={layout.formulaLegendItem}>
              <span className={layout.formulaLegendSymbol}>Tмед</span>
              <span className={layout.formulaLegendDesc}>
                Медианное время группы (считается по всем строкам протокола, включая сторонних участников).
              </span>
            </div>
          )}
          {(activeTab === 'all' || activeTab === 'triathlon' || activeTab === 'trail') && (
            <div className={layout.formulaLegendItem}>
              <span className={layout.formulaLegendSymbol}>Bmed</span>
              <span className={layout.formulaLegendDesc}>
                Бонус за обгон медианы: <strong>2 × max(0, Tмед − T)</strong> в минутах. Для финишировавших
                позже медианы Bmed = 0.
              </span>
            </div>
          )}
          {(activeTab === 'all' || activeTab === 'triathlon') && (
            <div className={layout.formulaLegendItem}>
              <span className={layout.formulaLegendSymbol}>K</span>
              <span className={layout.formulaLegendDesc}>
                Коэффициент статуса гонки: <strong>1.0</strong> (обычный старт), <strong>1.10</strong>{' '}
                (чемпионат мира / worlds), <strong>1.15</strong> (Kona).
              </span>
            </div>
          )}
          {(activeTab === 'all' || activeTab === 'triathlon' || activeTab === 'trail') && (
            <div className={layout.formulaLegendItem}>
              <span className={layout.formulaLegendSymbol}>Rmax</span>
              <span className={layout.formulaLegendDesc}>
                Максимум баллов класса дистанции (для триатлона — фиксированный класс; для трейла — 10 × (км +
                D+/100)).
              </span>
            </div>
          )}
          {(activeTab === 'all' || activeTab === 'trail') && (
            <div className={layout.formulaLegendItem}>
              <span className={layout.formulaLegendSymbol}>D+</span>
              <span className={layout.formulaLegendDesc}>
                Суммарный вертикальный набор высоты (в метрах). Обязателен для зачёта трейла.
              </span>
            </div>
          )}
          {(activeTab === 'all' || activeTab === 'ski') && (
            <div className={layout.formulaLegendItem}>
              <span className={layout.formulaLegendSymbol}>N</span>
              <span className={layout.formulaLegendDesc}>
                Общее число финишёров того же пола на данной дистанции гонки.
              </span>
            </div>
          )}
        </div>
      </section>

      {(activeTab === 'all' || activeTab === 'run') && (
        <section
          className={[layout.formulaSimpleCard, layout.formulaSimpleNorms].join(' ')}
          aria-labelledby="norms-title"
        >
          <div className={layout.formulaSimpleCardHeading}>
            <span>Таблица</span>
            <h2 id="norms-title">Нормативы бега</h2>
            <p>{data?.year ?? 2026} год · бег</p>
          </div>

          <AsyncView query={query}>
            {(data) =>
              data.norms.length === 0 ? (
                <EmptyState title="Нормативов пока нет" />
              ) : (
                <div className={layout.formulaSimpleTableWrap}>
                  <table className={layout.formulaSimpleTable}>
                    <thead>
                      <tr>
                        <th scope="col">Дистанция</th>
                        <th scope="col">Мужчины</th>
                        <th scope="col">Женщины</th>
                        <th scope="col">Единица</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.norms
                        .filter((n) => n.gender === 'M')
                        .map((m) => {
                          const f = data.norms.find(
                            (n) => n.gender === 'F' && n.distance_class === m.distance_class,
                          );
                          return (
                            <tr key={m.distance_class}>
                              <th scope="row">{distanceTitle(m.distance_class)}</th>
                              <td>{normValue(m)}</td>
                              <td>{f ? normValue(f) : '—'}</td>
                              <td>{m.unit === 'km' ? 'км' : 'с'}</td>
                            </tr>
                          );
                        })}
                    </tbody>
                  </table>
                </div>
              )
            }
          </AsyncView>
          <p className={layout.formulaSimpleTableNote}>
            Норматив выбирается по дистанции и полу спортсмена. В рейтинг попадают только зачётные финиши.
          </p>
        </section>
      )}
    </div>
  );
}
