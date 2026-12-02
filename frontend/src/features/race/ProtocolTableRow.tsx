import type { RaceProtocolItem } from '@/shared/api';
import { TRIATHLON_SPLITS } from '@/shared/config';
import { fixed1, genderLabel, hms } from '@/shared/lib';
import { StatusChip } from '@/shared/ui';
import { ageText } from './ageText';
import { AthleteName } from './AthleteName';
import { RelayTeam } from './RelayTeam';

interface ProtocolTableRowProps {
  r: RaceProtocolItem;
  isMe: boolean;
  showSplits?: boolean;
}

export function ProtocolTableRow({ r, isMe, showSplits }: ProtocolTableRowProps): React.JSX.Element {
  const age = ageText(r);
  return (
    <tr className={isMe ? 'me-row' : undefined}>
      <td className="num strong">{r.place_abs || '—'}</td>
      <td className="num nowrap">{r.place_gender || '—'}</td>
      <td className="num nowrap">
        {r.place_age || '—'}
        {!!r.place_age && r.age_group && <span className="muted"> {r.age_group}</span>}
      </td>
      <td>
        <AthleteName r={r} className="cell-title" />
        <div className="cell-sub num">
          {[
            r.bib ? `№ ${r.bib}` : null,
            showSplits && r.gender ? `${genderLabel(r.gender)}${age ? ` ${age}` : ''}` : null,
            r.club_raw,
          ]
            .filter(Boolean)
            .join(' · ')}
        </div>
        <RelayTeam r={r} />
      </td>
      {!showSplits && (
        <td className="muted num nowrap">
          {genderLabel(r.gender) || '—'}
          {age && ` · ${age}`}
        </td>
      )}
      <td className="num strong nowrap">{r.time_formatted}</td>
      {!showSplits && <td className="num muted nowrap">{hms(r.gun_time_s)}</td>}
      {!showSplits && <td className="num nowrap">{r.pace_formatted}</td>}
      {showSplits &&
        TRIATHLON_SPLITS.map((sp) => {
          const time = r.splits?.find((x) => x.code === sp.code)?.time_s;
          return (
            <td key={sp.code} className="num muted nowrap">
              {hms(time)}
            </td>
          );
        })}
      <td className="num strong nowrap" style={{ color: r.points ? 'var(--brand-text)' : undefined }}>
        {r.points != null ? fixed1(r.points) : '—'}
      </td>
      <td>
        <StatusChip status={r.status} />
      </td>
    </tr>
  );
}
