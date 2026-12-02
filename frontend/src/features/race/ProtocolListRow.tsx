import type { RaceProtocolItem } from '@/shared/api';
import { fixed1, genderLabel } from '@/shared/lib';
import { Disclosure, SplitsList, StatusChip } from '@/shared/ui';
import { ageText } from './ageText';
import { AthleteName } from './AthleteName';
import { RelayTeam } from './RelayTeam';
import styles from './ProtocolListRow.module.css';

interface ProtocolListRowProps {
  r: RaceProtocolItem;
  isMe: boolean;
}

export function ProtocolListRow({ r, isMe }: ProtocolListRowProps): React.JSX.Element {
  const age = ageText(r);
  return (
    <div className={`list-row list-row--place${isMe ? ' me-row' : ''}`}>
      <span className="num strong muted">{r.place_abs || '—'}</span>
      <div className={styles.name}>
        <div className={['row', styles.identity].join(' ')}>
          <AthleteName r={r} className="list-row__title" />
        </div>
        <div className="list-row__meta num">
          {[
            r.pace_formatted !== '-' ? r.pace_formatted : null,
            r.gender ? `${genderLabel(r.gender)}${age ? ` ${age}` : ''}` : age,
            r.club_raw,
          ]
            .filter(Boolean)
            .join(' · ')}
        </div>
        <div className="list-row__meta num">
          пол {r.place_gender || '—'} · возраст {r.place_age || '—'}
          {!!r.place_age && r.age_group && ` (${r.age_group})`}
        </div>
        {!!r.splits?.length && (
          <Disclosure summary="Сплиты">
            <SplitsList splits={r.splits} />
          </Disclosure>
        )}
        <RelayTeam r={r} />
      </div>
      <div className="list-row__end">
        <div className="num strong">{r.time_formatted}</div>
        {r.points != null && (
          <div className="small num" style={{ color: 'var(--brand-text)' }}>
            {fixed1(r.points)} б.
          </div>
        )}
        {r.status !== 'FIN' && <StatusChip status={r.status} />}
      </div>
    </div>
  );
}
