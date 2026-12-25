import { useEffect, useState, useRef } from "react";
import { Check, Copy, UsersRound, RefreshCw, Minus, Plus } from "lucide-react";
import {
  api,
  human,
  money,
  date,
  type Dish,
  type Restaurant,
  type Cart,
  type Profile,
} from "./api";

type Group = {
  id: string;
  seat: number;
  restaurant: string;
  city: string;
  expires_at: string;
  version: number;
  participants: number;
  invite?: string;
  menu: Dish[];
  lines: {
    seat: number;
    dish_id: string;
    quantity: number;
    price: number;
    name: string;
  }[];
};
const path = (id: string) => "/groups/" + id;
export function GroupPanel({
  restaurants,
  profile,
  complete,
  preferences,
}: {
  restaurants: Restaurant[];
  profile: Profile;
  complete: (cart: Cart) => void;
  preferences: () => void;
}) {
  const [invite, setInvite] = useState(sessionStorage.getItem("joining"));
  const [id, setId] = useState(sessionStorage.getItem("draft") || "");
  const [group, setGroup] = useState<Group>();
  const open = restaurants.filter((r) => r.is_open);
  const [rid, select] = useState("");
  const [err, error] = useState("");
  const [busy, working] = useState(false);
  const [copied, copy] = useState(false);
  const [filter, search] = useState("");
  const lock = useRef(false);
  const copyTimer = useRef<number | null>(null);
  useEffect(
    () => () => {
      if (copyTimer.current !== null) clearTimeout(copyTimer.current);
    },
    [],
  );
  const link =
    group?.seat === 1 && sessionStorage.getItem("share")
      ? location.origin + "/#join=" + sessionStorage.getItem("share")
      : "";
  function clear() {
    sessionStorage.removeItem("draft");
    sessionStorage.removeItem("share");
    setId("");
    setGroup(undefined);
    error("");
    copy(false);
    search("");
  }
  function dismiss() {
    sessionStorage.removeItem("joining");
    setInvite(null);
    error("");
  }
  function accept(g: Group) {
    sessionStorage.setItem("draft", g.id);
    if (g.invite) sessionStorage.setItem("share", g.invite);
    else sessionStorage.removeItem("share");
    dismiss();
    setId(g.id);
    setGroup(g);
  }
  async function run(fn: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true;
    working(true);
    error("");
    try {
      await fn();
    } catch (e) {
      error(e instanceof Error ? e.message : "Please try again.");
    } finally {
      lock.current = false;
      working(false);
    }
  }
  useEffect(() => {
    if (!id || invite) return;
    let active = true,
      loading = false;
    async function poll() {
      if (lock.current || loading) return;
      loading = true;
      try {
        const g = await api<Group>(path(id));
        if (active && !lock.current)
          setGroup((old) => (!old || g.version >= old.version ? g : old));
      } catch (e) {
        if (active && !lock.current) {
          error(e instanceof Error ? e.message : "Please refresh.");
          setGroup(undefined);
        }
      } finally {
        loading = false;
      }
    }
    poll();
    const t = setInterval(poll, 3000);
    return () => {
      active = false;
      clearInterval(t);
    };
  }, [id, invite]);
  function change(dish_id: string, quantity: number) {
    run(async () =>
      setGroup(
        await api<Group>(path(id), "PUT", {
          version: group!.version,
          dish_id,
          quantity,
        }),
      ),
    );
  }
  const total = group?.lines.reduce((v, l) => v + l.quantity * l.price, 0) ?? 0;
  const alerts = err && (
    <p role="alert" className="warning">
      {err}
    </p>
  );
  if (invite)
    return (
      <div className="stack">
        <h3>Join a shared order</h3>
        <p>
          Your choices will be visible under a seat number. Everyone shares one
          menu filtered by the group’s diets and allergies. The host handles
          checkout.
        </p>
        <button className="row" onClick={preferences}>
          Your preferences · {human(profile.diet)} ·{" "}
          {profile.allergens.map(human).join(", ") || "No allergies declared"}
        </button>
        {id ? (
          <p>
            Dismiss this invitation to return to your current group. Finish that
            group before joining a new one.
          </p>
        ) : (
          <button
            className="primary"
            disabled={busy}
            onClick={() =>
              run(async () =>
                accept(await api<Group>("/groups/join", "POST", { invite })),
              )
            }
          >
            Join group
          </button>
        )}
        <button className="outline" onClick={dismiss}>
          Dismiss invitation
        </button>
        {alerts}
      </div>
    );
  if (!id)
    return (
      <div className="stack">
        <h3>Eat together</h3>
        <p>
          Pick one restaurant in {profile.city}. Anyone with the link can join
          for 30 minutes, up to ten people. Only you can check out.
        </p>
        <label>
          Restaurant
          <select
            aria-label="Group restaurant"
            value={rid}
            onChange={(e) => select(e.target.value)}
          >
            <option value="">Choose an open restaurant</option>
            {open.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name} · {r.cuisine}
              </option>
            ))}
          </select>
        </label>
        {!open.length && (
          <small>No open restaurants match your profile right now.</small>
        )}
        <button
          className="primary"
          disabled={busy || !rid}
          onClick={() =>
            run(async () =>
              accept(
                await api<Group>("/groups", "POST", { restaurant_id: rid }),
              ),
            )
          }
        >
          Create group
        </button>
        {alerts}
      </div>
    );
  const revoke = (
    <button
      className="outline"
      disabled={busy}
      onClick={() =>
        run(async () => {
          await api(path(id), "DELETE");
          clear();
        })
      }
    >
      Revoke link & end group
    </button>
  );
  if (!group)
    return (
      <div className="stack">
        {alerts || <p role="status">Loading group…</p>}
        {err && (
          <>
            {sessionStorage.getItem("share") && revoke}
            <button className="outline" onClick={clear}>
              Forget group
            </button>
          </>
        )}
      </div>
    );
  return (
    <div className="stack group">
      <div className="between">
        <h3>{group.restaurant}</h3>
        <button
          aria-label="Refresh group"
          className="icon"
          disabled={busy}
          onClick={() => run(async () => setGroup(await api<Group>(path(id))))}
        >
          <RefreshCw size={17} />
        </button>
      </div>
      <small>
        <UsersRound size={14} /> {group.participants} joined ·{" "}
        {group.seat === 1 ? "You host" : "You’re guest " + (group.seat - 1)} ·{" "}
        {group.city} · Ends {date(group.expires_at)}
      </small>
      {link && (
        <div className="between">
          <input
            readOnly
            aria-label="Invitation link"
            value={link}
            onFocus={(e) => e.target.select()}
          />
          <button
            className="link"
            disabled={busy}
            onClick={() =>
              run(async () => {
                try {
                  await navigator.clipboard.writeText(link);
                } catch {
                  throw Error(
                    "Couldn’t copy automatically. Select the link above and copy it manually.",
                  );
                }
                copy(true);
                if (copyTimer.current !== null) clearTimeout(copyTimer.current);
                copyTimer.current = window.setTimeout(() => copy(false), 4000);
              })
            }
          >
            {copied ? <Check size={16} /> : <Copy size={16} />}
            {copied ? "Copied" : "Copy link"}
          </button>
        </div>
      )}
      <section className="mutedbox">
        <div className="between">
          <b>Shared draft</b>
          <b>{money(total)}</b>
        </div>
        {group.lines.map((l) => (
          <p key={l.seat + l.dish_id}>
            {l.seat === 1 ? "Host" : "Guest " + (l.seat - 1)} · {l.quantity} ×{" "}
            {l.name} · {money(l.quantity * l.price)}
          </p>
        ))}
        {!group.lines.length && <p>Choose a dish below to start.</p>}
        <small>Before delivery fees · Your private cart stays separate.</small>
      </section>
      {alerts}
      {group.seat === 1 ? (
        <>
          <button
            className="primary"
            disabled={busy || !group.lines.length}
            onClick={() =>
              run(async () => {
                const cart = await api<Cart>(path(id) + "/import", "POST", {
                  version: group.version,
                });
                clear();
                complete(cart);
              })
            }
          >
            Close group & review cart
          </button>
          {revoke}
        </>
      ) : (
        <small>The host will review and confirm the order.</small>
      )}
      <h3>Your choices</h3>
      <small>Filtered for everyone’s diet and declared allergies</small>
      <input
        placeholder="Find a group dish"
        aria-label="Search group dishes"
        value={filter}
        onChange={(e) => search(e.target.value)}
      />
      {group.menu
        .filter((d) => d.name.toLowerCase().includes(filter.toLowerCase()))
        .map((d) => {
          const qty =
            group.lines.find((l) => l.seat === group.seat && l.dish_id === d.id)
              ?.quantity || 0;
          return (
            <div className="row" key={d.id}>
              <div className="grow">
                <b>{d.name}</b>
                <small>
                  {money(d.price)} · {human(d.veg_type)} · Spice {d.spice_level}
                  /5
                </small>
                <small>
                  {d.allergens.map(human).join(", ") || "No allergens listed"}
                </small>
              </div>
              {qty > 0 && (
                <>
                  <button
                    className="icon"
                    disabled={busy}
                    aria-label={"Remove " + d.id}
                    onClick={() => change(d.id, qty - 1)}
                  >
                    <Minus size={16} />
                  </button>
                  {qty}
                </>
              )}
              <button
                className="icon"
                disabled={busy || qty >= 100}
                aria-label={"Add " + d.id}
                onClick={() => change(d.id, qty + 1)}
              >
                <Plus size={18} />
              </button>
            </div>
          );
        })}
    </div>
  );
}
