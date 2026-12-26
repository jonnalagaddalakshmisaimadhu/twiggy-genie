import { createRoot } from "react-dom/client";
import { useState, useEffect, useRef } from "react";
import "@fontsource-variable/plus-jakarta-sans/index.css";
import "@fontsource/dm-serif-display/latin-400-italic.css";
import {
  Sparkles,
  Compass,
  ReceiptText,
  Heart,
  Plus,
  Settings2,
  UserRound,
  MapPin,
  ChevronDown,
  ChevronRight,
  ShoppingBag,
  MessageSquare,
  PanelLeft,
  Menu,
  LoaderCircle,
  LogOut,
  X,
  ShieldCheck,
  ArrowLeft,
  UsersRound,
} from "lucide-react";
import {
  getToken,
  waitForService,
  api,
  stream,
  count,
  picks,
  mealTime,
  dishList,
  type Dish,
  type Restaurant,
  type Cart,
  type Line,
  type Profile,
  type Order,
  type Reply,
  type Thread,
} from "./api";
import {
  CartPanel,
  Dialog,
  Tracking,
  Account,
  City,
  OrderCard,
  active,
} from "./panels";
import { Browse, Details, type FoodActions } from "./food";
import { Composer, Message, Welcome } from "./chat";
import { GroupPanel } from "./group";
import "./style.css";
import "./interaction.css";

