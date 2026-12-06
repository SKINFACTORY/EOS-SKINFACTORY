import { useEffect, useState } from 'react';

// Registra la visita una vez por sesión del navegador y devuelve el total.
export default function useVisitCounter() {
  const [count, setCount] = useState(null);
  useEffect(() => {
    let alive = true;
    const counted = (() => {
      try {
        return sessionStorage.getItem('phi_visit') === '1';
      } catch {
        return false;
      }
    })();
    const req = counted
      ? fetch('/api/visits')
      : fetch('/api/visit', { method: 'POST' }).then((r) => {
          try {
            sessionStorage.setItem('phi_visit', '1');
          } catch {
            /* ignorar */
          }
          return r;
        });
    Promise.resolve(req)
      .then((r) => r.json())
      .then((d) => alive && setCount(Number(d.count)))
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, []);
  return count;
}
