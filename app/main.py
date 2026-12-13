from fastapi import FastAPI

app = FastAPI(
    title="AWS Route 53 Clone API",
    version="0.1.0",
    docs_url="/api/docs",
    openapi_url="/openapi.json",
)


@app.get("/api/v1/health")
def health() -> dict[str, bool]:
    return {"ok": True}
