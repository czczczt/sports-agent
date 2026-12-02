import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { Button } from './Button';

describe('Button', () => {
  it('iconOnly берёт title из aria-label и не рендерит текст', () => {
    render(<Button iconOnly icon="edit" aria-label="Изменить" />);
    const btn = screen.getByRole('button', { name: 'Изменить' });
    expect(btn.getAttribute('title')).toBe('Изменить');
  });

  it('loading блокирует кнопку и ставит aria-busy', () => {
    const onClick = vi.fn();
    render(
      <Button loading onClick={onClick}>
        Сохранить
      </Button>,
    );
    const btn = screen.getByRole('button') as HTMLButtonElement;
    expect(btn.disabled).toBe(true);
    expect(btn.getAttribute('aria-busy')).toBe('true');
  });

  it('с to рендерится ссылкой роутера', () => {
    render(
      <MemoryRouter>
        <Button to="/x">Открыть</Button>
      </MemoryRouter>,
    );
    expect(screen.getByRole('link', { name: 'Открыть' }).getAttribute('href')).toBe('/x');
  });
});
