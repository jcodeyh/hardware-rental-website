import logging

import grpc
import httpx
from google.protobuf import json_format

from app.core.upstream import upstream_message
from proto import projects_pb2 as pb
from proto import projects_pb2_grpc as pb_grpc

from .mapper import (
    budget_context_to_json,
    budget_context_to_proto,
    create_to_json,
    delete_to_json,
    department_spend_to_proto,
    membership_to_json,
    project_to_proto,
    search_to_json,
    summary_to_proto,
    unit_price_to_proto,
)

logger = logging.getLogger(__name__)


HTTP_TO_GRPC = {
    400: grpc.StatusCode.INVALID_ARGUMENT,
    401: grpc.StatusCode.UNAUTHENTICATED,
    403: grpc.StatusCode.PERMISSION_DENIED,
    404: grpc.StatusCode.NOT_FOUND,
    409: grpc.StatusCode.FAILED_PRECONDITION,
    422: grpc.StatusCode.INVALID_ARGUMENT,
    429: grpc.StatusCode.RESOURCE_EXHAUSTED,
    500: grpc.StatusCode.INTERNAL,
    502: grpc.StatusCode.UNAVAILABLE,
    503: grpc.StatusCode.UNAVAILABLE,
    504: grpc.StatusCode.DEADLINE_EXCEEDED,
}


class ProjectsService(pb_grpc.ProjectsServiceServicer):
    """The BFF's projects.v1 service, backed by the Projects team's gRPC or REST API."""

    def __init__(self, client):
        self.client = client

    async def _execute(self, context, operation):
        try:
            return await operation()

        except grpc.aio.AioRpcError as exc:
            logger.error(
                "Projects upstream gRPC failed: status=%s, details=%s",
                exc.code().name, exc.details(),
            )
            await context.abort(exc.code(), exc.details() or f"Projects API returned {exc.code().name}")

        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            code = HTTP_TO_GRPC.get(status, grpc.StatusCode.UNKNOWN)
            await context.abort(
                code,
                upstream_message(exc.response, f"Projects API returned HTTP {status}"),
            )

        except httpx.TimeoutException:
            await context.abort(grpc.StatusCode.DEADLINE_EXCEEDED, "Projects API request timed out")

        except httpx.RequestError:
            await context.abort(grpc.StatusCode.UNAVAILABLE, "Projects API is unavailable")

        except (KeyError, json_format.ParseError):
            await context.abort(grpc.StatusCode.INTERNAL, "Unexpected Projects API response")

        except ValueError as exc:
            await context.abort(grpc.StatusCode.FAILED_PRECONDITION, str(exc))

        except (TypeError, OverflowError):
            await context.abort(grpc.StatusCode.INTERNAL, "Invalid response from Projects API")

    # ------------------------------------------------------------------ projects

    async def CreateProject(self, request, context):
        if (
            not request.creator_id.strip()
            or not request.project_id.strip()
            or not request.project_name.strip()
            or not request.project_desc.strip()
            or not request.org_id.strip()
            or request.budget < 0
            or any(
                not item.hardware_id.strip() or item.allocation <= 0
                for item in request.hardware_list
            )
        ):
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, "Invalid project fields")

        async def operation():
            result = await self.client.create_project(
                create_to_json(request, getattr(self.client, "hardware_item_field", "capacity"))
            )
            return pb.CreateProjectResponse(
                success=result["success"],
                error_message=result.get("errorMessage", ""),
            )

        return await self._execute(context, operation)

    async def JoinProject(self, request, context):
        return await self._membership(request, context, self.client.join_project)

    async def LeaveProject(self, request, context):
        return await self._membership(request, context, self.client.leave_project)

    async def _membership(self, request, context, action):
        if not all([request.project_id.strip(), request.org_id.strip(), request.user_id.strip()]):
            await context.abort(
                grpc.StatusCode.INVALID_ARGUMENT,
                "Project ID, Organization ID and User ID are required",
            )

        async def operation():
            result = await action(membership_to_json(request))
            return pb.MembershipResponse(
                success=result["success"],
                error_message=result.get("errorMessage", ""),
            )

        return await self._execute(context, operation)

    async def DeleteProject(self, request, context):
        if not all([request.project_id.strip(), request.org_id.strip(), request.user_id.strip()]):
            await context.abort(
                grpc.StatusCode.INVALID_ARGUMENT,
                "Project ID, Organization ID and User ID are required",
            )

        async def operation():
            result = await self.client.delete_project(delete_to_json(request))
            return pb.DeleteProjectResponse(
                success=result.get("success", True),
                error_message=result.get("errorMessage", ""),
            )

        return await self._execute(context, operation)

    async def SearchProjects(self, request, context):
        async def operation():
            result = await self.client.search_projects(search_to_json(request))
            return pb.SearchProjectsResponse(
                project_list=[summary_to_proto(item) for item in result["projectList"]]
            )

        return await self._execute(context, operation)

    async def GetProject(self, request, context):
        if not request.project_id.strip() or not request.org_id.strip():
            await context.abort(
                grpc.StatusCode.INVALID_ARGUMENT,
                "Project ID and Organization ID are required",
            )

        async def operation():
            result = await self.client.get_project(request.project_id, request.org_id)
            return pb.GetProjectResponse(project_info=project_to_proto(result["projectInfo"]))

        return await self._execute(context, operation)

    # ------------------------------------------------------------------ prices

    async def GetUnitPrice(self, request, context):
        if not request.category.strip():
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, "Category is required")

        async def operation():
            return unit_price_to_proto(await self.client.get_unit_price(request.category))

        return await self._execute(context, operation)

    async def GetDepartmentSpend(self, request, context):
        if len(request.keyword.strip()) < 3:
            await context.abort(
                grpc.StatusCode.INVALID_ARGUMENT,
                "Keyword must be at least 3 characters",
            )

        async def operation():
            return department_spend_to_proto(
                await self.client.get_department_spend(request.keyword)
            )

        return await self._execute(context, operation)

    async def GetBudgetContext(self, request, context):
        if (
            not request.org_id.strip()
            or request.budget < 0
            or not request.items
            or any(not i.description.strip() or i.quantity <= 0 for i in request.items)
        ):
            await context.abort(
                grpc.StatusCode.INVALID_ARGUMENT,
                "Organization, budget and at least one item with a quantity are required",
            )

        async def operation():
            return budget_context_to_proto(
                await self.client.get_budget_context(budget_context_to_json(request))
            )

        return await self._execute(context, operation)
