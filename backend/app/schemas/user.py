from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    display_name: str | None = None
    is_admin: bool
    permissions: list[str]
    must_change: bool
    created_at: datetime
    last_login_at: datetime | None = None


class Login(BaseModel):
    username: str = Field(max_length=200)
    password: str = Field(max_length=200)


class LoginChange(BaseModel):
    current_password: str = Field(max_length=200)
    username: str = Field(max_length=200)
    # Asked for at the first sign-in; left out to keep the current one.
    display_name: str | None = Field(default=None, max_length=200)
    # Left empty to keep the current password.
    password: str = Field(default="", max_length=200)


class ProfileChange(BaseModel):
    display_name: str = Field(max_length=200)


class UserCreate(BaseModel):
    username: str = Field(max_length=200)
    # Optional: people choose their own when they first sign in.
    display_name: str | None = Field(default=None, max_length=200)
    password: str = Field(max_length=200)
    is_admin: bool = False
    permissions: list[str] = []


class UserUpdate(BaseModel):
    username: str = Field(max_length=200)
    display_name: str | None = Field(default=None, max_length=200)
    password: str = Field(default="", max_length=200)
    is_admin: bool
    permissions: list[str]