const empty: Cart = {
  items: [],
  cart_id: null,
  restaurant_id: null,
  version: 0,
  subtotal: 0,
  total: 0,
  fees: 0,
  eta_minutes: null,
  budget: null,
  issues: [],
};
const guest = { city: "Bengaluru", diet: "nonveg", allergens: [] };
const store = sessionStorage;
function readInvite() {
  const code = location.hash.match(/^#join=([\w-]{43})$/)?.[1];
  if (!code) return false;
  history.replaceState(null, "", location.pathname + location.search);
  store.setItem("joining", code);
  return true;
}
readInvite();
const message = (e: unknown) =>
  e instanceof Error ? e.message : "Something went wrong";
function reset(token = "") {
  for (const k of [
    "twiggy.session",
    "thread",
    "hearts",
    "draft",
    "share",
    "joining",
  ])
    store.removeItem(k);
  if (token) store.setItem("twiggy.session", token);
  location.reload();
}
function App() {
  const [startup, setStartup] = useState("Loading Twiggy Genie…");
  const [profile, P] = useState<Profile>(),
    [fatal, F] = useState(""),
    [error, E] = useState(""),
    [online, O] = useState(false);
  const [rows, R] = useState<Restaurant[]>([]),
    [loading, L] = useState(true),
    [round, shuffle] = useState(0);
  const [menu, M] = useState<Restaurant>(),
    [items, I] = useState<Dish[]>([]),
    [dish, D] = useState<Dish>(),
    [swap, S] = useState<Line>();
  const [cart, C] = useState<Cart>(empty),
    [orders, U] = useState<Order[]>([]),
    [selected, track] = useState<Order>(),
    [older, moreOrders] = useState<Order[]>([]),
    [end, endOrders] = useState(false);
  const [panel, B] = useState(""),
    [previous, prev] = useState(""),
    [collapsed, collapse] = useState(false),
    [busy, W] = useState(false),
    [working, G] = useState(false);
  const [threads, T] = useState<Thread[]>([]),
    [thread, H] = useState(store.getItem("thread") || ""),
    [messages, A] = useState<Reply[]>([]);
  const [hearts, save] = useState<string[]>(
    JSON.parse(store.getItem("hearts") || "[]"),
  );
  const [expanded, expand] = useState(store.getItem("expand") === "yes");
  const [now, tick] = useState(Date.now());
  const indiaHour = Math.floor((now + 330 * 60000) / 3600000);
  const offset = useRef(0);
  const controller = useRef<AbortController | null>(null),
    scroll = useRef<HTMLDivElement>(null),
    prepend = useRef<{ height: number; top: number } | null>(null),
    lock = useRef(false);
  const catalog = dishList(rows);
  const name = (id: string | null) => rows.find((r) => r.id === id)?.name;
  const last = messages.at(-1);
  const approval =
    last?.approval &&
    last.preview?.version === cart.version &&
    last.preview.cart_id === cart.cart_id &&
    Date.parse(last.approval.expires_at) > now
      ? last.approval
      : null;
  const byId = (o: Order) => orders.find((x) => x.order_id === o.order_id) || o;
  function open(p = "") {
    E("");
    B(p);
    if (!p) S(undefined);
  }
  function close() {
    open();
  }
  async function work(fn: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true;
    G(true);
    E("");
    try {
      await fn();
    } catch (e) {
      E(message(e));
    } finally {
      G(false);
      lock.current = false;
    }
  }
  const refresh = () =>
    api<Thread[]>("/chat").then((v) => T(v.filter((t) => t.turn)));
  function setThread(id: string) {
    H(id);
    store.setItem("thread", id);
  }
  async function load(id: string, before?: number) {
    const data = await api<{
      messages: {
        content: string;
        turn: number;
        role: string;
        metadata: Reply & { trace?: Reply["tools"] };
        tools?: Reply["tools"];
      }[];
    }>("/chat/" + id + (before ? "?before=" + before : ""));
    const restored = data.messages.map((m) => ({
      ...m.metadata,
      user: m.role === "user",
      reply: m.content,
      turn: m.turn,
      tools: m.metadata.trace || m.tools,
    }));
    if (before && scroll.current)
      prepend.current = {
        height: scroll.current.scrollHeight,
        top: scroll.current.scrollTop,
      };
    setThread(id);
    A((old) => (before ? [...restored, ...old] : restored));
    close();
  }
  function start() {
    if (busy) return;
    setThread("");
    A([]);
    close();
    document.querySelector("textarea")?.focus();
  }
  useEffect(() => {
    const expire = () => reset();
    window.addEventListener("expired", expire);
    const init = async () => {
      const slow = setTimeout(
        () => setStartup("Starting the kitchen… This can take a minute."),
        4000,
      );
      try {
        await waitForService((text) => {
          clearTimeout(slow);
          setStartup(text);
        });
      } finally {
        clearTimeout(slow);
      }
      setStartup("Loading your menu…");
      if (!getToken()) {
        const { token } = await api<{ token: string }>(
          "/eval/token",
          "POST",
          guest,
        );
        store.setItem("twiggy.session", token);
      }
      P(await api<Profile>("/profile"));
      await refresh();
      if (thread) await load(thread);
      if (store.getItem("joining")) open("Group order");
    };
    init().catch((e) => F(message(e)));
    const timer = setInterval(() => tick(Date.now() + offset.current), 1000);
    function key(e: KeyboardEvent) {
      if (
        (e.ctrlKey || e.metaKey) &&
        e.key.toLowerCase() === "k" &&
        !controller.current &&
        !lock.current &&
        !document.querySelector("dialog")
      ) {
        e.preventDefault();
        start();
      }
    }
    window.addEventListener("keydown", key);
    const invited = () => {
      if (readInvite()) open("Group order");
    };
    window.addEventListener("hashchange", invited);
    return () => {
      clearInterval(timer);
      window.removeEventListener("hashchange", invited);
      window.removeEventListener("expired", expire);
      window.removeEventListener("keydown", key);
    };
  }, []);
  useEffect(() => {
    if (!profile) return;
    const abort = new AbortController();
    let v: number | undefined;
    async function listen() {
      while (!abort.signal.aborted) {
        try {
          await stream("/live", abort.signal, (event, data) => {
            if (event === "expired") reset();
            if (event === "snapshot") {
              offset.current = Date.parse(data.server_time) - Date.now();
              tick(Date.now() + offset.current);
              O(true);
              C(data.cart);
              U(data.orders);
              if (v !== undefined && v !== data.profile_version)
                api<Profile>("/profile")
                  .then(P)
                  .catch((e) => E(message(e)));
              v = data.profile_version;
            }
          });
        } catch {
          if (abort.signal.aborted) return;
        }
        O(false);
        await new Promise((r) => setTimeout(r, 2200));
      }
    }
    listen();
    return () => abort.abort();
  }, [!!profile]);
  useEffect(() => {
    if (!profile) return;
    let valid = true;
    L(true);
    api<{ restaurants: Restaurant[] }>("/restaurants?limit=20&open_only=false")
      .then((v) => {
        if (valid) R(v.restaurants);
      })
      .catch((e) => E(message(e)))
      .finally(() => valid && L(false));
    return () => {
      valid = false;
    };
  }, [profile, indiaHour]);
  useEffect(() => {
    const el = scroll.current;
    if (!el) return;
    if (prepend.current) {
      const { height, top } = prepend.current;
      prepend.current = null;
      el.scrollTop = top + (el.scrollHeight - height);
    } else {
      el.scrollTop = messages.length ? el.scrollHeight : 0;
    }
  }, [messages]);
  async function send(text: string, decision?: boolean) {
    if (busy || lock.current || (!approval && decision !== undefined)) return;
    close();
    const abort = new AbortController();
    controller.current = abort;
    W(true);
    const base = [...messages, { reply: text, user: true }];
    let pending: Reply = { reply: "", tools: [], pending: true };
    const display = () => A([...base, { ...pending }]);
    display();
    try {
      const body =
        decision === undefined
          ? { thread_id: thread || null, message: text }
          : {
              thread_id: thread,
              decision: decision ? "approve" : "decline",
              approval_id: approval!.id,
            };
      await stream(
        "/chat/stream",
        abort.signal,
        (event, data) => {
          if (event === "thread") setThread(data.thread_id);
          if (event === "tool_start") pending.tools!.push(data);
          if (event === "tool_result" || event === "tool_error")
            pending.tools![pending.tools!.length - 1] = data;
          if (event === "text") pending.reply += data.text;
          if (event === "error") throw Error(data.message);
          if (event === "done") {
            pending = data;
            if (data.preview || data.cart) C(data.preview || data.cart);
            if (data.order) {
              U((old) => [
                data.order,
                ...old.filter((o) => o.order_id !== data.order.order_id),
              ]);
              if (
                data.tools.some(
                  (t: { name: string }) => t.name === "place_order",
                )
              )
                C(empty);
            }
          }
          display();
        },
        body,
      );
      if (pending.pending) throw Error("Reply interrupted");
    } catch (e) {
      const detail =
        !abort.signal.aborted && e instanceof Error && e.message
          ? ` (${e.message})`
          : "";
      pending = {
        kind: "error",
        reply: `Response stopped${detail}. Check your cart and orders before retrying.`,
        tools: pending.tools?.filter((t) => t.elapsed_ms !== undefined),
      };
      display();
    } finally {
      controller.current = null;
      W(false);
      refresh().catch((e) => E(message(e)));
    }
  }
  const browse = () => {
    S(undefined);
    open("Restaurants");
  };
  function showMenu(id: string, line?: Line) {
    work(async () => {
      const data = await api<{ restaurant: Restaurant; dishes: Dish[] }>(
        "/restaurants/" + id + "/menu",
      );
      S(line);
      M(data.restaurant);
      I(
        data.dishes
          .filter((d) => d.id !== line?.dish_id)
          .map((d) => ({
            ...d,
            restaurant: data.restaurant.name,
            cuisine: data.restaurant.cuisine,
          })),
      );
      open("Menu");
    });
  }
  const actions: FoodActions = {
    saved: hearts,
    blocked: busy || working,
    swap: !!swap,
    add: (d) =>
      work(async () => {
        const payload = { dish_id: d.id, expected_version: cart.version };
        const result = await api<Cart>(
          "/cart/items" + (swap ? "/" + swap.dish_id : ""),
          swap ? "PUT" : "POST",
          payload,
        );
        C(result);
        S(undefined);
        open(matchMedia("(max-width: 1040px)").matches ? "Your cart" : "");
      }),
    save: (d) => {
      const ids = hearts.includes(d.id)
        ? hearts.filter((i) => i !== d.id)
        : [...hearts, d.id];
      save(ids);
      store.setItem("hearts", JSON.stringify(ids));
    },
    details: (d) => {
      D(d);
      prev(panel);
      open("Dish details");
    },
    openMenu: (id) => showMenu(id, swap),
  };
  function edit(item: Line, act: string) {
    if (act === "swap") return showMenu(cart.restaurant_id!, item);
    work(async () => {
      const remove = act === "remove";
      C(
        await api<Cart>(
          "/cart/items/" +
            item.dish_id +
            (remove ? "?expected_version=" + cart.version : ""),
          remove ? "DELETE" : "PATCH",
          remove
            ? undefined
            : {
                quantity: item.quantity + (act === "plus" ? 1 : -1),
                expected_version: cart.version,
              },
        ),
      );
    });
  }
  function account(data: Record<string, unknown>) {
    work(async () => {
      if (panel === "Profile" || panel === "Delivery city") {
        const updated = await api<Profile>("/profile", "PUT", data);
        try {
          C(await api<Cart>("/cart"));
        } finally {
          P(updated);
          R([]);
          start();
          if (store.getItem("joining")) open("Group order");
        }
      } else {
        const auth = await api<{ token: string }>(
          panel === "Log in" ? "/auth/login" : "/auth/signup",
          "POST",
          data,
        );
        await api("/auth/logout", "POST");
        reset(auth.token);
      }
    });
  }
  function ordersPage() {
    moreOrders([]);
    endOrders(false);
    open("My orders");
  }
  function view(o: Order) {
    track(o);
    open("Track order");
  }
  if (fatal || !profile)
    return (
      <div className="loading">
        <img src="/genie.webp" alt="Genie" />
        {fatal ? (
          <>
            <p role="alert">{fatal}</p>
            <button className="primary" onClick={() => location.reload()}>
              Try again
            </button>
          </>
        ) : (
          <div role="status" className="stack center">
            <LoaderCircle className="spin" aria-hidden="true" />
            <small>{startup}</small>
          </div>
        )}
      </div>
    );
  const n = count(cart),
    current = selected && byId(selected);
  const sidebar = (
    <>
      <div className="brand">
        <span>
          <Sparkles fill="currentColor" size={23} />
        </span>
        Twiggy <strong>Genie</strong>
      </div>
      <button
        className="primary new"
        onClick={start}
        disabled={busy || working}
      >
        <Plus />
        New chat<kbd>Ctrl K</kbd>
      </button>
      <nav aria-label="Primary">
        <button onClick={browse}>
          <Compass />
          Explore restaurants
        </button>
        <button onClick={ordersPage}>
          <ReceiptText />
          My orders
          {orders.some(active) && <i className="dot" aria-hidden="true" />}
        </button>
        <button onClick={() => open("Saved dishes")}>
          <Heart />
          Saved dishes
        </button>
        <button disabled={busy || working} onClick={() => open("Group order")}>
          <UsersRound />
          Group order
        </button>
      </nav>
      <div className="recent">
        <h4>Recent chats</h4>
        {threads.length ? (
          threads.map((t) => (
            <button
              key={t.thread_id}
              className={thread === t.thread_id ? "chosen" : ""}
              aria-current={thread === t.thread_id ? "true" : undefined}
              disabled={busy || working}
              onClick={() => work(() => load(t.thread_id))}
            >
              <MessageSquare size={16} />
              <span>{t.title}</span>
            </button>
          ))
        ) : (
          <p>New conversations will appear here.</p>
        )}
      </div>
      <div className="sidefoot">
        <button onClick={() => open("Settings")}>
          <Settings2 />
          Settings
        </button>
        <button
          className="identity"
          onClick={() => open(profile.email ? "Profile" : "Log in")}
        >
          <span className="avatar">
            {profile.name ? (
              profile.name.slice(0, 1).toUpperCase()
            ) : (
              <UserRound size={20} />
            )}
          </span>
          <div className="grow">
            <b>{profile.name || "Guest"}</b>
            <small>
              {profile.email ? "View profile" : "Log in or sign up"}
            </small>
          </div>
          <ChevronRight size={16} />
        </button>
      </div>
    </>
  );
  const cartView = (
    <CartPanel
      cart={cart}
      close={panel === "Your cart" ? close : undefined}
      browse={browse}
      locked={busy || working}
      edit={edit}
      checkout={() => {
        if (approval) {
          close();
          if (scroll.current)
            scroll.current.scrollTop = scroll.current.scrollHeight;
        } else send("Checkout");
      }}
      restaurant={name(cart.restaurant_id)}
      previewing={!!approval}
    />
  );
  const alert = error && (
    <div role="alert" className="alert">
      {error}
      <button aria-label="Dismiss error" onClick={() => E("")}>
        <X size={17} />
      </button>
    </div>
  );
  return (
    <div className={"shell " + (collapsed ? "collapsed" : "")}>
      <aside className="sidebar">{sidebar}</aside>
      <main>
        <header className="bar">
          <button
            className="icon desktop"
            aria-label="Toggle sidebar"
            aria-expanded={!collapsed}
            onClick={() => collapse(!collapsed)}
          >
            <PanelLeft />
          </button>
          <button
            className="icon mobile"
            aria-label="Open navigation"
            onClick={() => open("Navigation")}
          >
            <Menu />
          </button>
          <button className="location" onClick={() => open("Delivery city")}>
            <MapPin size={17} />
            {profile.city}
            <ChevronDown size={15} />
          </button>
          <div className="grow" />
          {orders.some(active) ? (
            <button
              className="live"
              title={
                online ? "Live updates connected" : "Reconnecting live updates…"
              }
              onClick={() => view(orders.find(active)!)}
            >
              <i className={online ? "dot" : "dot off"} aria-hidden="true" />
              Track order
            </button>
          ) : (
            <span className="live">
              <i className={online ? "dot" : "dot off"} aria-hidden="true" />
              {online ? "Genie online" : "Connecting…"}
            </span>
          )}
          <button
            className="icon carttoggle"
            aria-label="Open cart"
            onClick={() => open("Your cart")}
          >
            <ShoppingBag />
            {n > 0 && <span>{n}</span>}
          </button>
        </header>
        {!panel && alert}
        <div className="scroll" ref={scroll}>
          {!messages.length ? (
            <Welcome
              a={actions}
              send={send}
              loading={loading}
              meal={mealTime(now).name}
              dishes={picks(rows, round, mealTime(now).order)}
              shuffle={() => shuffle((round + 1) % 3)}
              profile={() => open("Profile")}
            />
          ) : (
            <section className="conversation" aria-label="Conversation">
              {messages[0].turn! > 1 && (
                <button
                  className="link center"
                  disabled={busy || working}
                  onClick={() => work(() => load(thread, messages[0].turn))}
                >
                  Load earlier messages
                </button>
              )}
              {messages.map((m, i) => (
                <Message
                  key={i}
                  m={m}
                  a={actions}
                  expand={expanded}
                  canApprove={m === last && !!approval && !busy}
                  approve={(yes) =>
                    send(yes ? "Approve order" : "Decline order", yes)
                  }
                  order={m.order && byId(m.order)}
                  name={name(m.order?.restaurant_id || null)}
                  track={view}
                />
              ))}
            </section>
          )}
        </div>
        <Composer
          key={thread || "empty"}
          send={send}
          busy={busy}
          stop={() => controller.current?.abort()}
          profile={() => open("Profile")}
        />
      </main>
      <aside className="right">{cartView}</aside>
      {panel && (
        <Dialog
          title={
            panel === "Menu"
              ? swap
                ? "Replace " + swap.name
                : menu!.name
              : panel
          }
          close={close}
          key={panel}
        >
          {alert}
          {panel === "Navigation" && (
            <div className="mobilemenu">{sidebar}</div>
          )}
          {panel === "Your cart" && cartView}
          {panel === "Group order" && (
            <GroupPanel
              restaurants={rows}
              profile={profile}
              preferences={() => open("Profile")}
              complete={(cart) => {
                C(cart);
                start();
                open("Your cart");
              }}
            />
          )}
          {panel === "Delivery city" && (
            <>
              <p>
                Changing cities starts a new chat and clears saved coordinates.
                Check your address in Profile before ordering.
              </p>
              <City
                city={profile.city}
                working={working}
                select={(city) => {
                  if (city === profile.city) return close();
                  const { email, ...data } = profile;
                  account({ ...data, city, lat: null, lng: null });
                }}
              />
            </>
          )}
          {["Log in", "Create account", "Profile"].includes(panel) && (
            <Account
              working={working}
              profile={profile}
              mode={panel}
              submit={account}
              auth={open}
            />
          )}
          {panel === "Settings" && (
            <div className="stack">
              <button className="row" onClick={() => open("Profile")}>
                <UserRound />
                Profile & food preferences
                <ChevronRight />
              </button>
              <label className="row">
                <input
                  type="checkbox"
                  checked={expanded}
                  onChange={(e) => {
                    expand(e.target.checked);
                    store.setItem("expand", e.target.checked ? "yes" : "no");
                  }}
                />
                Expand tool traces by default
              </label>
              <div className="mutedbox">
                <b>
                  <ShieldCheck size={16} /> Simulation mode
                </b>
                <p>
                  No real payments or deliveries. Review your food preferences
                  and allergens before ordering.
                </p>
              </div>
              {profile.email ? (
                <button
                  className="outline"
                  disabled={working}
                  onClick={() =>
                    work(async () => {
                      await api("/auth/logout", "POST");
                      reset();
                    })
                  }
                >
                  <LogOut size={17} />
                  Log out
                </button>
              ) : (
                <button
                  className="primary"
                  onClick={() => open("Create account")}
                >
                  Create account
                </button>
              )}
            </div>
          )}
          {["Restaurants", "Menu", "Saved dishes"].includes(panel) && (
            <Browse
              a={actions}
              rows={rows}
              menu={panel === "Menu" ? menu : undefined}
              items={
                panel === "Menu"
                  ? items
                  : panel === "Saved dishes"
                    ? catalog.filter((d) => hearts.includes(d.id))
                    : undefined
              }
              back={browse}
              onlySaved={panel === "Saved dishes"}
            />
          )}
          {panel === "Dish details" && dish && (
            <>
              {previous && (
                <button className="link back" onClick={() => open(previous)}>
                  <ArrowLeft size={15} />
                  Back
                </button>
              )}
              <Details d={dish} a={actions} />
            </>
          )}
          {panel === "My orders" && (
            <div className="stack">
              {!orders.length && (
                <div className="empty">
                  <ReceiptText />
                  <h3>No orders yet</h3>
                  <button className="outline" onClick={browse}>
                    Browse restaurants
                  </button>
                </div>
              )}
              {[
                ...orders,
                ...older.filter(
                  (o) => !orders.some((r) => r.order_id === o.order_id),
                ),
              ].map((o) => (
                <OrderCard
                  key={o.order_id}
                  o={o}
                  name={name(o.restaurant_id)}
                  show={() => view(o)}
                />
              ))}
              {orders.length === 20 && !end && (
                <button
                  className="link"
                  disabled={busy || working}
                  onClick={() =>
                    work(async () => {
                      const page = await api<Order[]>(
                        "/orders?offset=" + (20 + older.length),
                      );
                      moreOrders([...older, ...page]);
                      endOrders(page.length < 20);
                    })
                  }
                >
                  Older orders
                </button>
              )}
            </div>
          )}
          {panel === "Track order" && current && (
            <Tracking
              order={current}
              name={name(current.restaurant_id)}
              cancel={() => open("Cancel order")}
            />
          )}
          {panel === "Cancel order" && current && (
            <div className="stack">
              <p>
                Cancel this order from{" "}
                {name(current.restaurant_id) || current.restaurant_id}?
              </p>
              <div className="buttons">
                <button className="outline" onClick={() => view(current)}>
                  Keep order
                </button>
                <button
                  className="primary danger"
                  disabled={working}
                  onClick={() =>
                    work(async () => {
                      const updated = await api<Order>(
                        "/orders/" + current.order_id + "/cancel",
                        "POST",
                      );
                      U((old) =>
                        old.map((o) =>
                          o.order_id === updated.order_id ? updated : o,
                        ),
                      );
                      view(updated);
                    })
                  }
                >
                  Yes, cancel
                </button>
              </div>
            </div>
          )}
        </Dialog>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
