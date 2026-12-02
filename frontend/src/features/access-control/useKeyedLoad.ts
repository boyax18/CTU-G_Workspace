/** Load data for a request key (search, filters, page, reload counter). Loading is derived (the latest result
 * belongs to another key), so no state is set synchronously inside the effect; the previous data stays available
 * (dimmed by the caller) while the next request runs. A null key pauses loading (for example an invalid search). */
import { useEffect, useEffectEvent, useState } from 'react';

export function useKeyedLoad<T>(key: string | null, load: () => Promise<T>) {
  const [result, setResult] = useState<{ key: string; error: unknown } | null>(null);
  const [data, setData] = useState<T | null>(null);
  const run = useEffectEvent(() => load());
  useEffect(() => {
    if (key === null) return;
    let live = true;
    run().then((value) => { if (live) { setData(value); setResult({ key, error: null }); } })
      .catch((error: unknown) => { if (live) setResult({ key, error }); });
    return () => { live = false; };
  }, [key]);
  const current = result !== null && result.key === key ? result : null;
  return { loading: key !== null && current === null, error: current?.error ?? null, data };
}
