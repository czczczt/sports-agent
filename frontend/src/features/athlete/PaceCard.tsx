import type { DynamicsPoint } from '@/shared/api';
import { Button, Modal } from '@/shared/ui';
import { useState } from 'react';
import { PaceChart } from './PaceChart';
import { PaceDetail } from './PaceDetail';
import styles from './AthleteProfile.module.css';

export function PaceCard({ data }: { data: DynamicsPoint[] }): React.JSX.Element {
  const [open, setOpen] = useState(false);
  return (
    <section className="card card--pad">
      <div className="row row--between">
        <h2 className={['h2', styles.chartTitle].join(' ')} data-populated={data.length || undefined}>
          Темп по стартам
        </h2>
        {data.length > 0 && (
          <Button
            variant="ghost"
            className={styles.expandBtn}
            icon="expand"
            aria-label="Развернуть график темпа по стартам"
            aria-haspopup="dialog"
            onClick={() => setOpen(true)}
          >
            Развернуть
          </Button>
        )}
      </div>
      {data.length ? (
        <div className={['chart-box chart-box--sm', styles.chart].join(' ')}>
          <PaceChart data={data} />
        </div>
      ) : (
        <p className="small muted">Недостаточно данных для графика.</p>
      )}
      <Modal open={open} onClose={() => setOpen(false)} title="Темп по стартам">
        <PaceDetail data={data} />
      </Modal>
    </section>
  );
}
