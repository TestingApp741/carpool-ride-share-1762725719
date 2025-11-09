import os
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any

from flask import current_app
from werkzeug.security import generate_password_hash, check_password_hash
import jwt

from backend.database import db, User  # Assuming User is the ORM model for users

logger = logging.getLogger(__name__)


class UserService:
    """
    Service layer for user management and authentication.
    Handles user registration, login, logout, token/session management,
    and profile updates with security best practices.
    """

    def __init__(self):
        self.jwt_secret = os.getenv("JWT_SECRET_KEY")
        if not self.jwt_secret:
            logger.error("JWT_SECRET_KEY environment variable is not set.")
            raise EnvironmentError("JWT_SECRET_KEY environment variable is required for token generation.")
        self.jwt_algorithm = "HS256"
        self.access_token_expiry_minutes = 60  # 1 hour access token validity
        self.refresh_token_expiry_days = 7     # 7 days refresh token validity

    def _hash_password(self, password: str) -> str:
        return generate_password_hash(password)

    def _verify_password(self, password: str, password_hash: str) -> bool:
        return check_password_hash(password_hash, password)

    def _generate_token(self, user_id: int, token_type: str = "access") -> str:
        now = datetime.utcnow()
        if token_type == "access":
            exp = now + timedelta(minutes=self.access_token_expiry_minutes)
        elif token_type == "refresh":
            exp = now + timedelta(days=self.refresh_token_expiry_days)
        else:
            raise ValueError("Invalid token_type specified for token generation")

        payload = {
            "sub": user_id,
            "iat": now,
            "exp": exp,
            "type": token_type
        }
        token = jwt.encode(payload, self.jwt_secret, algorithm=self.jwt_algorithm)
        return token

    def _decode_token(self, token: str) -> Optional[Dict[str, Any]]:
        try:
            payload = jwt.decode(token, self.jwt_secret, algorithms=[self.jwt_algorithm])
            return payload
        except jwt.ExpiredSignatureError:
            logger.info("Token expired.")
            return None
        except jwt.InvalidTokenError:
            logger.warning("Invalid token.")
            return None

    def register_user(self, email: str, password: str, full_name: Optional[str] = None) -> User:
        """
        Registers a new user with email and password.
        Raises ValueError if email already exists or input invalid.
        """
        email = email.strip().lower()
        if not email or not password:
            raise ValueError("Email and password are required for registration.")

        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            raise ValueError("Email already registered.")

        password_hash = self._hash_password(password)
        new_user = User(email=email, password_hash=password_hash, full_name=full_name)
        db.session.add(new_user)
        try:
            db.session.commit()
            logger.info(f"New user registered: {email}")
        except Exception as e:
            db.session.rollback()
            logger.error(f"Database error during user registration: {e}")
            raise RuntimeError("Failed to register user due to database error.")

        return new_user

    def authenticate_user(self, email: str, password: str) -> Optional[Dict[str, str]]:
        """
        Authenticates user credentials.
        Returns dict with access and refresh tokens if successful, else None.
        """
        email = email.strip().lower()
        user = User.query.filter_by(email=email).first()
        if not user:
            logger.info(f"Authentication failed: user not found for email {email}")
            return None

        if not self._verify_password(password, user.password_hash):
            logger.info(f"Authentication failed: invalid password for email {email}")
            return None

        access_token = self._generate_token(user.id, token_type="access")
        refresh_token = self._generate_token(user.id, token_type="refresh")

        logger.info(f"User authenticated: {email}")
        return {"access_token": access_token, "refresh_token": refresh_token}

    def refresh_access_token(self, refresh_token: str) -> Optional[str]:
        """
        Validates refresh token and issues a new access token.
        Returns new access token or None if invalid.
        """
        payload = self._decode_token(refresh_token)
        if not payload or payload.get("type") != "refresh":
            logger.info("Invalid or expired refresh token.")
            return None

        user_id = payload.get("sub")
        user = User.query.get(user_id)
        if not user:
            logger.info("User not found for refresh token.")
            return None

        new_access_token = self._generate_token(user_id, token_type="access")
        logger.info(f"Issued new access token for user_id {user_id}")
        return new_access_token

    def logout_user(self, user_id: int) -> None:
        """
        Handles user logout.
        Since JWT is stateless, implement token blacklisting or session invalidation here if needed.
        Currently a no-op placeholder for extensibility.
        """
        # For stateless JWT, logout is typically handled client-side by discarding tokens.
        # To invalidate tokens server-side, implement token blacklist storage and checks.
        logger.info(f"User logout requested for user_id {user_id} - no server-side action taken.")

    def get_user_profile(self, user_id: int) -> Optional[User]:
        """
        Retrieves user profile by user_id.
        """
        user = User.query.get(user_id)
        if not user:
            logger.info(f"User profile not found for user_id {user_id}")
            return None
        return user

    def update_user_profile(self, user_id: int, updates: Dict[str, Any]) -> Optional[User]:
        """
        Updates user profile fields.
        Allowed fields: full_name, phone_number, vehicle_info, etc.
        Returns updated user or None if user not found.
        """
        user = User.query.get(user_id)
        if not user:
            logger.info(f"User not found for profile update: user_id {user_id}")
            return None

        allowed_fields = {"full_name", "phone_number", "vehicle_info", "profile_picture_url"}
        for field, value in updates.items():
            if field in allowed_fields:
                setattr(user, field, value)

        try:
            db.session.commit()
            logger.info(f"User profile updated for user_id {user_id}")
        except Exception as e:
            db.session.rollback()
            logger.error(f"Failed to update user profile for user_id {user_id}: {e}")
            raise RuntimeError("Failed to update user profile due to database error.")

        return user

    def change_user_password(self, user_id: int, current_password: str, new_password: str) -> bool:
        """
        Changes user's password after verifying current password.
        Returns True if successful, False otherwise.
        """
        user = User.query.get(user_id)
        if not user:
            logger.info(f"Password change failed: user not found user_id {user_id}")
            return False

        if not self._verify_password(current_password, user.password_hash):
            logger.info(f"Password change failed: incorrect current password for user_id {user_id}")
            return False

        user.password_hash = self._hash_password(new_password)
        try:
            db.session.commit()
            logger.info(f"Password changed successfully for user_id {user_id}")
            return True
        except Exception as e:
            db.session.rollback()
            logger.error(f"Failed to change password for user_id {user_id}: {e}")
            return False

    def validate_access_token(self, token: str) -> Optional[int]:
        """
        Validates access token and returns user_id if valid.
        Returns None if token invalid or expired.
        """
        payload = self._decode_token(token)
        if not payload or payload.get("type") != "access":
            logger.info("Invalid or expired access token.")
            return None

        user_id = payload.get("sub")
        return user_id