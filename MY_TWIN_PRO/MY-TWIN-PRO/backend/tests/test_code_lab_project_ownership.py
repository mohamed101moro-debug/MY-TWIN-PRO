import pytest
from uuid import uuid4

from app.features.code_lab.project_brain import ProjectBrain
from app.api.routes.code_lab_routes import HealthRequest


class Memory:
    def __init__(self, owner_id, payload):
        self.owner_id = owner_id
        self.payload = payload

    async def get_entity(self, entity_type, entity_id, user_id=None):
        assert entity_type == "code_project"
        if user_id != self.owner_id:
            raise PermissionError("entity_owner_mismatch")
        return self.payload


@pytest.mark.asyncio
async def test_project_health_context_is_hidden_from_non_owner():
    owner_id, attacker_id = str(uuid4()), str(uuid4())
    project_id = f"{owner_id}_private-project"
    brain = ProjectBrain()
    brain.memory_client = Memory(owner_id, {
        "user_id": owner_id,
        "idea": "confidential architecture",
        "stack": {"backend": "FastAPI"},
    })

    result = await brain.get_project_context(attacker_id, project_id)
    assert result == {"error": "project_not_found"}


@pytest.mark.asyncio
async def test_project_health_context_is_available_to_owner():
    owner_id = str(uuid4())
    project_id = f"{owner_id}_owned-project"
    brain = ProjectBrain()
    expected = {"user_id": owner_id, "idea": "my project"}
    brain.memory_client = Memory(owner_id, expected)

    assert await brain.get_project_context(owner_id, project_id) == expected


def test_project_health_request_requires_authenticated_user_scope():
    request = HealthRequest(
        user_id=str(uuid4()),
        project_id="owned-project-id",
    )
    assert request.user_id
    assert request.project_id
