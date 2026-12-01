import { fireEvent, render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { FileInput } from './FileInput';

it('shows name and size after pick, clears on x', () => {
  const onChange = vi.fn();
  render(<FileInput label="Файл" accept=".csv" onChange={onChange} />);
  const input = screen.getByLabelText('Файл') as HTMLInputElement;
  const file = new File(['abc'], 'a.csv', { type: 'text/csv' });
  fireEvent.change(input, { target: { files: [file] } });
  expect(screen.queryByText('a.csv')).not.toBeNull();
  expect(onChange).toHaveBeenLastCalledWith(file);
  fireEvent.click(screen.getByRole('button', { name: 'Убрать файл' }));
  expect(screen.queryByText('Выбрать файл')).not.toBeNull();
  expect(onChange).toHaveBeenLastCalledWith(null);
});
