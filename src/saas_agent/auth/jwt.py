from datetime import datetime, timedelta, timezone
from typing import Optional
import jwt
from pydantic import BaseModel
from saas_agent.core.config import get_settings


class TokenPayload(BaseModel):
    sub: str  # user_id
    tenant_id: str
    email: str
    role: str
    iat: Optional[int] = None
    exp: Optional[int] = None


class JWTManager:
    def __init__(self, settings=None):
        self.settings = settings or get_settings()
        self.secret = self.settings.jwt_secret
        self.algorithm = self.settings.jwt_algorithm

    def create_token(
        self,
        user_id: str,
        tenant_id: str,
        email: str,
        role: str,
        expires_delta: Optional[timedelta] = None,
    ) -> str:
        if expires_delta is None:
            expires_delta = timedelta(hours=self.settings.jwt_expiration_hours)

        expire = datetime.now(timezone.utc) + expires_delta
        payload = {
            "sub": user_id,
            "tenant_id": tenant_id,
            "email": email,
            "role": role,
            "iat": datetime.now(timezone.utc),
            "exp": expire,
        }

        encoded_jwt = jwt.encode(
            payload, self.secret, algorithm=self.algorithm
        )
        return encoded_jwt

    def verify_token(self, token: str) -> Optional[TokenPayload]:
        try:
            payload = jwt.decode(
                token, self.secret, algorithms=[self.algorithm]
            )
            token_data = TokenPayload(**payload)
            return token_data
        except jwt.ExpiredSignatureError:
            return None
        except jwt.InvalidTokenError:
            return None

    def extract_tenant_id(self, token: str) -> Optional[str]:
        token_data = self.verify_token(token)
        if token_data:
            return token_data.tenant_id
        return None
