import { fireEvent, render, screen } from '@testing-library/react';
import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { Checkbox } from './Checkbox';

function Controlled({ onToggle }: { onToggle?: (checked: boolean) => void }) {
  const [checked, setChecked] = useState(false);
  return (
    <Checkbox
      checked={checked}
      onChange={({ target }) => {
        setChecked(target.checked);
        onToggle?.(target.checked);
      }}
    >
      Источник
    </Checkbox>
  );
}

describe('Checkbox', () => {
  it('связан с подписью и переключается кликом по тексту', () => {
    const onToggle = vi.fn();
    render(<Controlled onToggle={onToggle} />);
    const box = screen.getByRole('checkbox', { name: 'Источник' });
    expect((box as HTMLInputElement).checked).toBe(false);
    fireEvent.click(screen.getByText('Источник'));
    expect((box as HTMLInputElement).checked).toBe(true);
    expect(onToggle).toHaveBeenLastCalledWith(true);
  });

  it('выставляет indeterminate на нативном input', () => {
    render(
      <Checkbox indeterminate readOnly checked={false}>
        Все
      </Checkbox>,
    );
    expect((screen.getByRole('checkbox') as HTMLInputElement).indeterminate).toBe(true);
  });

  it('disabled прокидывается в input и в атрибут подписи', () => {
    const onChange = vi.fn();
    render(
      <Checkbox disabled checked={false} onChange={onChange}>
        Выкл
      </Checkbox>,
    );
    const box = screen.getByRole('checkbox');
    expect((box as HTMLInputElement).disabled).toBe(true);
    expect(box.closest('label')?.hasAttribute('data-disabled')).toBe(true);
  });
});
