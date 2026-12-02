import type { RatingBreakdown } from '@/shared/api';
import { TEAM_TYPES } from '@/shared/config';
import { decimal, fixed1, formatGroup, hms, integer, minutesSeconds } from './format';

export interface BreakdownView {
  formula: string | null;
  params: { label: string; value: string }[];
}

const TIME_KINDS: Record<string, string> = { chip: 'чип', gun: 'пистолет' };
const RL_FORMULA = /^([\d.]+) \/ 7$/;

function pushIf(params: BreakdownView['params'], label: string, value: string | null) {
  if (value != null) params.push({ label, value });
}

function timeOf(v?: number | null): string | null {
  return v ? hms(v) : null;
}

function groupOf(b: RatingBreakdown): string | null {
  if (!b.group) return null;
  const group = formatGroup(b.group);
  return b.group_size ? `${group}, ${b.group_size} чел.` : group;
}

function normOf(b: RatingBreakdown): string | null {
  if (b.norm_value == null) return null;
  const value = b.norm_unit === 's' ? hms(b.norm_value) : `${decimal(b.norm_value)} км`;
  return b.norm_year ? `${value} (${b.norm_year})` : value;
}

function runView(b: RatingBreakdown): BreakdownView {
  const params: BreakdownView['params'] = [];
  pushIf(params, 'Норматив', normOf(b));
  const time = timeOf(b.time_s);
  pushIf(params, 'Время', time && b.time_kind ? `${time} (${TIME_KINDS[b.time_kind] ?? b.time_kind})` : time);
  return { formula: 'норматив / время × 1000', params };
}

function skiView(b: RatingBreakdown): BreakdownView {
  const rl = b.place == null ? RL_FORMULA.exec(b.formula ?? '') : null;
  if (rl) return { formula: `Очки Russialoppet ${decimal(Number(rl[1]))} ÷ 7`, params: [] };
  const params: BreakdownView['params'] = [];
  pushIf(params, 'Место', b.place != null ? String(b.place) : null);
  pushIf(params, 'N финишёров', b.finishers_count != null ? String(b.finishers_count) : null);
  return { formula: '100 × (N − место + 1) / N', params };
}

function relativeParams(b: RatingBreakdown, params: BreakdownView['params']) {
  pushIf(params, 'Rmax', b.r_max != null ? decimal(b.r_max) : null);
  pushIf(params, 'Tа', timeOf(b.time_s));
  pushIf(params, 'Tл', timeOf(b.leader_time_s));
  pushIf(params, 'Tмед', timeOf(b.median_time_s));
  pushIf(params, 'Bmed', b.b_med != null ? decimal(b.b_med) : null);
}

function relayParams(b: RatingBreakdown, params: BreakdownView['params']) {
  pushIf(params, 'Этапов', b.legs != null ? `${b.legs} из 3` : null);
  pushIf(params, 'Тип команды', b.team_type ? (TEAM_TYPES[b.team_type] ?? b.team_type) : null);
  pushIf(params, 'Баллы команды', b.team_points != null ? fixed1(b.team_points) : null);
  pushIf(params, 'Доля участника', b.points != null ? fixed1(b.points) : null);
}

function triathlonView(b: RatingBreakdown): BreakdownView {
  const params: BreakdownView['params'] = [];
  if (b.relay) relayParams(b, params);
  relativeParams(b, params);
  pushIf(params, 'K', decimal(b.k ?? 1));
  if ((b.bgr ?? 1) !== 1) pushIf(params, 'Bgr', decimal(b.bgr ?? 1));
  if ((b.kdist ?? 1) !== 1) pushIf(params, 'Kdist', decimal(b.kdist ?? 1));
  pushIf(params, 'Группа', groupOf(b));
  const teamFormula = 'max(0, (Rmax × (1 − (Tа − Tл) / Tл) + Bmed) × K)';
  return {
    formula: b.relay ? `баллы команды × этапы / 3, где баллы команды = ${teamFormula}` : teamFormula,
    params,
  };
}

function trailView(b: RatingBreakdown): BreakdownView {
  const params: BreakdownView['params'] = [];
  pushIf(params, 'Км', b.distance_km != null ? decimal(b.distance_km) : null);
  pushIf(params, 'D+', b.elevation_gain_m != null ? `${decimal(b.elevation_gain_m, 0)} м` : null);
  relativeParams(b, params);
  pushIf(params, 'Группа', groupOf(b));
  return { formula: 'max(0, 10 × (км + D+ / 100) × (1 − (Tа − Tл) / Tл) + Bmed)', params };
}

export function describeBreakdown(sport: string | null | undefined, b: RatingBreakdown): BreakdownView {
  switch (b.sport ?? sport) {
    case 'ski':
    case 'biathlon':
      return skiView(b);
    case 'triathlon':
      return triathlonView(b);
    case 'trail':
      return trailView(b);
    default:
      return runView(b);
  }
}

export type StepTone = 'violet' | 'blue' | 'amber' | 'green';

export interface BreakdownStep {
  tone: StepTone;
  title: string;
  value: string;
  text: string;
}

export interface BreakdownMeter {
  points: number;
  max: number;
  bonus: number;
  caption: string;
}

