from flask import current_app, jsonify, request
from flask_jwt_extended import (
    get_jwt,
    jwt_required,
    set_refresh_cookies,
    unset_jwt_cookies,
)
from flask_smorest import Blueprint

from app.auth.schemas import (
    AuthTokenEnvelopeSchema,
    ForgotPasswordRequestSchema,
    LoginRequestSchema,
    MessageEnvelopeSchema,
    RefreshEnvelopeSchema,
    RegisterRequestSchema,
    ResetPasswordRequestSchema,
    UserEnvelopeSchema,
    UserSummarySchema,
)
from app.auth.services import (
    login_user,
    register_user,
    request_password_reset,
    reset_password,
    revoke_refresh_token,
    rotate_refresh_token,
)
from app.common.errors import UnauthorizedError
from app.common.permissions import get_current_user
from app.common.security import enforce_strict_origin
from app.extensions import limiter

auth_blp = Blueprint(
    "auth",
    __name__,
    url_prefix="/api/auth",
    description="Authentication, rotating JWT sessions, and password recovery",
)

_user_schema = UserSummarySchema()


@auth_blp.route("/register", methods=["POST"])
@limiter.limit("10 per minute")
@auth_blp.arguments(RegisterRequestSchema)
@auth_blp.response(201, AuthTokenEnvelopeSchema)
def register(payload):
    user, access_token, refresh_token = register_user(
        email=payload["email"],
        password=payload["password"],
        full_name=payload["full_name"],
    )
    resp = jsonify(
        {
            "data": {
                "user": _user_schema.dump(user),
                "access_token": access_token,
            }
        }
    )
    set_refresh_cookies(resp, refresh_token)
    return resp, 201


@auth_blp.route("/login", methods=["POST"])
@limiter.limit("10 per minute")
@auth_blp.arguments(LoginRequestSchema)
@auth_blp.response(200, AuthTokenEnvelopeSchema)
def login(payload):
    user, access_token, refresh_token = login_user(
        email=payload["email"],
        password=payload["password"],
    )
    resp = jsonify(
        {
            "data": {
                "user": _user_schema.dump(user),
                "access_token": access_token,
            }
        }
    )
    set_refresh_cookies(resp, refresh_token)
    return resp, 200


@auth_blp.route("/refresh", methods=["POST"])
@limiter.limit("30 per minute")
@auth_blp.response(200, RefreshEnvelopeSchema)
def refresh():
    enforce_strict_origin()
    return _refresh_verified()


@jwt_required(refresh=True, locations=["cookies"])
def _refresh_verified():
    claims = get_jwt()
    cookie_name = current_app.config["JWT_REFRESH_COOKIE_NAME"]
    raw_refresh = request.cookies.get(cookie_name)
    if not raw_refresh:
        raise UnauthorizedError("Missing refresh cookie.", code="MISSING_REFRESH_COOKIE")

    new_access, new_refresh = rotate_refresh_token(claims["jti"], raw_refresh)
    resp = jsonify({"data": {"access_token": new_access}})
    set_refresh_cookies(resp, new_refresh)
    return resp, 200


@auth_blp.route("/logout", methods=["POST"])
@auth_blp.response(200, MessageEnvelopeSchema)
def logout():
    enforce_strict_origin()
    return _logout_verified()


@jwt_required(refresh=True, locations=["cookies"])
def _logout_verified():
    claims = get_jwt()
    cookie_name = current_app.config["JWT_REFRESH_COOKIE_NAME"]
    raw_refresh = request.cookies.get(cookie_name)
    if raw_refresh:
        revoke_refresh_token(claims["jti"], raw_refresh)

    resp = jsonify({"data": {"message": "Logged out successfully."}})
    unset_jwt_cookies(resp)
    return resp, 200


@auth_blp.route("/me", methods=["GET"])
@jwt_required(locations=["headers"])
@auth_blp.doc(security=[{"BearerAuth": []}])
@auth_blp.response(200, UserEnvelopeSchema)
def me():
    user = get_current_user()
    return {"data": user}


@auth_blp.route("/forgot-password", methods=["POST"])
@limiter.limit("5 per minute")
@auth_blp.arguments(ForgotPasswordRequestSchema)
@auth_blp.response(200, MessageEnvelopeSchema)
def forgot_password(payload):
    request_password_reset(payload["email"])
    return {
        "data": {
            "message": "If an account with that email exists, a password reset link has been sent."
        }
    }


@auth_blp.route("/reset-password", methods=["POST"])
@limiter.limit("5 per minute")
@auth_blp.arguments(ResetPasswordRequestSchema)
@auth_blp.response(200, MessageEnvelopeSchema)
def do_reset_password(payload):
    reset_password(payload["token"], payload["new_password"])
    return {"data": {"message": "Password has been reset successfully."}}
