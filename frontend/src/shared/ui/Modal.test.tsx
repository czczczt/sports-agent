import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { expect, it } from 'vitest';
import { Modal } from './Modal';

function Host() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>
        Открыть
      </button>
      <Modal open={open} onClose={() => setOpen(false)} title="Окно">
        <p>Содержимое</p>
      </Modal>
    </>
  );
}

it('открывается, блокирует прокрутку и закрывается кнопкой, возвращая фокус', async () => {
  render(<Host />);
  const opener = screen.getByRole('button', { name: 'Открыть' });
  expect(screen.queryByText('Содержимое')).toBeNull();
  await userEvent.click(opener);
  expect(screen.getByRole('dialog', { name: 'Окно' })).toBeTruthy();
  expect(screen.getByText('Содержимое')).toBeTruthy();
  expect(document.body.style.overflow).toBe('hidden');
  await userEvent.click(screen.getByRole('button', { name: 'Закрыть' }));
  expect(screen.queryByText('Содержимое')).toBeNull();
  expect(document.body.style.overflow).toBe('');
  expect(document.activeElement).toBe(opener);
});

it('закрывается по Esc и возвращает фокус на кнопку открытия', async () => {
  render(<Host />);
  const opener = screen.getByRole('button', { name: 'Открыть' });
  await userEvent.click(opener);
  await userEvent.keyboard('{Escape}');
  expect(screen.queryByText('Содержимое')).toBeNull();
  expect(document.activeElement).toBe(opener);
});

it('закрывается по клику на подложку, но не по клику внутри', async () => {
  render(<Host />);
  await userEvent.click(screen.getByRole('button', { name: 'Открыть' }));
  await userEvent.click(screen.getByText('Содержимое'));
  expect(screen.getByText('Содержимое')).toBeTruthy();
  await userEvent.click(screen.getByRole('dialog', { name: 'Окно' }));
  expect(screen.queryByText('Содержимое')).toBeNull();
});
