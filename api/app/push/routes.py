"""The /api/push endpoints declared in app/contract/routes.py."""

from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import APIRouter, Request

from app.contract import auth
from app.contract import push as contract
from app.errors import ApiError, errors
from app.identity import ratelimit as limits
from app.identity.deps import AccountUser, Database
from app.identity.sessions import request_token
from app.notifications import dispatch as notifications
from app.push import keys, subscriptions
from app.push.models import PushSubscription
from app.push.webpush import WebPushChannel

router = APIRouter(prefix="/api/push")


def channel() -> WebPushChannel:
    return next(c for c in notifications.dispatcher.channels if isinstance(c, WebPushChannel))


def _info(row: PushSubscription) -> contract.PushSubscriptionInfo:
    return contract.PushSubscriptionInfo(
        subscription_id=str(row.id), endpoint=row.endpoint, created_at=row.created_at
    )


def _usable_key(p256dh: str) -> bool:
    try:
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), keys.unb64(p256dh))
    except ValueError:
        return False
    return True


@router.get("", operation_id="getPushState", responses=errors(403))
async def get_state(db: Database, user: AccountUser) -> contract.PushState:
    vapid = keys.signer()
    return contract.PushState(
        available=vapid is not None,
        public_key=None if vapid is None else keys.public_key(vapid),
        subscriptions=[_info(row) for row in await subscriptions.of_user(db, user.id)],
    )


@router.post(
    "/subscriptions", operation_id="addPushSubscription", responses=errors(403, 404, 429, 503)
)
async def add_subscription(
    body: contract.AddPushSubscriptionRequest,
    request: Request,
    db: Database,
    user: AccountUser,
) -> contract.PushSubscriptionInfo:
    if not channel().available():
        raise ApiError(503, "push_unavailable", "Notifications are not set up on this server.")
    limits.check(limits.PUSH_SUBSCRIBES_PER_USER, str(user.id))
    if not channel().policy.allows(body.endpoint) or not _usable_key(body.keys.p256dh):
        raise ApiError(
            422, "push_endpoint_refused", "This browser's push service cannot be used here."
        )
    row = await subscriptions.add(
        db,
        user,
        request_token(request),
        body.endpoint,
        body.keys.p256dh,
        body.keys.auth,
        body.replaces,
    )
    if row is None:
        raise ApiError(404, "not_found", "There is no such subscription.")
    await db.commit()
    return _info(row)


@router.post("/subscriptions/remove", operation_id="removePushSubscription", responses=errors(403))
async def remove_subscription(
    body: contract.RemovePushSubscriptionRequest, db: Database, user: AccountUser
) -> auth.Done:
    await subscriptions.remove(db, user.id, body.endpoint)
    await db.commit()
    return auth.Done(ok=True)
