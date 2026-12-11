import pytest
from httpx import ASGITransport, AsyncClient
from starlette.requests import Request
from starlette.responses import JSONResponse

LIMIT = 64 * 1024


@pytest.mark.parametrize("path", ["/auth/register", "/auth/login", "/sessions/run"])
def test_oversized_body_rejected_before_api_validation(api_client, path):
    response = api_client.post(path, content=b"x" * (LIMIT + 1))
    assert response.status_code == 413
    assert response.json() == {"detail": "Request body is too large."}


@pytest.mark.asyncio
@pytest.mark.parametrize(("headers", "size", "status", "reads"), [
    ([], LIMIT, 200, 2),
    ([], LIMIT + 1, 413, 2),
    ([("Content-Length", "1")], LIMIT + 1, 413, 2),
    ([("Content-Length", str(LIMIT + 1))], 1, 413, 0),
    ([("Content-Length", "invalid")], 1, 400, 0),
    ([("Content-Length", "1"), ("Content-Length", "2")], 1, 400, 0),
])
async def test_streamed_bodies_are_bounded_before_dispatch(headers, size, status, reads, monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "test-only-signing-key-" * 2)
    from backend.core.body_limit import PostBodyLimitMiddleware

    observed = []
    chunk_reads = []

    async def downstream(scope, receive, send):
        request = Request(scope, receive)
        observed.append(await request.body())
        await JSONResponse({"accepted": True})(scope, receive, send)

    async def stream():
        for chunk in (b"a" * (size // 2), b"b" * (size - size // 2)):
            chunk_reads.append(len(chunk))
            yield chunk

    app = PostBodyLimitMiddleware(downstream)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        result = await client.post("/auth/login", content=stream(), headers=headers)

    assert result.status_code == status
    assert len(chunk_reads) == reads
    assert observed == ([b"a" * (size // 2) + b"b" * (size - size // 2)] if status == 200 else [])
