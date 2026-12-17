from fastapi import FastAPI

app = FastAPI(title="FanForge")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
