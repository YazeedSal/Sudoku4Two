"""The /api/notifications endpoints declared in app/contract/routes.py."""

from fastapi import APIRouter
from sqlalchemy.dialects.postgresql import insert

from app.contract import push as contract
from app.errors import errors
from app.identity.deps import AccountUser, Database
from app.notifications.models import NotificationPreference

router = APIRouter(prefix="/api/notifications")


@router.get("/settings", operation_id="getNotificationSettings", responses=errors(403))
async def get_settings(db: Database, user: AccountUser) -> contract.NotificationSettings:
    row = await db.get(NotificationPreference, user.id)
    if row is None:
        return contract.NotificationSettings(invites=True, tournaments=True)
    return contract.NotificationSettings(invites=row.invites, tournaments=row.tournaments)


@router.patch("/settings", operation_id="changeNotificationSettings", responses=errors(403))
async def change_settings(
    body: contract.NotificationSettings, db: Database, user: AccountUser
) -> contract.NotificationSettings:
    values = body.model_dump()
    await db.execute(
        insert(NotificationPreference)
        .values(user_id=user.id, **values)
        .on_conflict_do_update(index_elements=[NotificationPreference.user_id], set_=values)
    )
    await db.commit()
    return body
