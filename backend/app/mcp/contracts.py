"""MCP-specific request and response types. Reuse REST request types for shared arguments."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ..schemas import Change, DishID, Edit, Input, Quantity, RestaurantID


class MenuRequest(Input):
    restaurant_id: RestaurantID


class OrderRef(Input):
    order_id: str = Field(
        pattern=r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$",
        description="The order_id returned by place_order.",
    )


class SetQuantity(Change):
    dish_id: DishID


class Remove(Edit):
    dish_id: DishID


class Swap(Edit):
    dish_id: DishID
    new_dish_id: DishID
    quantity: Quantity | None = None


class Output(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Dish(Output):
    id: DishID
    restaurant_id: RestaurantID
    name: str
    price: float
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    prep_minutes: int
    rating: float
    eta_minutes: int
    available: bool


class MenuItem(Dish):
    eligible: bool
    restriction: str | None


class Restaurant(Output):
    id: RestaurantID
    name: str
    city: str
    cuisine: str
    rating: float
    open_hours: str
    price_band: int
    is_open: bool


class Match(Restaurant):
    matching_dishes: list[Dish]
    eta_minutes: int


class Results(Output):
    restaurants: list[Match]
    total: int


class Menu(Output):
    restaurant: Restaurant
    dishes: list[MenuItem]


class Item(Output):
    dish_id: DishID
    name: str
    quantity: Quantity
    price: float


class CartLine(Item):
    price_paise: int
    line_total: float


class Quote(Output):
    cart_id: UUID | None
    version: int
    restaurant_id: RestaurantID | None
    items: list[CartLine]
    budget: float | None
    max_eta: int | None
    subtotal: float
    fees: float
    total: float
    total_paise: int
    eta_minutes: int | None
    issues: list[str]


class OrderPreview(Quote):
    confirmation_id: str
    expires_at: datetime
    approval_required: Literal[True]
    high_value: bool


class Approval(Output):
    second_approval_required: bool
    challenge: str | None


class HighValueApproval(Output):
    second_approval_required: Literal[False]


Status = Literal["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"]


class Event(Output):
    status: Status
    at: datetime


class Order(Output):
    order_id: UUID
    restaurant_id: RestaurantID
    status: Status
    created_at: datetime
    items: list[Item]
    total: float
    fees: float
    eta_minutes: int
    events: list[Event]


class Failure(Output):
    code: str
    message: str
    fields: list[str] = Field(default_factory=list)
