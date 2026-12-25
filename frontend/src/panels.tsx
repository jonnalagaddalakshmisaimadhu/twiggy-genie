import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  ArrowRight,
  ArrowLeftRight,
  Check,
  ChevronRight,
  Clock3,
  Minus,
  Plus,
  Trash2,
  X,
  ShoppingBag,
  ReceiptText,
  MapPin,
} from "lucide-react";
import {
  money,
  count,
  date,
  human,
  api,
  type Profile,
  type Cart,
  type Line,
  type Order,
} from "./api";
import { Photo } from "./food";
export function Dialog({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <section>
        <header className="between">
          <h2>{title}</h2>
          <button className="icon" aria-label="Close" onClick={close}>
            <X />
          </button>
        </header>
        {children}
      </section>
    </dialog>
  );
}
export const cities = [
  "Bengaluru",
  "Mumbai",
  "Delhi",
  "Pune",
  "Hyderabad",
  "Chennai",
];
export function Account({
  profile,
  mode,
  submit,
  auth,
  working,
}: {
  profile: Profile;
  mode: string;
  submit: (data: Record<string, unknown>) => void;
  auth: (mode: string) => void;
  working: boolean;
}) {
  const login = mode === "Log in",
    edit = mode === "Profile";
  const [diet, setDiet] = useState(profile.diet);
  return (
    <form
      className="stack"
      onSubmit={(e) => {
        e.preventDefault();
        const fields = new FormData(e.currentTarget);
        const data: Record<string, unknown> = Object.fromEntries(fields);
        if (!login) {
          data.allergens = fields.getAll("allergens");
          data.budget = data.budget === "" ? null : Number(data.budget);
          if (edit && data.city === profile.city) {
            data.lat = profile.lat;
            data.lng = profile.lng;
          }
          if (!data.name) data.name = null;
          if (!data.address) data.address = null;
        }
        submit(data);
      }}
    >
      {edit && <p>{profile.email || "Guest session · Orders are simulated"}</p>}
      {!login && (
        <label>
          Name
          <input
            name="name"
            placeholder="Your name"
            maxLength={100}
            required={!edit}
            defaultValue={profile.name || ""}
          />
        </label>
      )}
      {!edit && (
        <>
          <label>
            Email
            <input name="email" type="email" autoComplete="email" required />
          </label>
          <label>
            Password
            <input
              name="password"
              type="password"
              autoComplete={login ? "current-password" : "new-password"}
              required
              minLength={10}
              maxLength={128}
              placeholder="At least 10 characters"
            />
          </label>
        </>
      )}
      {!login && (
        <>
          <div className="fields">
            <label>
              Delivery city
              <select name="city" defaultValue={profile.city}>
                {cities.map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </select>
            </label>
            <label>
              Budget (₹)
              <input
                name="budget"
                type="number"
                min={0}
                max={10000000}
                placeholder="No limit"
                defaultValue={profile.budget ?? ""}
              />
            </label>
          </div>
          <label>
            Delivery address
            <input
              name="address"
              required={!edit}
              maxLength={500}
              defaultValue={profile.address || ""}
              placeholder="House, street and area"
            />
          </label>
          <label>
            Diet
            <select
              name="diet"
              value={diet}
              onChange={(e) => setDiet(e.target.value)}
            >
              <option value="nonveg">All foods</option>
              <option value="veg">Vegetarian</option>
              <option value="jain">Jain</option>
              <option value="eggetarian">Eggetarian</option>
            </select>
          </label>
          <fieldset>
            <legend>Allergies</legend>
            <div className="choices">
              {[
                "peanut",
                "tree_nut",
                "gluten",
                "dairy",
                "egg",
                "shellfish",
                "soy",
              ].map((k) => (
                <label key={k}>
                  <input
                    name="allergens"
                    type="checkbox"
                    value={k}
                    defaultChecked={profile.allergens.includes(k)}
                  />
                  {human(k)}
                </label>
              ))}
            </div>
          </fieldset>
        </>
      )}
      <button disabled={working} className="primary">
        {edit ? "Save profile" : mode}
      </button>
      {(!edit || !profile.email) && (
        <button
          type="button"
          className="link center"
          onClick={() => auth(login ? "Create account" : "Log in")}
        >
          {login
            ? "New to Twiggy? Create account"
            : "Already have an account? Log in"}
        </button>
      )}
      {!edit && (
        <small>
          Signing in switches accounts. Your guest cart and chats stay with your
          guest session.
        </small>
      )}
    </form>
  );
}
export function Totals({ cart: c }: { cart: Cart }) {
  return (
    <div className="totals">
      <div>
        <span>Subtotal</span>
        {money(c.subtotal)}
      </div>
      <div>
        <span>Delivery fee</span>
        {money(c.fees)}
      </div>
      <div>
        <span>
          <Clock3 size={15} />
          Estimated arrival
        </span>
        {c.eta_minutes !== null ? c.eta_minutes + " min" : "—"}
      </div>
      <div className="total">
        Total<b>{money(c.total)}</b>
      </div>
    </div>
  );
}
export function CartPanel({
  cart,
  close,
  edit,
  checkout,
  browse,
  locked,
  restaurant,
  previewing,
}: {
  cart: Cart;
  close?: () => void;
  edit: (item: Line, act: string) => void;
  checkout: () => void;
  browse: () => void;
  locked: boolean;
  restaurant?: string;
  previewing: boolean;
}) {
  const n = count(cart);
  return (
    <div className="cartpanel">
      {!close && (
        <div className="carthead">
          <ShoppingBag size={21} />
          <h2>Your cart</h2>
          <span className="badge">{n}</span>
        </div>
      )}
      {!n ? (
        <div className="empty emptycart">
          <img alt="" src="/basket.webp" />
          <h3>Your cart is empty</h3>
          <p>Add dishes from your chat or explore nearby restaurants.</p>
          <button className="outline" onClick={browse}>
            Browse restaurants <ArrowRight size={15} />
          </button>
        </div>
      ) : (
        <>
          <div className="cartbody">
            <h3>{restaurant || cart.restaurant_id}</h3>
            {cart.items.map((i) => (
              <div className="line" key={i.dish_id}>
                <div className="thumb">
                  <Photo name={i.name} />
                </div>
                <div className="grow">
                  <div className="between">
                    <b>{i.name}</b>
                    <b>{money(i.line_total)}</b>
                  </div>
                  <div className="between control">
                    <div className="stepper">
                      <button
                        disabled={locked || i.quantity === 1}
                        aria-label="Decrease quantity"
                        onClick={() => edit(i, "minus")}
                      >
                        <Minus />
                      </button>
                      {i.quantity}
                      <button
                        disabled={locked}
                        aria-label="Increase quantity"
                        onClick={() => edit(i, "plus")}
                      >
                        <Plus />
                      </button>
                    </div>
                    <button
                      disabled={locked}
                      aria-label="Replace item"
                      className="icon"
                      onClick={() => edit(i, "swap")}
                    >
                      <ArrowLeftRight />
                    </button>
                    <button
                      disabled={locked}
                      aria-label="Remove item"
                      className="icon"
                      onClick={() => edit(i, "remove")}
                    >
                      <Trash2 />
                    </button>
                  </div>
                </div>
              </div>
            ))}
            {cart.issues.length > 0 && (
              <p className="warning">{cart.issues.map(human).join(" · ")}</p>
            )}
            {cart.budget !== null && (
              <small>Active budget · {money(cart.budget)}</small>
            )}
          </div>
          <Totals cart={cart} />
          <button
            className="primary"
            disabled={locked || !!cart.issues.length}
            onClick={checkout}
          >
            {previewing ? "View approval" : "Review order"}{" "}
            <ArrowRight size={17} />
          </button>
          <small className="center">
            You’ll confirm before placing an order.
          </small>
        </>
      )}
    </div>
  );
}
export const active = (o: Order) =>
  !["DELIVERED", "CANCELLED"].includes(o.status);
export function OrderCard({
  o,
  show,
  name,
}: {
  o: Order;
  show: () => void;
  name?: string;
}) {
  return (
    <button className="orderrow" onClick={show}>
      <ReceiptText />
      <div className="grow">
        <b>
          {name || o.restaurant_id} · {money(o.total)}
        </b>
        <small>{date(o.created_at)}</small>
        <span className={"status " + (active(o) ? "active" : "")}>
          {human(o.status)}
        </span>
      </div>
      <ChevronRight />
    </button>
  );
}
export function Tracking({
  order,
  name,
  cancel,
}: {
  order: Order;
  name?: string;
  cancel: () => void;
}) {
  const [detail, set] = useState<Order>();
  const [failed, fail] = useState(false);
  useEffect(() => {
    let ok = true;
    api<Order>("/orders/" + order.order_id)
      .then((o) => ok && set(o))
      .catch(() => ok && fail(true));
    return () => {
      ok = false;
    };
  }, [order.status, order.order_id]);
  return (
    <div className="stack">
      <div className="mutedbox">
        <h3>{name || order.restaurant_id}</h3>
        <p>
          {human(order.status)} · {money(order.total)}
        </p>
        <small>{order.order_id}</small>
      </div>
      {failed ? (
        <p role="alert">
          Couldn’t load order details. Reopen this order to retry.
        </p>
      ) : !detail ? (
        <p role="status">Loading timeline…</p>
      ) : (
        <>
          <ol className="timeline">
            {(order.status === "CANCELLED"
              ? detail.events!.map((e) => e.status)
              : [
                  "PLACED",
                  "ACCEPTED",
                  "PREPARING",
                  "OUT_FOR_DELIVERY",
                  "DELIVERED",
                ]
            ).map((s) => {
              const at = detail.events!.find((e) => e.status === s)?.at;
              return (
                <li
                  key={s}
                  className={at ? "reached" : ""}
                  aria-current={s === order.status ? "step" : undefined}
                >
                  <span>{at ? <Check aria-hidden="true" /> : null}</span>
                  {human(s)}
                  {at && <small>{date(at)}</small>}
                </li>
              );
            })}
          </ol>
          {detail.items!.map((i) => (
            <div className="between" key={i.dish_id}>
              {i.quantity} × {i.name}
              <b>{money(i.quantity * i.price)}</b>
            </div>
          ))}
          <small>
            Includes {money(detail.fees)} delivery · Simulated order
          </small>
          {["PLACED", "ACCEPTED"].includes(order.status) && (
            <button className="outline danger" onClick={cancel}>
              Cancel order
            </button>
          )}
        </>
      )}
    </div>
  );
}
export function City({
  select,
  city,
  working,
}: {
  select: (c: string) => void;
  city: string;
  working?: boolean;
}) {
  return (
    <div className="stack">
      {cities.map((c) => (
        <button
          className="row"
          key={c}
          disabled={working}
          onClick={() => select(c)}
        >
          <MapPin />
          <b className="grow">{c}</b>
          {c === city && <Check aria-hidden="true" />}
        </button>
      ))}
    </div>
  );
}
