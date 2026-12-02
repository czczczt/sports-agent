import { plural } from '@/shared/lib';
import { useAuth } from '@/shared/session';
import { AsyncView, Button, EmptyState, PageHeader } from '@/shared/ui';
import { useState } from 'react';
import { EventFiltersForm } from './EventFiltersForm';
import { EventsList } from './EventsList';
import type { EventFilters } from './filters';
import { PlanEventModal } from './PlanEventModal';
import { useEvents } from './useEvents';

export interface EventsViewProps {
  filters: EventFilters;
  onApply: (filters: EventFilters) => void;
  onReset: () => void;
}

export function EventsView({ filters, onApply, onReset }: EventsViewProps): React.JSX.Element {
  const filtersKey = JSON.stringify(filters);
  const { isAdmin, isCaptain } = useAuth();
  const [isPlanModalOpen, setIsPlanModalOpen] = useState(false);

  const query = useEvents(filters);
  const events = query.data;

  const hasFilters = Object.values(filters).some(Boolean);
  const count = events?.length ?? 0;

  return (
    <>
      <PageHeader
        title="Старты"
        description={
          <>
            Собранные соревнования и протоколы дистанций · на странице{' '}
            {events ? `${count} ${plural(count, 'старт', 'старта', 'стартов')}` : '…'}
          </>
        }
        actions={
          (isAdmin || isCaptain) && (
            <Button variant="primary" icon="plus" onClick={() => setIsPlanModalOpen(true)}>
              Запланировать старт
            </Button>
          )
        }
      />

      <PlanEventModal isOpen={isPlanModalOpen} onClose={() => setIsPlanModalOpen(false)} />

      <EventFiltersForm
        key={filtersKey}
        initial={filters}
        hasFilters={hasFilters}
        onApply={onApply}
        onReset={onReset}
      />

      <AsyncView query={query}>
        {(events) =>
          events.length ? (
            <EventsList events={events} />
          ) : (
            <EmptyState
              icon="calendar"
              title="Стартов не найдено"
              text="Измените параметры поиска или сбросьте фильтры."
            />
          )
        }
      </AsyncView>
    </>
  );
}
