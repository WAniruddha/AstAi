from typing import Literal
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict
from starlette.concurrency import run_in_threadpool

from astai import __version__
from astai.career_guide import JobPending, generate, read_saved, saved_guide
from astai.career_ledger import EvidencePacket, build_career_packet
from astai.engine import calculate_chart
from astai.engine.astronomy import EphemerisUnavailableError
from astai.evidence import ChartSnapshot, SnapshotRequest, project_snapshot
from astai.guide_pdf import report_pdf
from astai.guide_writer import ReportRevision
from astai.kp import KPTables, kp_tables
from astai.life_pdf import life_pdf
from astai.life_report import LifeRevision, generate_life, read_saved_life, saved_life
from astai.models import BirthData, ChartResponse
from astai.pdf_intake import BirthPreview, IntakeError, MAX_BYTES, preview_pdf
from astai.private_store import LeaseError, PrivateStore
from astai.storage_config import storage_config, storage_directory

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


@app.post("/v1/chart/kp", response_model=KPTables)
def chart_kp(payload: BirthData) -> KPTables:
    return kp_tables(chart_calculate(payload))


@app.post("/v1/intake/pdf/preview", response_model=BirthPreview)
async def preview_birth_details(request: Request, response: Response):
    headers = {"Cache-Control": "no-store"}
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/pdf":
        raise HTTPException(415, "Send the PDF as application/pdf.", headers=headers)
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "Choose a PDF of 5 MiB or less.", headers=headers)
        data.extend(chunk)
    try:
        response.headers.update(headers)
        return await run_in_threadpool(preview_pdf, bytes(data))
    except IntakeError as exc:
        raise HTTPException(422, str(exc), headers=headers) from None


@app.post("/v1/chart/snapshot", response_model=ChartSnapshot)
def chart_snapshot(payload: SnapshotRequest) -> ChartSnapshot:
    return project_snapshot(chart_calculate(payload.birth), payload.as_of)


@app.post("/v1/career/evidence", response_model=EvidencePacket)
def career_evidence(payload: SnapshotRequest, include_experimental: bool = False) -> EvidencePacket:
    """Read-only preview of the released catalogue for a freshly calculated chart."""
    return build_career_packet(chart_snapshot(payload), include_experimental=include_experimental)


class GuideRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider_opt_in: bool = False
    generation_id: UUID | None = None


def owned_store(auth: HTTPAuthorizationCredentials = Depends(HTTPBearer())):
    directory = storage_directory()
    if not (directory / "runs.sqlite3").is_file():
        raise HTTPException(404, "Saved revision unavailable")
    return PrivateStore(directory, storage_config()), auth.credentials


@app.post("/v1/career/guide", response_model=ReportRevision)
def ephemeral_guide(payload: SnapshotRequest):
    return generate(chart_snapshot(payload))


@app.post("/v1/library/{run}/career-guide", response_model=ReportRevision)
def generate_saved(run: str, payload: GuideRequest, library=Depends(owned_store)):
    store, owner = library
    try:
        return saved_guide(store, owner, run, opt_in=payload.provider_opt_in, generation_id=payload.generation_id)
    except LookupError:
        raise HTTPException(404, "Saved revision unavailable") from None
    except (JobPending, LeaseError) as exc:
        raise HTTPException(409, str(exc)) from None


@app.get("/v1/library/{run}/career-guide/{report_id}")
def open_saved(run: str, report_id: str, format: Literal["json", "pdf", "annex"] = "json", library=Depends(owned_store)):
    store, owner = library
    try:
        report = read_saved(store, owner, run, report_id)
        stored_at = store.saved_at(owner, run)
    except LookupError:
        raise HTTPException(404, "Saved revision unavailable") from None
    headers = {"Cache-Control": "private, no-store", "X-AstAI-Chart-Saved-At": stored_at.isoformat()}
    if format == "json":
        return Response(report.model_dump_json(), media_type="application/json", headers=headers)
    headers["Content-Disposition"] = f'attachment; filename="career-{format}-{report.revision_id}.pdf"'
    return Response(report_pdf(report, annex_only=format == "annex", saved_at=stored_at), media_type="application/pdf", headers=headers)


@app.post("/v1/life/overview", response_model=LifeRevision)
def ephemeral_life(payload: SnapshotRequest):
    return generate_life(chart_snapshot(payload))


class LifeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    generation_id: UUID | None = None


@app.post("/v1/library/{run}/life-overview", response_model=LifeRevision)
def generate_saved_life(run: str, payload: LifeRequest, library=Depends(owned_store)):
    store, owner = library
    try:
        return saved_life(store, owner, run, generation_id=payload.generation_id)
    except LookupError:
        raise HTTPException(404, "Saved revision unavailable") from None
    except (JobPending, LeaseError) as exc:
        raise HTTPException(409, str(exc)) from None


@app.get("/v1/library/{run}/life-overview/{report_id}")
def open_saved_life(run: str, report_id: str, format: Literal["json", "pdf", "annex"] = "json", library=Depends(owned_store)):
    store, owner = library
    try:
        report = read_saved_life(store, owner, run, report_id)
        stored_at = store.saved_at(owner, run)
    except LookupError:
        raise HTTPException(404, "Saved revision unavailable") from None
    headers = {"Cache-Control":"private, no-store", "X-AstAI-Chart-Saved-At":stored_at.isoformat()}
    if format == "json":
        return Response(report.model_dump_json(), media_type="application/json", headers=headers)
    headers["Content-Disposition"] = f'attachment; filename="life-{format}-{report.revision_id}.pdf"'
    return Response(life_pdf(report, annex_only=format=="annex", saved_at=stored_at), media_type="application/pdf", headers=headers)
