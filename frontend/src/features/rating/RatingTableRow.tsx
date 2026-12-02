import type { RatingRow } from '@/shared/api';
import { paths } from '@/shared/config';
import { fixed1, formatFullName } from '@/shared/lib';
import { Link } from 'react-router-dom';
import layout from './RatingView.module.css';

interface RatingTableRowProps {
  row: RatingRow;
  isMe: boolean;
  plainPlace?: boolean;
}

const FORMER_TITLE = 'Не работает в Сбере';

export function RatingTableRow({ row, isMe, plainPlace = false }: RatingTableRowProps): React.JSX.Element {
  const medal = !plainPlace && row.rank <= 3 ? row.rank : 'plain';
  const former = row.employee_status === 'former';
  const className = [isMe ? 'me-row' : '', former ? layout.formerRow : ''].filter(Boolean).join(' ');
  const birth = row.birth_year || '—';
  const club = row.club || '—';
  return (
    <tr className={className || undefined} id={isMe ? 'me-row' : undefined}>
      <td>
        <div className={layout.place}>
          <span className={`rating-place rating-place--${medal}`}>{row.rank}</span>
          {row.rank_delta !== null && row.rank_delta !== undefined && (
            <span
              className={
                row.rank_delta > 0
                  ? layout.rankDeltaUp
                  : row.rank_delta < 0
                    ? layout.rankDeltaDown
                    : layout.rankDeltaNeutral
              }
              title={`Динамика за месяц: ${row.rank_delta > 0 ? `+${row.rank_delta}` : row.rank_delta}`}
            >
              {row.rank_delta > 0
                ? `▲${row.rank_delta}`
                : row.rank_delta < 0
                  ? `▼${Math.abs(row.rank_delta)}`
                  : '—'}
            </span>
          )}
        </div>
      </td>
      <td>
        <div className={layout.athleteCell}>
          <Link to={paths.athlete(row.athlete_id)} className={layout.ratingAthlete}>
            {formatFullName(row.display_name)}
          </Link>
          {former && (
            <span className={layout.formerBadge} title={FORMER_TITLE}>
              Не сотрудник
            </span>
          )}
        </div>
        <span className={layout.mobileMeta}>
          {birth} · {club}
        </span>
      </td>
      <td className={`${layout.colBirth} muted num`}>{birth}</td>
      <td className={`${layout.colClub} muted`}>{club}</td>
      <td className="right strong num">{fixed1(row.points)}</td>
      <td className="right muted num">{row.starts_count}</td>
    </tr>
  );
}
