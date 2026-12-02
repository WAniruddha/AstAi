from fastapi import FastAPI, HTTPException

from astai import __version__
from astai.career_ledger import EvidencePacket, build_career_packet
from astai.engine import calculate_chart
from astai.engine.astronomy import EphemerisUnavailableError
from astai.evidence import ChartSnapshot, SnapshotRequest, project_snapshot
from astai.models import BirthData, ChartResponse

app = FastAPI(
    title="AstAi Calculator API",
    version=__version__,
    description=(
        "Deterministic Jyotisha calculation API. "
        "Interpretation and LLM layers remain separate."
    ),
)


@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "astai-calculator",
        "version": __version__,
    }


@app.post("/v1/chart/calculate", response_model=ChartResponse)
def chart_calculate(payload: BirthData) -> ChartResponse:
    try:
        return calculate_chart(payload)
    except EphemerisUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Chart calculation failed. No astrological values were guessed.",
        ) from exc


@app.post("/v1/chart/snapshot", response_model=ChartSnapshot)
def chart_snapshot(payload: SnapshotRequest) -> ChartSnapshot:
    return project_snapshot(chart_calculate(payload.birth), payload.as_of)


@app.post("/v1/career/evidence", response_model=EvidencePacket)
def career_evidence(payload: SnapshotRequest, include_experimental: bool = False) -> EvidencePacket:
    """Read-only preview of the released catalogue for a freshly calculated chart."""
    return build_career_packet(chart_snapshot(payload), include_experimental=include_experimental)
