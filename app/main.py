from fastapi import FastAPI
from app.api.routes_charts import router as charts_router
from app.api.routes_predictive import router as predictive_router
from app.api.routes_reports import router as reports_router
from app.api.routes_matching import router as matching_router
from app.api.routes_soulmate import router as soulmate_router
from app.config import Config

# Validate configuration at startup
Config.validate()

app = FastAPI(
    title=Config.APP_NAME,
    version=Config.VERSION,
    description="Vedic Astrology Computation Engine - Layer 1"
)

app.include_router(charts_router, prefix="/api")
app.include_router(predictive_router, prefix="/api")
app.include_router(reports_router, prefix="/api")
app.include_router(matching_router, prefix="/api")
app.include_router(soulmate_router, prefix="/api")


@app.get("/")
def home():
    return {"message": "Astro Engine Layer 1 running"}
