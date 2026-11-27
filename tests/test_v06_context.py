import json

import pytest

from signal_studio.intelligence import ContextBudgetError, LocalModel, ResilientModel
from signal_studio.learning import add, review, synthesize


def test_context_reserves_output_and_avoids_cpu_fallback(tmp_path):
    model = LocalModel(tmp_path, 'qwen3vl8', object(), context=12288)
    model.prompt_tokens = lambda _: 12000
    model._request_once = lambda *args: pytest.fail('An oversized prompt reached completion.')
    wrapper = ResilientModel(tmp_path, model.pack, object(), {}, False, 'Vulkan', '')
    wrapper.current = model
    messages = [{'role': 'user', 'content': 'reference'}]
    assert not wrapper.fits(messages, 600)
    with pytest.raises(ContextBudgetError) as err:
        wrapper.request(messages, max_tokens=600)
    assert (err.value.prompt, err.value.output, err.value.capacity) == (12000, 600, 12288)
    assert wrapper.backend == 'Vulkan'


def test_reference_synthesis_aligns_speech_and_links_chapters():
    class Model:
        def request(self, messages, max_tokens, schema):
            task, raw = messages[-1]['content'].split('\n', 1)
            body = json.loads(raw)
            if 'across windows' in task:
                ids = [window['ids'][0] for window in body['windows']]
                assert ids == [0, 1]
            else:
                ids = [body['id']]
                assert [s['text'] for s in body['speech']] == [f"chapter {body['id']}"]
            return json.dumps({'principles':[{'technique':'Contrast the two setups', 'evidence_ids':ids}], 'uncertainty':''})

    class Control:
        def status(self, stage):
            pass

    obs = [{'start':0,'end':150,'observation':{'chapters':[
        {'start':0,'end':75,'summary':'First'}, {'start':75,'end':150,'summary':'Second'}]}}]
    speech = [{'start':1,'end':2,'text':'chapter 0','confidence':.9},
              {'start':76,'end':77,'text':'chapter 1','confidence':.9},
              {'start':78,'end':79,'text':'unreliable','confidence':.3}]
    examples, principles = synthesize(Model(), obs, speech, '', Control())
    assert [item['end'] for item in examples] == [75, 150]
    assert principles[0]['evidence_ids'] == [0, 1]


def test_metadata_cannot_be_approved(store):
    rid = add(store, 'https://example.com/watch?v=no-media')
    assert store.rows('SELECT state FROM learning WHERE id=?', (rid,))[0]['state'] == 'metadata'
    with pytest.raises(ValueError, match='no successful analysis'):
        review(store, rid, 'approved')


def test_empty_reference_result_is_not_learned(store, media):
    rid = add(store, str(media), instruction='Look for pacing', authorized=True)
    store.execute("UPDATE learning SET state='review' WHERE id=?", (rid,))
    with pytest.raises(ValueError, match='No reusable techniques'):
        review(store, rid, 'approved', 'Look for pacing')
