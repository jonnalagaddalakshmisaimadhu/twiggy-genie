export type Profile = {
  name: string | null;
  email: string | null;
  address: string | null;
  city: string;
  allergens: string[];
  diet: string;
  budget: number | null;
  lat: number | null;
  lng: number | null;
};
export type Dish = {
  id: string;
  name: string;
  price: number;
  rating: number;
  spice_level: number;
  veg_type: string;
  allergens: string[];
  jain_friendly: boolean;
  eta_minutes: number;
  restaurant_id: string;
  restaurant: string;
  available: boolean;
  eligible?: boolean;
  restriction?: string;
  cuisine?: string;
};
export type Restaurant = {
  id: string;
  name: string;
  cuisine: string;
  rating: number;
  is_open: boolean;
  open_hours: string;
  matching_dishes: Dish[];
  eta_minutes: number;
};
export type Line = {
  dish_id: string;
  name: string;
  quantity: number;
  price: number;
  line_total: number;
};
export type Cart = {
  items: Line[];
  restaurant_id: string | null;
  version: number;
  cart_id: string | null;
  subtotal: number;
  fees: number;
  total: number;
  eta_minutes: number | null;
  issues: string[];
  budget: number | null;
};
export type Order = {
  order_id: string;
  created_at: string;
  status: string;
  restaurant_id: string;
  total: number;
  eta_minutes: number;
  items?: Line[];
  events?: { at: string; status: string }[];
  fees: number;
};
export type Trace = {
  name: string;
  elapsed_ms?: number;
  error?: string;
  summary?: string;
  arguments?: Record<string, number | string>;
};
export type Reply = {
  kind?: string;
  reply: string;
  order?: Order;
  choices?: Dish[];
  cart?: Cart;
  tools?: Trace[];
  approval?: { id: string; stage: string; expires_at: string };
  preview?: Cart;
  thread_id?: string;
  turn?: number;
  user?: boolean;
  pending?: boolean;
};
export type Thread = { thread_id: string; title: string; turn: number };
export const money = (n: number) =>
  "₹" + n.toLocaleString("en-IN", { maximumFractionDigits: 2 });
export const human = (s: string) =>
  s
    .replaceAll("_", " ")
    .toLowerCase()
    .replace(/^./, (x) => x.toUpperCase());
export const date = (s: string) =>
  new Date(s).toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
  });
export const count = (cart?: Cart) =>
  cart?.items.reduce((a, i) => a + i.quantity, 0) || 0;
export const art = (name: string) =>
  [
    /paneer butter|butter chicken/i,
    /dosa/i,
    /noodles/i,
    /vada pav/i,
    /paneer/i,
    /brownie/i,
    /chicken biryani/i,
    /fried rice/i,
    /chole/i,
  ].findIndex((r) => r.test(name));
export const dishList = (rows: Restaurant[]) =>
  rows.flatMap((r) =>
    r.matching_dishes.map((d) => ({
      ...d,
      restaurant: r.name,
      cuisine: r.cuisine,
    })),
  );
export function mealTime(now: number) {
  const hour = new Date(now + 330 * 60000).getUTCHours();
  if (hour >= 5 && hour < 11)
    return { name: "Breakfast", order: [1, 3, 8, 0, 4, 2, 5, 7, 6] };
  if (hour >= 11 && hour < 16)
    return { name: "Lunch", order: [0, 1, 2, 3, 4, 5, 6, 7, 8] };
  if (hour >= 16 && hour < 19)
    return { name: "Snack", order: [3, 5, 1, 4, 8, 2, 0, 6, 7] };
  if (hour >= 19 && hour < 23)
    return { name: "Dinner", order: [6, 0, 7, 2, 4, 8, 1, 3, 5] };
  return { name: "Late-night", order: [2, 7, 5, 6, 3, 0, 4, 8, 1] };
}
export function picks(rows: Restaurant[], round: number, priority: number[]) {
  const dishes = dishList(rows).sort(
    (a, b) =>
      Number(b.available) - Number(a.available) ||
      b.rating - a.rating ||
      a.price - b.price,
  );
  const open = dishes.filter((d) => d.available);
  const pool = open.length ? open : dishes;
  const choices: Dish[] = [];
  for (let i = 0; i < 9; i++) {
    const group = pool.filter(
      (d) => art(d.name) === priority[(i + round * 3) % 9],
    );
    if (group.length)
      choices.push(group.find((d) => !d.name.includes("(")) || group[0]);
  }
  return [
    ...choices,
    ...pool.filter((d) => !choices.some((c) => c.id === d.id)),
  ].slice(0, 3);
}
export const getToken = () => sessionStorage.getItem("twiggy.session") || "";
const origin = import.meta.env.VITE_API_ORIGIN || "";
const transient = [408, 502, 503, 504];
const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

