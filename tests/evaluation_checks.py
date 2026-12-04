"""Offline integration checks against the upstream code installed in the image.

Exercise the real Flask request parser and TaskConfig, replacing only execution
of downloaded benchmarks. Then check actual OpenAI request serialization with a
mock HTTP transport (no endpoint, dataset download or credentials required).
"""
import copy
import json
import os
from unittest.mock import patch

import httpx
from flask import jsonify
from evalscope.api.messages import ChatMessageUser
from evalscope.api.model import GenerateConfig
from evalscope.models.openai_compatible import OpenAICompatibleAPI
from evalscope.service import create_app

for key in ('OMLX_MODEL', 'OPENAI_API_KEY', 'OPENAI_API_BASE_URL',
            'EVALSCOPE_API_KEY', 'EVALSCOPE_BASE_URL'):
    assert not os.environ.get(key), f'{key} must be unset for the startup test'

app = create_app(outputs='/data/outputs')
client = app.test_client()
assert client.get('/health').status_code == 200
captured = []


def capture(task_id, config, **kwargs):
    captured.append(config)
    return jsonify(status='completed', task_id=task_id)


payload = {
    'model': 'tested-model-a',
    'api_url': 'http://server-a.example:8000/v1',
    'api_key': 'test-key-a',
    'datasets': ['mmlu'],
    'dataset_args': {'mmlu': {'subset_list': ['abstract_algebra']}},
    'limit': 1,
    'generation_config': {'max_tokens': 128, 'reasoning_effort': 'low',
                          'temperature': 0.2, 'top_p': 0.9, 'stream': False},
    'judge': {'strategy': 'llm', 'models': [{
        'model_id': 'separate-judge', 'api_url': 'http://judge.example:8000/v1',
        'api_key': 'judge-test-key', 'eval_type': 'openai_api',
        'generation_config': {'max_tokens': 64},
    }]},
}
with patch('evalscope.service.blueprints.eval._execute_task', side_effect=capture):
    for suffix in ('a', 'b'):
        current = copy.deepcopy(payload)
        current.update(model=f'tested-model-{suffix}',
                       api_url=f'http://server-{suffix}.example:8000/v1',
                       api_key=f'test-key-{suffix}')
        response = client.post('/api/v1/eval/invoke', json=current,
                               headers={'EvalScope-Task-Id': f'config-{suffix}'})
        assert response.status_code == 200, response.get_json()
    invalid = copy.deepcopy(payload)
    invalid['generation_config']['max_tokens'] = 0
    assert client.post('/api/v1/eval/invoke', json=invalid,
                       headers={'EvalScope-Task-Id': 'invalid'}).status_code == 400
assert len(captured) == 2

requests = []


def respond(request):
    body = json.loads(request.content)
    requests.append((str(request.url), request.headers['authorization'], body))
    return httpx.Response(200, json={
        'id': 'mock-completion', 'object': 'chat.completion', 'created': 0,
        'model': body['model'],
        'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': '4'},
                     'finish_reason': 'stop'}],
        'usage': {'prompt_tokens': 4, 'completion_tokens': 1, 'total_tokens': 5},
    })


def generate(model, url, key, config):
    with httpx.Client(transport=httpx.MockTransport(respond)) as http:
        api = OpenAICompatibleAPI(model_name=model, base_url=url, api_key=key,
                                  http_client=http)
        result = api.generate([ChatMessageUser(content='What is 2 + 2?')], [], 'auto', config)
        assert result.message.content == '4'


for suffix, config in zip(('a', 'b'), captured):
    assert config.model == f'tested-model-{suffix}'
    assert config.eval_type == 'openai_api'
    assert config.dataset_args['mmlu']['subset_list'] == ['abstract_algebra']
    generate(config.model, config.api_url, config.api_key.get_secret_value(), config.generation_config)
    url, auth, body = requests[-1]
    assert url == f'http://server-{suffix}.example:8000/v1/chat/completions'
    assert auth == f'Bearer test-key-{suffix}'
    assert body['model'] == config.model
    assert body['max_tokens'] == 128 and body['reasoning_effort'] == 'low'
    assert body['temperature'] == 0.2 and body['top_p'] == 0.9
    assert config.judge.strategy == 'llm'
    judge = config.judge.models[0]
    assert judge.model_id == 'separate-judge'
    assert judge.api_key.get_secret_value() == 'judge-test-key'

judge = captured[-1].judge.models[0]
generate(judge.model_id, judge.api_url, judge.api_key.get_secret_value(),
         GenerateConfig(**judge.generation_config))
url, auth, body = requests[-1]
assert url == 'http://judge.example:8000/v1/chat/completions'
assert auth == 'Bearer judge-test-key'
assert body['model'] == 'separate-judge' and body['max_tokens'] == 64
assert 'reasoning_effort' not in body
print('Passed: no-default startup, per-run connections, subject/generation configuration, separate judge transport')
