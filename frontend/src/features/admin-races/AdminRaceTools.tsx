import { useAuth } from '@/shared/session';
import { DeleteProtocol } from './DeleteProtocol';
import { ManualImport } from './ManualImport';
import { RaceParamsForm } from './RaceParamsForm';

const ALL_SPORTS = ['run', 'ski', 'biathlon', 'triathlon', 'trail'];
const TOOLS_ID = 'race-tools';

interface AdminRaceToolsProps {
  raceId: number;
  sport?: string | null;
  special?: string | null;
}

function useCanManage(sport?: string | null): boolean {
  const { isAdmin, isCaptain, captainSports } = useAuth();
  return isAdmin || (isCaptain && sport != null && captainSports.includes(sport));
}

export function RaceToolsHint({ sport }: { sport?: string | null }): React.JSX.Element | null {
  if (!useCanManage(sport)) return null;
  return (
    <a href={`#${TOOLS_ID}`} className="muted">
      Инструменты ниже
    </a>
  );
}

export function AdminRaceTools({ raceId, sport, special }: AdminRaceToolsProps): React.JSX.Element | null {
  const { isAdmin, captainSports } = useAuth();
  const allowed = useCanManage(sport);
  if (!allowed) return null;

  return (
    <section id={TOOLS_ID} className="card card--pad stack" aria-labelledby={`${TOOLS_ID}-title`}>
      <h2 id={`${TOOLS_ID}-title`} className="h2">
        Управление дистанцией
      </h2>
      <div className="stack">
        <RaceParamsForm
          raceId={raceId}
          sports={isAdmin ? ALL_SPORTS : captainSports}
          currentSport={sport}
          currentSpecial={special}
        />
        <ManualImport raceId={raceId} />
        {isAdmin && <DeleteProtocol raceId={raceId} />}
      </div>
    </section>
  );
}
