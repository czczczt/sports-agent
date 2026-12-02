import type { AthleteResultItem, SplitItem } from '@/shared/api';
import { TRIATHLON_SPLITS } from '@/shared/config';
import {
  describeBreakdown,
  describeSteps,
  disciplineColor,
  formatGroup,
  hms,
  type StepsView,
} from '@/shared/lib';
import { SplitsList } from '@/shared/ui';
import { useState } from 'react';
import styles from './BreakdownPanel.module.css';

function Steps({ view }: { view: StepsView }) {
  return (
    <>
      <h4 className={styles.heading}>{view.heading}</h4>
      <ol className={styles.steps}>
        {view.steps.map((s, i) => (
          <li key={s.title} className={styles.step} data-tone={s.tone}>
            <span className={styles.badge} aria-hidden="true">
              {i + 1}
            </span>
            <span className={styles.stepTitle}>{s.title}</span>
            <span className={['num', styles.stepValue].join(' ')}>{s.value}</span>
            <span className={styles.stepText}>{s.text}</span>
          </li>
        ))}
      </ol>
      {view.meter && <Meter meter={view.meter} />}
      {view.notes.length > 0 && (
        <p className={['small muted num', styles.notes].join(' ')}>
          Дополнительные коэффициенты: {view.notes.join(', ')}
        </p>
      )}
    </>
  );
}

function Meter({ meter }: { meter: NonNullable<StepsView['meter']> }) {
  const pct = (v: number) => Math.max(0, Math.min(100, (v / meter.max) * 100));
  const green = pct(meter.points - meter.bonus);
  const amber = Math.min(pct(meter.bonus), 100 - green);
  return (
    <div className={styles.meterBox}>
      <div
        className={styles.meter}
        role="meter"
        aria-label="Баллы от максимума"
        aria-valuemin={0}
        aria-valuemax={meter.max}
        aria-valuenow={meter.points}
        aria-valuetext={meter.caption}
      >
        <span className={styles.meterGreen} style={{ width: `${green}%` }} />
        {amber >= 0.5 && <span className={styles.meterAmber} style={{ width: `${amber}%` }} />}
      </div>
      <p className={['small muted num', styles.meterCaption].join(' ')}>{meter.caption}</p>
    </div>
  );
}

function GroupTrack({
  group,
  label,
  size,
}: {
  group: NonNullable<StepsView['group']>;
  label: string | null;
  size: number | null;
}) {
  const { leader, median, athlete } = group;
  const times = [leader, median, athlete];
  const lo = Math.min(...times);
  const hi = Math.max(...times);
  const at = (t: number) => (hi === lo ? 50 : 8 + (84 * (t - lo)) / (hi - lo));
  const title = [label ? `Группа ${label}` : 'Группа', size ? `${size} человек` : null]
    .filter(Boolean)
    .join(', ');
  return (
    <section className={styles.panel} aria-label={title}>
      <h4 className={styles.panelTitle}>{title}</h4>
      <div className={styles.track}>
        <span className={styles.rail} />
        <span className={styles.mark} style={{ left: `${at(leader)}%` }}>
          <span className={styles.markDot} />
          <span className={styles.markLabel} data-row="below">
            лидер <b className="num">{hms(leader)}</b>
          </span>
        </span>
        <span className={styles.mark} style={{ left: `${at(median)}%` }}>
          <span className={styles.markDot} />
          <span className={styles.markLabel} data-row="above">
            медиана <b className="num">{hms(median)}</b>
          </span>
        </span>
        <span className={styles.mark} style={{ left: `${at(athlete)}%` }}>
          <span className={[styles.markDot, styles.me].join(' ')} />
          <span className={styles.markLabel} data-row="below">
            вы <b className="num">{hms(athlete)}</b>
          </span>
        </span>
      </div>
    </section>
  );
}

function Stages({ splits }: { splits: SplitItem[] }) {
  const items = TRIATHLON_SPLITS.map((s) => ({
    ...s,
    time: splits.find((x) => x.code === s.code)?.time_s ?? 0,
  })).filter((s) => s.time > 0);
  const total = items.reduce((sum, s) => sum + s.time, 0);
  if (!total) return null;
  return (
    <section className={styles.panel} aria-label="Этапы">
      <h4 className={styles.panelTitle}>Этапы</h4>
      <div className={styles.stageBar} aria-hidden="true">
        {items.map((s) => (
          <span
            key={s.code}
            style={{ flexGrow: s.time, background: disciplineColor(s.code) }}
            className={styles.stageSeg}
          />
        ))}
      </div>
      <ul className={styles.legend}>
        {items.map((s) => (
          <li key={s.code}>
            <span
              className={styles.dotSm}
              style={{ background: disciplineColor(s.code) }}
              aria-hidden="true"
            />
            {s.label} <span className="num strong">{hms(s.time)}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function BreakdownPanel({ result }: { result: AthleteResultItem }): React.JSX.Element | null {
  const [formulaOpen, setFormulaOpen] = useState(false);
  const breakdown = result.rating_points != null ? result.rating_breakdown : null;
  const splits = result.splits?.length ? result.splits : null;
  if (!breakdown && !splits) return null;
  const sport = breakdown?.sport ?? result.sport;
  const steps = breakdown ? describeSteps(result.sport, breakdown, result.rating_points) : null;
  const view = breakdown ? describeBreakdown(result.sport, breakdown) : null;
  const showStages = sport === 'triathlon' && splits;

  return (
    <div className={styles.body}>
      {steps ? (
        <Steps view={steps} />
      ) : (
        view &&
        view.params.length > 0 && (
          <dl className={styles.params}>
            {view.params.map((p) => (
              <div key={p.label}>
                <dt>{p.label}</dt>
                <dd className="num">{p.value}</dd>
              </div>
            ))}
          </dl>
        )
      )}
      {(steps?.group || showStages) && (
        <div className={styles.panels}>
          {steps?.group && breakdown && (
            <GroupTrack
              group={steps.group}
              label={breakdown.group ? formatGroup(breakdown.group) : null}
              size={breakdown.group_size ?? null}
            />
          )}
          {showStages && <Stages splits={splits} />}
        </div>
      )}
      {splits && !showStages && <SplitsList splits={splits} />}
      {view?.formula && (
        <div>
          <button
            type="button"
            className={styles.formulaToggle}
            aria-expanded={formulaOpen}
            onClick={() => setFormulaOpen((v) => !v)}
          >
            {formulaOpen ? 'Скрыть формулу' : 'Показать формулу'}
          </button>
          {formulaOpen && <code className={['num', styles.formula].join(' ')}>{view.formula}</code>}
        </div>
      )}
    </div>
  );
}
