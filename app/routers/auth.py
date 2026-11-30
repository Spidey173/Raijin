
import bcrypt
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.auth import create_access_token, get_current_user_id
from app.config import settings
from app.database import get_db
from app.models.user import User
from app.rate_limit import limit_auth_requests

router = APIRouter(prefix="/auth", tags=["Authentication"])


class Credentials(BaseModel):
    username: str = Field(..., min_length=3, max_length=100)
    password: str = Field(..., min_length=8, max_length=72)

    @field_validator("username")
    @classmethod
    def normalize_username(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not normalized:
            raise ValueError("username cannot be blank")
        return normalized

    @field_validator("password")
    @classmethod
    def validate_password_bytes(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("password must be at most 72 UTF-8 bytes")
        return value


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    expires_in_seconds: int


def _token_response(user: User) -> TokenResponse:
    user_id = str(user.id)
    return TokenResponse(
        access_token=create_access_token(user_id),
        user_id=user_id,
        expires_in_seconds=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(limit_auth_requests)])
def register(credentials: Credentials, db: Session = Depends(get_db)) -> TokenResponse:
    if db.query(User).filter(User.username == credentials.username).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username is already registered.")
    user = User(
        username=credentials.username,
        password_hash=bcrypt.hashpw(credentials.password.encode("utf-8"), bcrypt.gensalt()).decode("ascii"),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _token_response(user)


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(limit_auth_requests)])
@router.post("/token", response_model=TokenResponse, deprecated=True,
             dependencies=[Depends(limit_auth_requests)])
def login(credentials: Credentials, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.query(User).filter(User.username == credentials.username).first()
    password_matches = False
    if user:
        try:
            password_matches = bcrypt.checkpw(
                credentials.password.encode("utf-8"), user.password_hash.encode("ascii")
            )
        except (ValueError, TypeError):
            password_matches = False
    if not password_matches:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return _token_response(user)


@router.get("/me", status_code=status.HTTP_200_OK)
def get_authenticated_user(current_user: str = Depends(get_current_user_id)) -> dict[str, object]:
    return {"authenticated": True, "user_id": current_user}
