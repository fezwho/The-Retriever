type Listener = (state: string) => void;

export function watchParcel(code: string, listener: Listener): () => void {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const tick = async () => {
    const response = await fetch(`/api/parcels/${encodeURIComponent(code)}`);
    const { state } = await response.json();
    listener(state);
    if (!FINAL_STATES.has(state)) timer = setTimeout(tick, REFRESH_MS);
  };
  void tick();
  return () => clearTimeout(timer);
}

const REFRESH_MS = 15_000;
const FINAL_STATES = new Set(["delivered", "returned", "cancelled"]);
