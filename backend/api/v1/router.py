from fastapi import APIRouter

from backend.api.v1 import (
    ai,
    analytics,
    auth,
    campaigns,
    discovery,
    followups,
    integrations,
    leads,
    notifications,
    outreach,
    workspaces,
)

api_v1_router = APIRouter()
api_v1_router.include_router(auth.router)
api_v1_router.include_router(workspaces.router)
api_v1_router.include_router(discovery.router)
api_v1_router.include_router(leads.router)
api_v1_router.include_router(ai.router)
api_v1_router.include_router(campaigns.router)
api_v1_router.include_router(outreach.router)
api_v1_router.include_router(followups.router)
api_v1_router.include_router(integrations.router)
api_v1_router.include_router(analytics.router)
api_v1_router.include_router(notifications.router)
