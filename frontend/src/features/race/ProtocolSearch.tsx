import { useDebouncedValue } from '@/shared/hooks';
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import styles from './ProtocolSearch.module.css';

interface ProtocolSearchProps {
  initial: string;
  onSearch: (value: string) => void;
  resetTo: string;
}

export function ProtocolSearch({ initial, onSearch, resetTo }: ProtocolSearchProps): React.JSX.Element {
  const [value, setValue] = useState(initial);
  const debounced = useDebouncedValue(value).trim();

  useEffect(() => setValue(initial), [initial]);
  useEffect(() => {
    if (debounced !== initial) onSearch(debounced);
    // почему: срабатывать только на ввод пользователя, а не на смену URL
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debounced]);

  return (
    <form
      className={['form-inline', styles.form].join(' ')}
      role="search"
      onSubmit={(e) => e.preventDefault()}
    >
      <label className="sr-only" htmlFor="protocol-search">
        Поиск в протоколе
      </label>
      <input
        id="protocol-search"
        className="input input--sm"
        type="search"
        name="search"
        value={value}
        onChange={(e) => setValue(e.target.value)}
        placeholder="Фамилия или номер"
      />
      {initial && (
        <Link to={resetTo} preventScrollReset className={['btn btn--ghost', styles.button].join(' ')}>
          Сбросить
        </Link>
      )}
    </form>
  );
}
