import json

import pytest

from signal_studio.director import propose_sequence
from signal_studio.plans import make_plan
from signal_studio.preferences import normalize
from signal_studio.structured import StructuredOutputError


class ScriptedModel:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.calls = []

    def request(self, messages, max_tokens, schema):
        self.calls.append((messages, max_tokens, schema))
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response if isinstance(response, str) else json.dumps(response)


def chapter(left, right, *times):
    return {'start': left, 'end': right, 'summary': 'Visible gameplay', 'frame_times': times,
            'events': [{'frame_ids': [i], 'description': f'Gameplay moment {i}'} for i in range(len(times))]}


def choice(window=0, event=0, **overrides):
    return {'window_id': window, 'visual_event_ids': [event], 'purpose': 'action',
            'reason': 'Retain the visible action', 'speed': 1, 'zoom': 1, 'freeze': 0, **overrides}


def answer(*edits, **overrides):
    return {'edits': list(edits), 'confidence': .9, 'reason': 'Visible progression', 'reorder_reason': '', **overrides}


def run(model, chapters, *, segments=(), candidate=None, **options):
    candidate = candidate or {'start': 0, 'end': chapters[-1]['end']}
    return propose_sequence(model, candidate, segments, {'temporal': {'chapters': chapters}},
                            normalize({'creative_mode': 'Montage', **options}))


def test_id_only_plan_resolves_deterministically_and_keeps_renderer_contract():
    windows = [chapter(0, 20, 10), chapter(20, 40, 30)]
    reply = answer(choice(context_refs=[{'window_id': 1, 'event_id': 0}]))
    model = ScriptedModel(reply, reply)
    first = run(model, windows)
    assert first == run(model, windows)
    assert first['ranges'] == [[8, 12.001]]
    assert first['selections'] == reply['edits']
    messages, _, schema = model.calls[0]
    fields = schema['properties']['edits']['items']['properties']
    assert not {'start', 'end'} & fields.keys()
    assert 'cut_anchors' not in messages[1]['content']
    opts = normalize({'creative_mode': 'Montage'})
    plan = make_plan({'start': 0, 'end': 40}, [], [], [], opts, {'narrative': first})
    assert plan['spans'] == first['edits']


def test_detail_and_other_windows_use_local_ids_with_quality_exclusions():
    detail = chapter(60, 80, 71)
    windows = [chapter(0, 40, 10, 16), chapter(40, 60, 50), {**chapter(60, 80, 68), 'detail': detail}]
    candidate = {'start': 0, 'end': 80, 'quality_exclusions': [{'start': 42, 'end': 51}]}
    model = ScriptedModel(answer(choice(1)), answer(choice(), choice(2, 1)))
    result = run(model, windows, candidate=candidate)
    assert [w['id'] for w in result['source_windows']] == [0, 2]
    assert result['ranges'] == [[8, 12.001], [69, 73.001]]
    assert 'Correct this error' in model.calls[1][0][-1]['content']


def test_fit_compacts_across_source_instead_of_only_showing_early_windows():
    class FitModel(ScriptedModel):
        def fits(self, messages, max_tokens):
            return len(messages[1]['content']) < 2700

    windows = [chapter(i * 20, (i + 1) * 20, i * 20 + 10) for i in range(50)]
    model = FitModel(answer(choice(0), choice(49)))
    result = run(model, windows)
    ids = [w['id'] for w in result['source_windows']]
    assert 2 < len(ids) < 32 and ids[0] == 0 and ids[-1] == 49
    assert len(model.calls) == 1


def test_no_context_fit_fails_without_requesting_or_fabricating_a_plan():
    model = ScriptedModel()
    model.fits = lambda messages, max_tokens: False
    with pytest.raises(StructuredOutputError, match='minimal Director evidence'):
        run(model, [chapter(0, 20, 10)])
    assert not model.calls


@pytest.mark.parametrize('bad', [
    '{"edits":', StructuredOutputError('provider rejected truncated JSON'),
    answer(choice(start=8, end=12)), answer(choice(1, 1)),
    answer(choice(context_refs=[{'window_id': 1, 'event_id': 1}])),
    answer(choice(zoom=1.1)), answer(choice(reason='Deadpan delivery')), answer(choice(), confidence=.4),
])
def test_bad_responses_recover_once_then_fail_closed(bad):
    windows = [chapter(0, 20, 10, 16), chapter(20, 40, 30)]
    model = ScriptedModel(bad, bad)
    with pytest.raises(StructuredOutputError, match='after bounded recovery'):
        run(model, windows, features={'dynamic_zoom': False})
    assert len(model.calls) == 2


def test_speech_boundary_and_montage_context_are_resolved_in_window():
    windows = [chapter(0, 20, 10)]
    speech = [{'start': 7.3, 'end': 11.8, 'text': 'A complete line', 'uncertain': True},
              {'start': 11.7, 'end': 13.6, 'text': 'Overlapping line', 'confidence': .95}]
    model = ScriptedModel(answer(choice()))
    result = run(model, windows, segments=speech)
    assert result['ranges'] == [[7.3, 13.6]]
    assert 'A complete line' not in model.calls[0][0][1]['content']
    assert 'Overlapping line' in model.calls[0][0][1]['content']
    impossible = ScriptedModel(answer(choice()), answer(choice()))
    with pytest.raises(StructuredOutputError, match='complete speech'):
        run(impossible, windows, segments=[{'start': -1, 'end': 21, 'text': 'Crosses both edges'}])


def test_distinct_cores_trim_padding_but_reorder_does_not_permit_overlap():
    windows = [chapter(0, 20, 8, 11)]
    reordered = answer(choice(0, 1), choice(), reorder_reason='An explicitly contextualized callback')
    result = run(ScriptedModel(reordered), windows, allow_reorder=True)
    later, earlier = result['ranges']
    assert earlier[1] == later[0] and 8 < earlier[1] < 11
    bad = answer(choice(), choice(), reorder_reason='A callback')
    with pytest.raises(StructuredOutputError, match='overlap'):
        run(ScriptedModel(bad, bad), windows, allow_reorder=True)
    with pytest.raises(StructuredOutputError, match='source order'):
        run(ScriptedModel(reordered, reordered), windows)


def test_sparse_chapter_samples_do_not_generate_an_ungrounded_bridge():
    window = chapter(0, 75, 10, 38, 39, 68)
    window['events'] = [{'frame_ids': [0, 1, 2, 3], 'description': 'Repeated gameplay'}]
    result = run(ScriptedModel(answer(choice())), [window])
    assert result['ranges'] == [[36, 41.001]]


def test_candidate_bounds_apply_to_single_legacy_temporal_observation():
    opts = normalize({'creative_mode': 'Montage'})
    candidate = {'start': 9, 'end': 16}
    semantic = {'temporal': chapter(0, 20, 5, 10, 18)}
    result = propose_sequence(ScriptedModel(answer(choice())), candidate, [], semantic, opts)
    assert result['ranges'] == [[9, 12.001]]
    assert result['source_windows'][0]['events'][0]['source_times'] == [10]


def test_output_duration_counts_slow_motion_and_freeze():
    windows = [chapter(10*i, 10*(i+1), 10*i + 5) for i in range(20)]
    too_long = answer(*(choice(i, purpose='context', speed=.8, freeze=1) for i in range(len(windows))))
    with pytest.raises(StructuredOutputError, match='output duration'):
        run(ScriptedModel(too_long, too_long), windows, features={'slow_motion': True, 'freeze_frame': True})
