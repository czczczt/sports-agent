import type { RaceProtocolItem } from '@/shared/api';
import { paths, relayTeamType } from '@/shared/config';
import { formatFullName } from '@/shared/lib';
import { Disclosure, SplitsList } from '@/shared/ui';
import { Link } from 'react-router-dom';
import styles from './RelayTeam.module.css';

interface RelayTeamProps {
  r: RaceProtocolItem;
}

export function RelayTeam({ r }: RelayTeamProps): React.JSX.Element | null {
  const members = r.members;
  if (!members?.length) return null;
  return (
    <div className={styles.team}>
      <div className="small muted">Эстафета · {relayTeamType(r.gender)}</div>
      <Disclosure summary={`Состав · ${members.length}`}>
        <ul className={styles.members}>
          {members.map((m, i) => (
            <li key={`${m.full_name_raw}-${i}`} className={styles.member}>
              <div className={styles.memberHead}>
                {m.athlete_id ? (
                  <Link to={paths.athlete(m.athlete_id)}>{formatFullName(m.full_name_raw)}</Link>
                ) : (
                  <span className="muted">{formatFullName(m.full_name_raw)}</span>
                )}
                <span className="small muted">
                  {m.legs} {m.legs === 1 ? 'этап' : 'этапа'}
                </span>
              </div>
              {!!m.splits?.length && <SplitsList splits={m.splits} />}
            </li>
          ))}
        </ul>
      </Disclosure>
    </div>
  );
}
