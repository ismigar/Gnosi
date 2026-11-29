import base64
import hashlib
from io import BytesIO

import pytest
from PIL import Image

from backend.services.agent_execution import run_sync
from backend.services.agent_execution_models import AgentOperation
from backend.services.agent_execution_scope import execution_scope
from backend.tests.test_agent_execution import install_workflow, runtime as runtime


def test_review_receives_only_its_bound_image(runtime, monkeypatch):
    output = BytesIO()
    Image.new('L', (40, 20), 255).save(output, 'PNG')
    png = output.getvalue()
    scope, snapshot = runtime
    calls = install_workflow(monkeypatch, ['{"answer":"legible"}'])
    request = AgentOperation(skill_id=snapshot.skill_ids[0], operation='knowledge.process-source.phase',
                             input='Read the excerpt', max_model_calls=1,
                             data={'reading_crop_sha256': hashlib.sha256(png).hexdigest()})
    with execution_scope(scope):
        with pytest.raises(ValueError, match='original bounded PDF crop'):
            run_sync(request, snapshot=snapshot, reading_crop=png+b'altered')
        assert not calls
        run_sync(request, snapshot=snapshot, reading_crop=png)
        with pytest.raises(ValueError, match="original bounded PDF crop"):
            run_sync(request, snapshot=snapshot)
    text, image = calls[0]['messages'][0].content
    assert 'Read the excerpt' in text['text']
    assert base64.b64decode(image['image_url']['url'].split(',')[1]) == png
