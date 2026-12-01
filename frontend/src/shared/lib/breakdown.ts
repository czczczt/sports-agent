import type { RatingBreakdown } from '@/shared/api';
import { TEAM_TYPES } from '@/shared/config';
import { decimal, fixed1, hms } from './format';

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
  return b.group_size ? `${b.group}, ${b.group_size} чел.` : b.group;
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
  pushIf(params, 'Bgr', decimal(b.bgr ?? 1));
  pushIf(params, 'Kdist', decimal(b.kdist ?? 1));
  pushIf(params, 'Группа', groupOf(b));
  const teamFormula = '(Rmax × (1 − (Tа − Tл) / Tл) + Bmed) × K';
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
  return { formula: '10 × (км + D+ / 100) × (1 − (Tа − Tл) / Tл) + Bmed', params };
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