// A sleeping service can take longer than one gateway request to start.
// Probe without credentials before the single guest-session POST.
export async function waitForService(progress: (text: string) => void) {
  if (import.meta.env.DEV && !origin) return;
  for (let attempt = 1; attempt <= 3; attempt++) {
    if (attempt > 1) {
      progress(`Reconnecting to Twiggy… Attempt ${attempt} of 3`);
      await pause(1000 * (attempt - 1));
    }
    try {
      const response = await fetch(origin + "/ready", {
        credentials: "omit",
        cache: "no-store",
        redirect: "error",
        signal: AbortSignal.timeout(22000),
      });
      if (response.ok) {
        if ((await response.json()).status === "ready") return;
      } else if (!transient.includes(response.status)) break;
    } catch {
      // A connection timeout or incomplete readiness response is safe to retry.
    }
  }
  throw Error(
    "Twiggy is taking longer than usual to connect. Please try again.",
  );
}

export async function request(
  path: string,
  method = "GET",
  data?: unknown,
  signal?: AbortSignal,
) {
  const token = getToken();
  const read = method === "GET" && !signal;
  const send = () =>
    fetch(origin + "/api" + path, {
      redirect: "error",
      credentials: "omit",
      method,
      signal:
        signal ??
        (read || path === "/eval/token"
          ? AbortSignal.timeout(20000)
          : undefined),
      headers: {
        ...(token ? { Authorization: "Bearer " + token } : {}),
        ...(data ? { "Content-Type": "application/json" } : {}),
      },
      body: data ? JSON.stringify(data) : undefined,
    });
  // Never replay writes or streams, or reuse a token after the session changes.
  let res: Response | undefined;
  try {
    res = await send();
  } catch (error) {
    if (!read) throw error;
  }
  if (!res || (read && transient.includes(res.status))) {
    await pause(750);
    if (token !== getToken()) throw Error("Session changed.");
    res = await send();
  }
  if (!res.ok) {
    const value = await res.json().catch(() => null);
    if (
      res.status === 401 &&
      !path.startsWith("/auth/") &&
      token === getToken()
    )
      window.dispatchEvent(new Event("expired"));
    throw Error(
      value?.error?.message ||
        "Cannot reach Twiggy. Check your connection and try again.",
    );
  }
  return res;
}
export async function api<T>(
  path: string,
  method = "GET",
  data?: unknown,
): Promise<T> {
  const response = await request(path, method, data);
  return response.status === 204 ? (undefined as T) : response.json();
}
export async function stream(
  path: string,
  signal: AbortSignal,
  onEvent: (name: string, data: any) => void,
  body?: unknown,
) {
  const res = await request(path, body ? "POST" : "GET", body, signal);
  const reader = res.body!.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += value;
      const frames = buffer.split(/\r?\n\r?\n/);
      buffer = frames.pop()!;
      for (const frame of frames) {
        const name = frame.match(/^event: (.+)/m)?.[1];
        const data = frame.match(/^data: (.+)/m)?.[1];
        if (name && data) onEvent(name, JSON.parse(data));
      }
    }
  } finally {
    await reader.cancel();
  }
}
