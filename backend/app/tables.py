"""Core schema. All money is in integer paise and timestamps are timezone-aware."""

from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy import CheckConstraint as Check
from sqlalchemy import Column as Col
from sqlalchemy import ForeignKey as FK
from sqlalchemy.dialects.postgresql import ARRAY, JSONB

metadata = sa.MetaData(
    naming_convention={
        "ix": "ix_%(table_name)s_%(column_0_name)s",
        "fk": "fk_%(table_name)s_%(column_0_N_name)s",
        "pk": "pk_%(table_name)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    }
)
timestamp = sa.DateTime(timezone=True)


def identifier():
    return Col("id", sa.Uuid, primary_key=True, default=uuid4)


def created():
    return Col("created_at", timestamp, nullable=False, server_default=sa.func.now())


def owner():
    return Col("user_id", FK("users.id"), nullable=False, index=True)


users = sa.Table(
    "users",
    metadata,
    identifier(),
    created(),
    Col("email", sa.Text, unique=True),
    Col("password_hash", sa.Text),
    Col("name", sa.Text),
    Col("address", sa.Text),
    Col("city", sa.Text, nullable=False),
    Col("lat", sa.Float),
    Col("lng", sa.Float),
    Col("diet", sa.Text, nullable=False),
    Col("allergens", ARRAY(sa.Text), nullable=False),
    Col("budget", sa.Integer),
    Col("profile_version", sa.Integer, nullable=False, server_default="1"),
    Check("(email IS NULL) = (password_hash IS NULL)"),
    Check("diet IN ('veg','eggetarian','nonveg','jain')"),
    Check("budget >= 0"),
    Check("(lat IS NULL) = (lng IS NULL) AND lat BETWEEN -90 AND 90 AND lng BETWEEN -180 AND 180"),
)
sessions = sa.Table(
    "sessions",
    metadata,
    Col("digest", sa.String(64), primary_key=True),
    owner(),
    created(),
    Col("expires_at", timestamp, nullable=False, index=True),
)
restaurants = sa.Table(
    "restaurants",
    metadata,
    Col("id", sa.String(4), primary_key=True),
    Col("name", sa.Text, nullable=False),
    Col("city", sa.Text, nullable=False, index=True),
    Col("cuisine", sa.Text, nullable=False, index=True),
    Col("description", sa.Text, nullable=False),
    Col("lat", sa.Float, nullable=False),
    Col("lng", sa.Float, nullable=False),
    Col("rating", sa.Float, nullable=False),
    Col("open_hours", sa.Text, nullable=False),
    Col("is_open", sa.Boolean, nullable=False),
    Col("price_band", sa.SmallInteger, nullable=False),
    Check("rating BETWEEN 0 AND 5 AND price_band BETWEEN 1 AND 4"),
    Check("lat BETWEEN -90 AND 90 AND lng BETWEEN -180 AND 180"),
)
dishes = sa.Table(
    "dishes",
    metadata,
    Col("id", sa.String(5), primary_key=True),
    Col("restaurant_id", FK("restaurants.id"), index=True, nullable=False),
    Col("name", sa.Text, nullable=False),
    Col("veg_type", sa.Text, nullable=False),
    Col("jain_friendly", sa.Boolean, nullable=False),
    Col("spice_level", sa.SmallInteger, nullable=False),
    Col("allergens", ARRAY(sa.Text), nullable=False),
    Col("price", sa.Integer, nullable=False),
    Col("prep_minutes", sa.SmallInteger, nullable=False),
    Col("rating", sa.Float, nullable=False),
    Col("available", sa.Boolean, nullable=False, server_default=sa.true()),
    Check("veg_type IN ('veg','egg','nonveg') AND (NOT jain_friendly OR veg_type='veg')"),
    Check(
        "price >= 0 AND prep_minutes > 0 AND spice_level BETWEEN 0 AND 5 AND rating BETWEEN 0 AND 5"
    ),
)
carts = sa.Table(
    "carts",
    metadata,
    identifier(),
    owner(),
    created(),
    Col("version", sa.Integer, nullable=False, server_default="0"),
    Col("closed", sa.Boolean, nullable=False, server_default=sa.false()),
    Col("budget", sa.Integer),
    Col("max_eta", sa.Integer),
    Check("version >= 0 AND budget >= 0 AND max_eta > 0"),
    sa.UniqueConstraint("id", "user_id"),
)
sa.Index("uq_active_cart", carts.c.user_id, unique=True, postgresql_where=carts.c.closed.is_(False))
cart_items = sa.Table(
    "cart_items",
    metadata,
    Col("cart_id", FK("carts.id"), primary_key=True),
    Col("dish_id", FK("dishes.id"), primary_key=True),
    Col("quantity", sa.Integer, nullable=False),
    Check("quantity BETWEEN 1 AND 100"),
)


def owned_cart():
    return sa.ForeignKeyConstraint(["cart_id", "user_id"], ["carts.id", "carts.user_id"])


confirmations = sa.Table(
    "order_confirmations",
    metadata,
    Col("digest", sa.String(64), primary_key=True),
    owner(),
    created(),
    Col("cart_id", sa.Uuid, nullable=False),
    owned_cart(),
    Col("version", sa.Integer, nullable=False),
    Col("profile_version", sa.Integer, nullable=False),
    Col("snapshot", JSONB, nullable=False),
    Col("total", sa.Integer, nullable=False),
    Col("expires_at", timestamp, nullable=False, index=True),
    Col("approved_at", timestamp),
    Col("challenge", sa.String(64)),
    Col("second_approved_at", timestamp),
    Col("used_at", timestamp),
    Check("total >= 0 AND version >= 0"),
    sa.UniqueConstraint("digest", "cart_id", "user_id"),
)
orders = sa.Table(
    "orders",
    metadata,
    identifier(),
    owner(),
    created(),
    Col("cart_id", sa.Uuid, nullable=False, unique=True),
    Col("confirmation", sa.String(64), nullable=False, unique=True),
    sa.ForeignKeyConstraint(
        ["confirmation", "cart_id", "user_id"],
        [
            "order_confirmations.digest",
            "order_confirmations.cart_id",
            "order_confirmations.user_id",
        ],
    ),
    Col("restaurant_id", FK("restaurants.id"), nullable=False),
    Col("total", sa.Integer, nullable=False),
    Col("fee", sa.Integer, nullable=False),
    Col("eta_minutes", sa.Integer, nullable=False),
    Col("status", sa.Text, nullable=False),
    Col("next_at", timestamp, index=True),
    Col("step_seconds", sa.Integer, nullable=False),
    Check("total >= fee AND fee >= 0 AND eta_minutes > 0 AND step_seconds > 0"),
    Check("status IN ('PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED','CANCELLED')"),
)
order_items = sa.Table(
    "order_items",
    metadata,
    Col("order_id", FK("orders.id"), primary_key=True),
    Col("dish_id", FK("dishes.id"), primary_key=True),
    Col("name", sa.Text, nullable=False),
    Col("price", sa.Integer, nullable=False),
    Col("quantity", sa.Integer, nullable=False),
    Check("price >= 0 AND quantity > 0"),
)
events = sa.Table(
    "order_events",
    metadata,
    Col("order_id", FK("orders.id"), primary_key=True),
    Col("status", sa.Text, primary_key=True),
    Col("at", timestamp, nullable=False),
)

conversations = sa.Table(
    "conversations",
    metadata,
    identifier(),
    owner(),
    created(),
    Col("updated_at", timestamp, nullable=False),
    Col("state", JSONB, nullable=False),
    Col("sealed_approval", sa.Text),
    Col("lease_id", sa.Uuid),
    Col("lease_until", timestamp),
    Col("turn", sa.Integer, nullable=False, server_default="0"),
    Check("turn >= 0"),
)
messages = sa.Table(
    "messages",
    metadata,
    identifier(),
    Col("conversation_id", FK("conversations.id"), nullable=False),
    Col("turn", sa.Integer, nullable=False),
    Col("role", sa.String(9), nullable=False),
    Col("content", sa.Text, nullable=False),
    Col("metadata", JSONB, nullable=False),
    created(),
    sa.UniqueConstraint("conversation_id", "turn", "role"),
    Check("role IN ('user','assistant')"),
)
tool_logs = sa.Table(
    "tool_call_logs",
    metadata,
    identifier(),
    Col("message_id", FK("messages.id"), nullable=False, index=True),
    Col("position", sa.Integer, nullable=False),
    Col("name", sa.Text, nullable=False),
    Col("elapsed_ms", sa.Integer, nullable=False),
    Col("error", sa.Text),
    created(),
)
group_drafts = sa.Table(
    "group_drafts",
    metadata,
    identifier(),
    owner(),
    Col("invite_digest", sa.String(64), unique=True),
    Col("expires_at", timestamp, nullable=False),
    Col("restaurant_id", FK("restaurants.id"), nullable=False),
    Col("version", sa.Integer, nullable=False),
    Col("members", JSONB, nullable=False),
    Col("cart_id", sa.Uuid, unique=True),
    owned_cart(),
)
