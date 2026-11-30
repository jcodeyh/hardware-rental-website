import json

import httpx
import pytest

from app.modules.projects.rest_client import ProjectsRestClient


async def _client(handler, **kwargs):
    client = ProjectsRestClient("https://projects.example.test", **kwargs)
    await client.client.aclose()
    client.client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="https://projects.example.test",
    )
    return client


def test_rejects_missing_base_url_and_unknown_hardware_field():
    with pytest.raises(ValueError, match="base URL is required"):
        ProjectsRestClient("")
    with pytest.raises(ValueError, match="allocation or capacity"):
        ProjectsRestClient("https://projects.example.test", hardware_item_field="amount")


@pytest.mark.asyncio
async def test_every_write_and_price_call_posts_to_its_route():
    seen = []

    async def handler(request):
        seen.append((request.method, request.url.path, json.loads(request.content)))
        return httpx.Response(200, json={"success": True})

    client = await _client(handler, hardware_item_field="allocation")
    try:
        assert client.hardware_item_field == "allocation"
        assert await client.create_project({"projectId": "P001"}) == {"success": True}
        await client.join_project({"projectId": "P001", "userId": "u1"})
        await client.leave_project({"projectId": "P001", "userId": "u1"})
        await client.get_unit_price("Laptops")
        await client.get_department_spend("laptop")
        await client.get_budget_context({"orgId": "AUS", "budget": 10, "items": []})
    finally:
        await client.close()

    assert seen == [
        ("POST", "/projects/create_project", {"projectId": "P001"}),
        ("POST", "/projects/join_project", {"projectId": "P001", "userId": "u1"}),
        ("POST", "/projects/leave_project", {"projectId": "P001", "userId": "u1"}),
        ("POST", "/get_unit_price", {"category": "Laptops"}),
        ("POST", "/get_department_spend", {"keyword": "laptop"}),
        ("POST", "/get_budget_context", {"orgId": "AUS", "budget": 10, "items": []}),
    ]


@pytest.mark.asyncio
async def test_project_id_is_escaped_in_the_path():
    async def handler(request):
        assert request.url.raw_path.startswith(b"/projects/a%2Fb%20c")
        return httpx.Response(200, json={"projectInfo": {}})

    client = await _client(handler)
    try:
        assert await client.get_project("a/b c", "ORG001") == {"projectInfo": {}}
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_timeouts_are_raised():
    async def slow(request):
        raise httpx.ReadTimeout("slow", request=request)

    client = await _client(slow)
    try:
        with pytest.raises(httpx.TimeoutException):
            await client.search_projects({})
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_server_errors_are_raised():
    async def broken(request):
        return httpx.Response(503, text="down", request=request)

    client = await _client(broken)
    try:
        with pytest.raises(httpx.HTTPStatusError) as error:
            await client.create_project({})
        assert error.value.response.status_code == 503
    finally:
        await client.close()