export interface StepsView {
  heading: string;
  steps: BreakdownStep[];
  meter: BreakdownMeter | null;
  notes: string[];
  group: { leader: number; median: number; athlete: number } | null;
}

const MINUS = '\u2212';

function relativeSteps(
  b: RatingBreakdown,
  max: number,
  maxTitle: string,
  maxText: string,
  points: number,
): StepsView | null {
  const ta = b.time_s;
  const tl = b.leader_time_s;
  if (!ta || !tl) return null;
  const lag = Math.max(0, (ta - tl) / tl);
  const base = Math.max(0, max * (1 - lag));
  const bonus = b.b_med ?? 0;
  const tmed = b.median_time_s;
  const ahead = tmed && tmed > ta ? tmed - ta : 0;
  const k = b.k ?? 1;
  const steps: BreakdownStep[] = [
    { tone: 'violet', title: maxTitle, value: integer(max), text: maxText },
    {
      tone: 'blue',
      title: 'Отставание от лидера',
      value: lag > 0 ? `${MINUS}${decimal(lag * 100, 1)}%` : '0%',
      text:
        lag > 0
          ? `Вы медленнее лидера: ${hms(ta)} против ${hms(tl)}. Баллы = ${integer(max)} × (1 − ${decimal(lag, 3)}) = ${fixed1(base)}`
          : `Вы показали время лидера: ${hms(ta)}. Баллы = ${integer(max)}`,
    },
    {
      tone: 'amber',
      title: 'Бонус к медиане',
      value: `+${decimal(bonus, 1)}`,
      text:
        bonus > 0 && ahead > 0
          ? `Вы быстрее медианы группы на ${minutesSeconds(ahead)}, это 2 балла за каждую минуту`
          : 'Вы не быстрее медианы группы: бонус 0',
    },
    {
      tone: 'green',
      title: 'Итог',
      value: fixed1(points),
      text: k !== 1 ? `Коэффициент старта K = ${decimal(k)}` : 'Сумма шагов 2 и 3',
    },
  ];
  const notes: string[] = [];
  if ((b.bgr ?? 1) !== 1) notes.push(`Bgr = ${decimal(b.bgr ?? 1)}`);
  if ((b.kdist ?? 1) !== 1) notes.push(`Kdist = ${decimal(b.kdist ?? 1)}`);
  return {
    heading: 'Как посчитаны баллы: четыре шага',
    steps,
    meter: {
      points,
      max,
      bonus,
      caption: `${fixed1(points)} из максимума ${integer(max)}`,
    },
    notes,
    group: tmed ? { leader: tl, median: tmed, athlete: ta } : null,
  };
}

function simpleSteps(heading: string, steps: BreakdownStep[]): StepsView {
  return { heading, steps, meter: null, notes: [], group: null };
}

export function describeSteps(
  sport: string | null | undefined,
  b: RatingBreakdown,
  points: number | null | undefined,
): StepsView | null {
  const kind = b.sport ?? sport;
  if (kind === 'triathlon') {
    const total = b.relay ? (b.team_points ?? points) : points;
    if (b.r_max == null || total == null) return null;
    const view = relativeSteps(
      b,
      b.r_max,
      'Максимум за дистанцию',
      'Столько получил бы лидер группы.',
      total,
    );
    if (!view || !b.relay) return view;
    const last = view.steps[3];
    if (last && b.legs != null && points != null) {
      last.title = 'Итог команды';
      last.text = `Ваша доля: ${b.legs} из 3 этапов = ${fixed1(points)}`;
    }
    return view;
  }
  if (kind === 'trail') {
    const km = b.distance_km;
    if (km == null || points == null) return null;
    const max = b.r_max ?? 10 * (km + (b.elevation_gain_m ?? 0) / 100);
    return relativeSteps(
      b,
      max,
      'Максимум за трассу',
      `Километры плюс набор высоты ÷ 100, умноженные на 10: ${decimal(km)} км, D+ ${decimal(b.elevation_gain_m ?? 0, 0)} м.`,
      points,
    );
  }
  if (kind === 'ski' || kind === 'biathlon') {
    if (b.place == null || b.finishers_count == null || points == null) return null;
    return simpleSteps('Как посчитаны баллы: два шага', [
      {
        tone: 'blue',
        title: 'Место',
        value: String(b.place),
        text: `Из ${b.finishers_count} финишёров`,
      },
      {
        tone: 'green',
        title: 'Итог',
        value: fixed1(points),
        text: '100 × (N − место + 1) / N',
      },
    ]);
  }
  const norm = normOf(b);
  const time = timeOf(b.time_s);
  if (!norm || !time || points == null) return null;
  return simpleSteps('Как посчитаны баллы: три шага', [
    { tone: 'violet', title: 'Норматив', value: norm, text: 'За такое время даётся 1\u00a0000 баллов.' },
    { tone: 'blue', title: 'Ваше время', value: time, text: 'Чем быстрее норматива, тем больше баллов.' },
    { tone: 'green', title: 'Итог', value: fixed1(points), text: 'Норматив ÷ время × 1\u00a0000' },
  ]);
}
