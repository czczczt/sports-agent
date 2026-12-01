import { useAuth } from '@/shared/session';
import { DeleteProtocol } from './DeleteProtocol';
import { ManualUpload } from './ManualUpload';
import { RaceParamsForm } from './RaceParamsForm';

const ALL_SPORTS = ['run', 'ski', 'biathlon', 'triathlon', 'trail'];

interface AdminRaceToolsProps {
  raceId: number;
  sport?: string | null;
}

export function AdminRaceTools({ raceId, sport }: AdminRaceToolsProps): React.JSX.Element | null {
  const { isAdmin, isCaptain, captainSports } = useAuth();
  const allowed = isAdmin || (isCaptain && sport != null && captainSports.includes(sport));
  if (!allowed) return null;

  return (
    <details className="card card--pad stack">
      <summary className="strong">Управление дистанцией</summary>
      <div className="stack">
        <RaceParamsForm raceId={raceId} sports={isAdmin ? ALL_SPORTS : captainSports} currentSport={sport} />
        <ManualUpload raceId={raceId} />
        {isAdmin && <DeleteProtocol raceId={raceId} />}
      </div>
    </details>
  );
}
