import { useState } from "react";
import {
  ChevronDown,
  Check,
  LoaderCircle,
  CircleAlert,
  Terminal,
  ArrowUp,
  SlidersHorizontal,
  Square,
  Sparkles,
  Shuffle,
  Clock3,
  Leaf,
  Flame,
} from "lucide-react";
import { type Reply, type Trace, type Order, type Dish, money } from "./api";
import { Cards, type FoodActions } from "./food";
import { Totals, OrderCard } from "./panels";
import { ReadAloud, useDictation } from "./voice";

function ToolTrace({ tools, expand }: { tools: Trace[]; expand: boolean }) {
  return (
    <details className="trace" open={expand || tools.some((t) => !!t.error)}>
      <summary>
        <Terminal size={16} aria-hidden="true" />
        {tools.length} tool {tools.length === 1 ? "call" : "calls"} ·{" "}
        {tools.some((t) => t.elapsed_ms === undefined)
          ? "Running"
          : tools.reduce((s, t) => s + (t.elapsed_ms || 0), 0) + " ms"}
        <ChevronDown size={15} aria-hidden="true" />
      </summary>
      {tools.map((t, i) => (
        <div className="call" key={i}>
          {t.error ? (
            <CircleAlert color="#be4626" aria-hidden="true" />
          ) : t.elapsed_ms === undefined ? (
            <LoaderCircle className="spin" aria-hidden="true" />
          ) : (
            <Check color="#128351" aria-hidden="true" />
          )}
          <div>
            <code>{t.name}</code>
            {t.arguments && Object.keys(t.arguments).length > 0 && (
              <small>
                {Object.entries(t.arguments)
                  .map(([k, v]) => k + " = " + v)
                  .join(" · ")}
              </small>
            )}
            {t.elapsed_ms !== undefined && (
              <small>
                {t.error || t.summary || "Completed"} · {t.elapsed_ms} ms
              </small>
            )}
          </div>
        </div>
      ))}
    </details>
  );
}
export function Message({
  m,
  a,
  approve,
  canApprove,
  expand,
  order,
  track,
  name,
}: {
  m: Reply;
  a: FoodActions;
  approve: (yes: boolean) => void;
  canApprove: boolean;
  expand: boolean;
  order?: Order;
  track: (o: Order) => void;
  name?: string;
}) {
  if (m.user) return <div className="userbubble">{m.reply}</div>;
  const high = m.approval?.stage === "high_value";
  return (
    <article className="answer">
      <div className="byline">
        <img alt="" src="/genie.webp" />
        Genie
        {m.pending && (
          <LoaderCircle className="spin" size={15} aria-hidden="true" />
        )}
        {!m.pending && m.reply && <ReadAloud text={m.reply} />}
      </div>
      {!!m.tools?.length && <ToolTrace tools={m.tools} expand={expand} />}
      {m.pending && !m.reply && (
        <small role="status">Working on your request…</small>
      )}
      {m.choices?.length ? (
        <>
          <p>
            {m.kind === "clarification"
              ? "Which dish would you like?"
              : "Here are my picks. Choose by number or add a dish."}
          </p>
          <Cards a={a} dishes={m.choices} />
        </>
      ) : m.approval && m.preview ? (
        <div className="quote">
          <h3>{high ? "Confirm high-value order" : "Review your order"}</h3>
          {m.preview.items.map((i) => (
            <div className="between" key={i.dish_id}>
              {i.quantity} × {i.name}
              <b>{money(i.line_total)}</b>
            </div>
          ))}
          <Totals cart={m.preview} />
          {canApprove ? (
            <>
              <p>
                {high
                  ? "This total exceeds ₹2,000. Please approve it a second time."
                  : m.preview.total > 2000
                    ? "This total needs two separate approvals."
                    : "Ready to place this simulated order?"}
              </p>
              <div className="buttons">
                <button className="outline" onClick={() => approve(false)}>
                  Decline
                </button>
                <button className="primary" onClick={() => approve(true)}>
                  {high
                    ? "Confirm high value"
                    : m.preview.total > 2000
                      ? "Approve total"
                      : "Place order"}{" "}
                  · {money(m.preview.total)}
                </button>
              </div>
              <small>
                Expires at{" "}
                {new Date(m.approval.expires_at).toLocaleTimeString()}
              </small>
            </>
          ) : (
            <small>Preview closed. Review the cart for a new quote.</small>
          )}
        </div>
      ) : order ? (
        <OrderCard o={order} name={name} show={() => track(order)} />
      ) : m.reply ? (
        <p className={m.kind === "error" ? "warning" : ""}>{m.reply}</p>
      ) : null}
    </article>
  );
}
export function Welcome({
  meal,
  dishes,
  shuffle,
  a,
  send,
  loading,
  profile,
}: {
  dishes: Dish[];
  meal: string;
  shuffle: () => void;
  a: FoodActions;
  send: (q: string) => void;
  loading: boolean;
  profile: () => void;
}) {
  return (
    <div className="welcome">
      <div className="intro">
        <img src="/genie.webp" alt="" className="genie" />
        <h1>
          What are you <em>craving?</em>
        </h1>
        <p>Tell me what you’re in the mood for. I’ll find your next meal.</p>
        <div className="prompts">
          {[
            [
              <Flame color="#ed7033" fill="#ffebe1" />,
              "Something spicy",
              "Find something spicy",
            ],
            [
              <Leaf color="#239369" fill="#dcf7ea" />,
              "Veg under ₹300",
              "Find vegetarian food under ₹300",
            ],
            [
              <Clock3 color="#7451db" />,
              "Under 30 min",
              "Find food that arrives within 30 minutes",
            ],
          ].map(([icon, label, prompt]) => (
            <button key={String(label)} onClick={() => send(String(prompt))}>
              {icon}
              {label}
            </button>
          ))}
        </div>
      </div>
      <div className="picks">
        <div className="between">
          <h2>
            <Sparkles size={19} fill="currentColor" />
            {dishes.length && !dishes.some((d) => d.available)
              ? "Menu preview"
              : meal + " picks"}
          </h2>
          {dishes.length === 3 && (
            <button className="link" onClick={shuffle}>
              <Shuffle size={16} />
              Shuffle
            </button>
          )}
        </div>
        {loading ? (
          <div role="status" className="center">
            <LoaderCircle className="spin" aria-hidden="true" /> Loading dishes…
          </div>
        ) : dishes.length ? (
          <>
            <Cards dishes={dishes} a={a} />
            {!dishes.some((d) => d.available) && (
              <small>
                Restaurants are closed right now. Browse the menu and check back
                during opening hours.
              </small>
            )}
          </>
        ) : (
          <div className="mutedbox">
            No dishes match your preferences.{" "}
            <button className="link" onClick={profile}>
              Review profile
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
export function Composer({
  send,
  busy,
  stop,
  profile,
}: {
  send: (q: string) => void;
  busy: boolean;
  stop: () => void;
  profile: () => void;
}) {
  const [text, set] = useState("");
  const mic = useDictation((s) =>
    set((v) => (v + " " + s).trim().slice(0, 1200)),
  );
  function submit() {
    if (text.trim() && !busy && !mic.listening) {
      mic.reset();
      send(text.trim());
      set("");
    }
  }
  return (
    <footer>
      {mic.bar}
      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <button
          type="button"
          className="icon"
          title="Food preferences"
          aria-label="Food preferences"
          onClick={profile}
        >
          <SlidersHorizontal />
        </button>
        <textarea
          rows={1}
          maxLength={1200}
          placeholder="Ask Genie to find a dish…"
          aria-label="Message Genie"
          value={text}
          onChange={(e) => set(e.target.value)}
          onKeyDown={(e) => {
            if (
              e.key === "Enter" &&
              !e.shiftKey &&
              !e.nativeEvent.isComposing
            ) {
              e.preventDefault();
              submit();
            }
          }}
        />
        <button
          type="button"
          className="icon"
          disabled={busy && !mic.listening}
          onClick={mic.toggle}
          aria-pressed={mic.listening}
          aria-label={mic.listening ? "Stop listening" : "Dictate message"}
        >
          {mic.icon}
        </button>
        {busy ? (
          <button
            key="stop"
            type="button"
            className="send"
            onClick={stop}
            aria-label="Stop response"
          >
            <Square size={16} fill="currentColor" />
          </button>
        ) : (
          <button
            key="send"
            className="send"
            disabled={!text.trim() || mic.listening}
            aria-label="Send message"
          >
            <ArrowUp size={22} />
          </button>
        )}
      </form>
      <small>
        Simulated orders · Images are illustrative · Check allergens before
        ordering
      </small>
    </footer>
  );
}
