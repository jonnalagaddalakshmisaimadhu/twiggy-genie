from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
    model_validator,
)

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
Cities = {
    city.lower(): city for city in ("Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune")
}
Cities.update(
    {"bangalore": "Bengaluru", "bombay": "Mumbai", "madras": "Chennai", "new delhi": "Delhi"}
)
ALLERGENS = {"peanut", "tree_nut", "gluten", "dairy", "egg", "shellfish", "soy"}
ALIASES = {
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "tree_nuts": "tree_nut",
    "eggs": "egg",
    "milk": "dairy",
    "soya": "soy",
    "soybean": "soy",
    "shell_fish": "shellfish",
}
Budget = Annotated[int, Field(strict=True, ge=0, le=10_000_000)]
Quantity = Annotated[int, Field(strict=True, ge=1, le=100)]
DishID = Annotated[str, Field(pattern=r"^D[0-9]{4}$")]
RestaurantID = Annotated[str, Field(pattern=r"^R[0-9]{3}$")]
Short = Annotated[str, Field(min_length=1, max_length=100)]
AllergyList = Annotated[list[Short], Field(max_length=30)]


def normalize_city(value: str) -> str:
    city = Cities.get(" ".join(value.lower().split()))
    if not city:
        raise ValueError("Unsupported city")
    return city


def normalize_allergens(values: list[str]) -> list[str]:
    tokens = {"_".join(a.strip().lower().replace("-", " ").split()) for a in values}
    normalized = {ALIASES.get(a, a) for a in tokens}
    if not normalized <= ALLERGENS:
        raise ValueError("Unsupported allergen, cannot safely check this catalog")
    return sorted(normalized)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Preferences(Input):
    diet: Diet
    city: Short
    allergens: AllergyList
    budget: Budget | None = None

    _city = field_validator("city")(normalize_city)
    _allergens = field_validator("allergens")(normalize_allergens)


class Profile(Preferences):
    name: Short | None = None
    address: Annotated[str, Field(min_length=1, max_length=500)] | None = None
    lat: float | None = Field(None, ge=-90, le=90, strict=True)
    lng: float | None = Field(None, ge=-180, le=180, strict=True)

    @field_validator("name", "address")
    @classmethod
    def nonblank(cls, value):
        if value is not None and not value.strip():
            raise ValueError("Must not be blank")
        return value.strip() if value else None

    @model_validator(mode="after")
    def coordinates(self) -> Self:
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Provide both coordinates")
        return self


class Login(Input):
    email: EmailStr
    password: SecretStr = Field(min_length=10, max_length=128)


class Signup(Login, Profile):
    name: Short
    address: Annotated[str, Field(min_length=1, max_length=500)]


class Filters(Input):
    city: Short | None = None
    cuisine: Short | None = None
    query: Short | None = None
    min_rating: float = Field(0, ge=0, le=5)
    diet: Diet | None = None
    allergens: AllergyList = Field(default_factory=list)
    max_price: int | None = Field(None, ge=0, le=10_000_000)
    spice_level: int | None = Field(None, ge=0, le=5)
    min_spice: int | None = Field(None, ge=0, le=5)
    max_spice: int | None = Field(None, ge=0, le=5)
    max_eta: int | None = Field(None, ge=1, le=1440)
    jain_friendly: bool = False
    open_only: bool = True
    offset: int = Field(0, ge=0)
    limit: int = Field(10, ge=1, le=20)

    _allergens = field_validator("allergens")(normalize_allergens)

    @field_validator("city")
    @classmethod
    def optional_city(cls, value):
        return normalize_city(value) if value is not None else None


class Edit(Input):
    expected_version: int | None = Field(None, strict=True, ge=0)


class Add(Edit):
    dish_id: DishID
    restaurant_id: RestaurantID | None = None
    quantity: Quantity = 1
    budget: Budget | None = None
    max_eta: int | None = Field(None, strict=True, ge=1, le=1440)


class Change(Edit):
    quantity: Quantity


class Replace(Edit):
    dish_id: DishID
    quantity: Quantity | None = None


class Preview(Input):
    budget: Budget | None = None
    max_eta: int | None = Field(None, strict=True, ge=1, le=1440)


class Confirmation(Input):
    confirmation_id: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")


class SecondApproval(Confirmation):
    challenge: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")


class GroupStart(Input):
    restaurant_id: RestaurantID


class GroupJoin(Input):
    invite: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{43}$")]


class GroupVersion(Input):
    version: Annotated[int, Field(strict=True, ge=1)]


class GroupLine(GroupVersion):
    dish_id: DishID
    quantity: Annotated[int, Field(strict=True, ge=0, le=100)]
