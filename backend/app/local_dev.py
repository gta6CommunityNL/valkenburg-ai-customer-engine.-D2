from uuid import UUID

from sqlalchemy import text

from app.config import settings
from app.db import Base, engine


def _local_identity() -> tuple[str, str]:
    if not settings.local_dev_user_id:
        raise RuntimeError(
            "LOCAL_DEV_USER_ID is required in local mode. Copy the user UUID "
            "from Supabase Authentication > Users into your local .env file."
        )
    try:
        user_id = str(UUID(settings.local_dev_user_id))
        workspace_id = str(UUID(settings.vv_workspace_id))
    except (ValueError, TypeError) as exc:
        raise RuntimeError("LOCAL_DEV_USER_ID and VV_WORKSPACE_ID must be valid UUIDs.") from exc
    return user_id, workspace_id


def bootstrap_local_database() -> None:
    """Create isolated local tables and grant only the explicitly configured dev user."""
    user_id, workspace_id = _local_identity()

    # Import models so every mapped table is registered before create_all.
    from app import models  # noqa: F401

    with engine.begin() as connection:
        connection.execute(text("CREATE SCHEMA IF NOT EXISTS vv_engine"))
        connection.execute(text("""
            CREATE TABLE IF NOT EXISTS public.workspace_members (
                workspace_id uuid NOT NULL,
                user_id uuid NOT NULL,
                member_role text NOT NULL CHECK (member_role IN ('owner', 'editor', 'reviewer')),
                created_at timestamptz NOT NULL DEFAULT now(),
                PRIMARY KEY (workspace_id, user_id)
            )
        """))

    Base.metadata.create_all(bind=engine)

    with engine.begin() as connection:
        connection.execute(
            text("""
                INSERT INTO public.workspace_members (workspace_id, user_id, member_role)
                VALUES (:workspace_id, :user_id, 'owner')
                ON CONFLICT (workspace_id, user_id)
                DO UPDATE SET member_role = 'owner'
            """),
            {"workspace_id": workspace_id, "user_id": user_id},
        )
        demo_personas = [
            {
                "id": "b6f73e5b-4b79-4d63-8f72-9b3b0d45a001",
                "slug": "day-trip-visitor",
                "name": "Dagbezoeker",
                "language": "nl",
                "profile": {"goals": ["snel activiteiten vinden", "route en openingstijden begrijpen"], "context": "Bezoekt Valkenburg voor één dag"},
            },
            {
                "id": "b6f73e5b-4b79-4d63-8f72-9b3b0d45a002",
                "slug": "weekend-couple",
                "name": "Weekendbezoeker",
                "language": "nl",
                "profile": {"goals": ["overnachting vergelijken", "restaurants en bezienswaardigheden plannen"], "context": "Plant een weekend in Valkenburg"},
            },
            {
                "id": "b6f73e5b-4b79-4d63-8f72-9b3b0d45a003",
                "slug": "international-tourist",
                "name": "Internationale toerist",
                "language": "en",
                "profile": {"goals": ["find attractions", "understand practical visitor information"], "context": "First visit to Valkenburg"},
            },
        ]
        for persona in demo_personas:
            connection.execute(
                text("""
                    INSERT INTO vv_engine.personas
                        (id, workspace_id, slug, name, language, profile, active)
                    VALUES
                        (:id, :workspace_id, :slug, :name, :language, CAST(:profile AS json), true)
                    ON CONFLICT (id) DO NOTHING
                """),
                {
                    **persona,
                    "workspace_id": workspace_id,
                    "profile": __import__("json").dumps(persona["profile"]),
                },
            )
