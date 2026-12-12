from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import administration, auth, billing, dashboard, emergency, ipd, lab, nursing, opd, patients, pharmacy, radiology_ot, reports, setup

settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.1.0", description="Hospital operations API; not a certified clinical system.")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

for router in (auth.router, setup.router, patients.router, opd.router, ipd.router, emergency.router, nursing.router, pharmacy.router, lab.router, billing.router, radiology_ot.router, administration.router, reports.router, dashboard.router):
    app.include_router(router, prefix="/api")


@app.get("/health", tags=["operations"])
def health() -> dict[str, str]:
    return {"status": "ok", "service": "smartcare-hms"}

