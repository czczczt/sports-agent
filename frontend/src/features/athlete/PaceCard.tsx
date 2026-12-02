import type { DynamicsPoint } from '@/shared/api';
import { Button, Modal, Segmented } from '@/shared/ui';
import { useMemo, useState } from 'react';
import { PaceChart } from './PaceChart';
import { PaceDetail } from './PaceDetail';
import { buildInlineSeries } from './paceSeries';
import styles from './AthleteProfile.module.css';

export function PaceCard({ data }: { data: DynamicsPoint[] }): React.JSX.Element {
  const [open, setOpen] = useState(false);
  const [picked, setPicked] = useState('');
  const { options, initial } = useMemo(() => buildInlineSeries(data), [data]);
  const series = options.find((s) => s.id === picked) ?? options.find((s) => s.id === initial);
  return (
    <section className="card card--pad">
      <div className="row row--between">
        <h2 className={['h2', styles.chartTitle].join(' ')} data-populated={series ? true : undefined}>
          Темп по стартам
        </h2>
        {series && (
          <Button
            variant="ghost"
            icon="expand"
            className={styles.expandBtn}
            aria-label="Развернуть график темпа по стартам"
            aria-haspopup="dialog"
            onClick={() => setOpen(true)}
          >
            Развернуть
          </Button>
        )}
      </div>
      {series ? (
        <>
          {options.length > 1 && (
            <Segmented
              aria-label="Дисциплина графика"
              value={series.id}
              onChange={setPicked}
              options={options.map((s) => ({ value: s.id, label: s.label }))}
            />
          )}
          <div className={['chart-box chart-box--sm', styles.chart].join(' ')}>
            <PaceChart series={series} compact />
          </div>
        </>
      ) : (
        <p className="small muted">Недостаточно данных о темпе</p>
      )}
      <Modal open={open} onClose={() => setOpen(false)} title="Темп по стартам">
        <PaceDetail data={data} />
      </Modal>
    </section>
  );
}
