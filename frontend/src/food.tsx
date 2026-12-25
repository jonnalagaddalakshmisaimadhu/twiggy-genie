import { useState } from "react";
import {
  Clock3,
  Heart,
  Plus,
  Star,
  Utensils,
  ChevronRight,
  Search,
  ArrowLeft,
  Flame,
  Leaf,
} from "lucide-react";
import { art, money, human, type Dish, type Restaurant } from "./api";

export type FoodActions = {
  add: (dish: Dish) => void;
  details: (dish: Dish) => void;
  openMenu: (id: string) => void;
  save: (dish: Dish) => void;
  saved: string[];
  blocked: boolean;
  swap?: boolean;
};
export function Photo({ name }: { name: string }) {
  const i = art(name);
  return i < 0 ? (
    <span className="fallback">
      <Utensils size={26} />
    </span>
  ) : (
    <img alt="" className="foodpic" src={"/food" + i + ".webp"} />
  );
}
export function Diet({ dish: d }: { dish: Dish }) {
  return (
    <span
      role="img"
      aria-label={human(d.veg_type)}
      title={human(d.veg_type)}
      className={"diet " + d.veg_type}
    />
  );
}
export function Rating({ n }: { n: number }) {
  return (
    <span className="rating">
      <Star size={12} fill="currentColor" />
      {n.toFixed(1)}
    </span>
  );
}
function Save({ d, a, inline }: { d: Dish; a: FoodActions; inline?: boolean }) {
  const selected = a.saved.includes(d.id);
  return (
    <button
      aria-label={(selected ? "Unsave " : "Save ") + d.name}
      className={
        "circle heart " +
        (selected ? "selected " : "") +
        (inline ? "inline-save" : "")
      }
      onClick={() => a.save(d)}
      aria-pressed={selected}
    >
      <Heart size={17} fill={selected ? "currentColor" : "none"} />
    </button>
  );
}
export function Cards({ dishes, a }: { dishes: Dish[]; a: FoodActions }) {
  return (
    <div className="cards">
      {dishes.map((d) => (
        <article className="dish" key={d.id}>
          <button
            className="dishface"
            onClick={() => a.details(d)}
            aria-label={"Details for " + d.name}
          >
            <div className="picture">
              <Photo name={d.name} />
              <Rating n={d.rating} />
            </div>
            <div className="dishtext">
              <strong>
                <Diet dish={d} />
                {d.name}
              </strong>
              <small>{d.restaurant}</small>
            </div>
          </button>
          <Save d={d} a={a} />
          <div className="price">
            <b>{money(d.price)}</b>
            <small>
              <Clock3 size={13} />
              {d.available ? d.eta_minutes + " min" : "Closed"}
            </small>
            <button
              aria-label={"Add " + d.name}
              className="plus"
              onClick={() => a.add(d)}
              disabled={!d.available || a.blocked}
            >
              <Plus size={18} />
            </button>
          </div>
        </article>
      ))}
    </div>
  );
}
export function Details({ d, a }: { d: Dish; a: FoodActions }) {
  return (
    <div className="detail stack">
      {art(d.name) >= 0 && (
        <div className="largepic">
          <Photo name={d.name} />
          <small>Illustrative image</small>
          <Save d={d} a={a} />
        </div>
      )}
      <button className="link" onClick={() => a.openMenu(d.restaurant_id)}>
        {d.restaurant} <ChevronRight size={15} />
      </button>
      <div className="between">
        <h2>
          <Diet dish={d} />
          {d.name}
        </h2>
        <div className="between">
          <h2>{money(d.price)}</h2>
          {art(d.name) < 0 && <Save d={d} a={a} inline />}
        </div>
      </div>
      <div className="attrs">
        <Rating n={d.rating} />
        <span>
          <Clock3 />
          {d.eta_minutes} min
        </span>
        <span>
          <Flame />
          Spice {d.spice_level}/5
        </span>
      </div>
      <div className="mutedbox">
        <b>
          {d.cuisine ? d.cuisine + " · " : ""}
          {human(d.veg_type)} {d.jain_friendly ? " · Jain friendly" : ""}
        </b>
        <p>
          Declared allergens ·{" "}
          {d.allergens.map(human).join(", ") || "None listed"}
        </p>
        <small>Catalog information cannot rule out cross-contact.</small>
      </div>
      {(!d.available || d.eligible === false) && (
        <p>{human(d.restriction || "Unavailable right now")}</p>
      )}
      <button
        className="primary"
        disabled={!d.available || d.eligible === false || a.blocked}
        onClick={() => a.add(d)}
      >
        {a.swap ? "Replace item" : "Add to cart"} · {money(d.price)}
      </button>
    </div>
  );
}
export function Browse({
  rows,
  a,
  menu,
  items,
  back,
  onlySaved,
}: {
  rows: Restaurant[];
  a: FoodActions;
  menu?: Restaurant;
  items?: Dish[];
  back: () => void;
  onlySaved: boolean;
}) {
  const [q, Q] = useState("");
  const matches = (s: string) =>
    s.toLowerCase().includes(q.trim().toLowerCase());
  const filtered = items?.filter((d) => matches(d.name + " " + d.restaurant));
  const list = rows.filter(
    (r) =>
      matches(r.name + " " + r.cuisine) ||
      r.matching_dishes.some((d) => matches(d.name)),
  );
  return (
    <div className="stack">
      {menu && (
        <>
          <button className="link back" onClick={back}>
            <ArrowLeft size={15} />
            All restaurants
          </button>
          <div className="between">
            <b>
              {menu.cuisine} · {menu.open_hours}
            </b>
            <Rating n={menu.rating} />
          </div>
        </>
      )}
      <label className="field search">
        <Search size={18} aria-hidden="true" />
        <input
          aria-label={
            items ? "Search dishes" : "Search restaurants, cuisines or dishes"
          }
          placeholder={
            items ? "Search dishes" : "Search restaurants, cuisines or dishes"
          }
          value={q}
          onChange={(e) => Q(e.target.value)}
        />
      </label>
      {filtered
        ? filtered.map((d) => (
            <div className="row" key={d.id}>
              <button className="foodrow" onClick={() => a.details(d)}>
                <div className="thumb">
                  <Photo name={d.name} />
                </div>
                <div>
                  <b>
                    <Diet dish={d} />
                    {d.name}
                  </b>
                  <small>
                    {money(d.price)} · {d.eta_minutes} min · Spice{" "}
                    {d.spice_level}/5
                  </small>
                  <small>
                    {d.available && d.eligible !== false
                      ? d.allergens.length
                        ? "Contains " + d.allergens.map(human).join(", ")
                        : "No listed allergens"
                      : human(d.restriction || "Unavailable")}
                  </small>
                </div>
              </button>
              <button
                className="plus"
                aria-label={(a.swap ? "Replace with " : "Add ") + d.name}
                disabled={!d.available || d.eligible === false || a.blocked}
                onClick={() => a.add(d)}
              >
                {a.swap ? "Swap" : <Plus size={18} />}
              </button>
            </div>
          ))
        : list.map((r) => (
            <button className="row" key={r.id} onClick={() => a.openMenu(r.id)}>
              <div className="thumb">
                <Photo
                  name={
                    r.matching_dishes.find((d) => art(d.name) >= 0)?.name || ""
                  }
                />
              </div>
              <div className="grow">
                <b>{r.name}</b>
                <small>
                  {r.cuisine} · {r.is_open ? r.eta_minutes + " min" : "Closed"}
                </small>
              </div>
              <Rating n={r.rating} />
              <ChevronRight size={18} />
            </button>
          ))}
      {!(filtered || list).length && (
        <div className="empty">
          <Leaf />
          <h3>{onlySaved && !q ? "No saved matches" : "No matches"}</h3>
          <p>
            {onlySaved
              ? "Tap a heart to save a dish on this device. Saved results follow your current filters."
              : "Try a different search or check your dietary preferences."}
          </p>
        </div>
      )}
      <small>Images are illustrative. Open a dish to check allergens.</small>
    </div>
  );
}
