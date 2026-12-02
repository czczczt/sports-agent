import type { LinkProposal } from '@/shared/api';
import { render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { LinkProposalCard } from './LinkProposalCard';

const item = (candidate: Record<string, unknown>): LinkProposal =>
  ({
    id: 7,
    result_id: 70,
    sport: 'run',
    status: 'pending',
    created_at: null,
    row: { full_name_raw: 'Иванов Иван', place: 3, time_s: 1500 },
    candidates: [{ athlete_id: 11, display_name: 'Иванов Иван', score: 0.82, ...candidate }],
  }) as unknown as LinkProposal;

const show = (candidate: Record<string, unknown>) =>
  render(
    <LinkProposalCard
      item={item(candidate)}
      selected={false}
      pending={false}
      onSelect={vi.fn()}
      onDecide={vi.fn()}
    />,
  );

it('показывает число сравнённых полей из fields_used', () => {
  show({ fields_used: 5, breakdown: { surname: 1 } });
  expect(screen.getByText('по 5 полям')).toBeTruthy();
  expect(screen.queryByText('Год и город не сравнивались')).toBeNull();
});

it('для старых снимков считает поля по breakdown', () => {
  show({ breakdown: { surname: 1, first_name: 1, patronymic: 1 } });
  expect(screen.getByText('по 3 полям')).toBeTruthy();
});

it('при двух полях и меньше подсказывает, что год и город не сравнивались', () => {
  show({ fields_used: 2 });
  expect(screen.getByText('по 2 полям')).toBeTruthy();
  expect(screen.getByText('Год и город не сравнивались')).toBeTruthy();
});
