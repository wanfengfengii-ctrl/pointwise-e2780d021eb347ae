from media.readback import get_recording


def _play_index(plays, turn_id, differences):
    first = {}
    for play in plays:
        if play['turn_id'] != turn_id:
            differences.append({'kind': 'play_turn_mismatch', 'play_seq': play['seq']})
            continue
        original = first.setdefault(play['digit'], play)
        if (play['first_seq'], play['prompt_id'], play['recording_id'], play['edition_id']) != (
            original['seq'], original['prompt_id'], original['recording_id'], original['edition_id'],
        ):
            differences.append({'kind': 'play_source_mismatch', 'play_seq': play['seq']})
    return first


def _selection_matches(selection, original):
    source = selection['source']
    return (
        source['play_seq'], source['prompt_id'], source['delivery_id'], source['edition_id'],
        selection['recording']['recording_id'],
    ) == (
        original['seq'], original['prompt_id'], original['request_id'], original['edition_id'],
        original['recording_id'],
    )


def reconcile_case(db, case):
    call = case['call']
    plays = sorted(case['plays'], key=lambda event: event['seq'])
    differences = []
    first = _play_index(plays, call['turn_id'], differences)
    recording_ids = {event['recording_id'] for event in plays}
    matched_plays = set()
    for selection in case['selections']:
        recording_ids.add(selection['recording']['recording_id'])
        identity = {'selection_id': selection['request_id'], 'selection_seq': selection['selection_seq']}
        if (selection['call_id'], selection['turn_id']) != (call['call_id'], call['turn_id']):
            differences.append(dict(identity, kind='selection_turn_mismatch'))
            continue
        original = first.get(selection['digit'])
        if original is None:
            differences.append(dict(identity, kind='selection_first_play_missing'))
        elif not _selection_matches(selection, original):
            differences.append(dict(identity, kind='selection_source_mismatch', expected_play_seq=original['seq']))
        else:
            matched_plays.add(original['seq'])
    recordings = {}
    for recording_id in sorted(recording_ids):
        recording = get_recording(db, recording_id)
        if recording is None:
            differences.append({'kind': 'recording_missing', 'recording_id': recording_id})
        else:
            recordings[recording_id] = recording
    for selection in case['selections']:
        saved = selection['recording']
        original = recordings.get(saved['recording_id'])
        if original is not None and (saved['title'], saved['content']) != (original['title'], original['content']):
            differences.append({'kind': 'selection_recording_mismatch', 'selection_id': selection['request_id']})
    return {
        'call': call,
        'plays': plays,
        'selections': case['selections'],
        'recordings': recordings,
        'unmatched_play_seqs': [play['seq'] for play in plays if play['seq'] not in matched_plays],
        'differences': differences,
    }
