from media.readback import get_recording


def _play_index(plays, turn_id, differences, swap_seqs):
    first = {}
    for play in plays:
        if play['turn_id'] != turn_id:
            differences.append({'kind': 'play_turn_mismatch', 'play_seq': play['seq']})
            continue
        if play['seq'] in swap_seqs:
            # A swapped sentence is a legitimate second play of the key.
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


def _swap_prompt_index(swap, plays):
    """Map seq -> (play, record) for the swap's spoken sentences; bound pairs too."""
    if not swap:
        return {}, None
    entries = {event['seq']: event for event in plays}
    sentences = {}
    for record in swap['plays']:
        play = entries.get(record['seq'])
        if play is not None:
            sentences[record['seq']] = (play, record)
    bound = None
    if swap['status'] == 'effective':
        bound = {record['digit']: record['seq'] for record in swap['plays']}
    return sentences, bound


def _swap_selection_matches(selection, bound, sentences):
    source = selection['source']
    seq = source['play_seq']
    if bound is None or seq not in sentences:
        return False
    play, _record = sentences[seq]
    if bound.get(selection['digit']) != seq:
        return False
    return (
        source['prompt_id'], source['delivery_id'], selection['recording']['recording_id'],
    ) == (
        play['prompt_id'], play['request_id'], play['recording_id'],
    )


def reconcile_case(db, case):
    call = case['call']
    plays = sorted(case['plays'], key=lambda event: event['seq'])
    differences = []
    sentences, bound = _swap_prompt_index(case.get('swap'), plays)
    first = _play_index(plays, call['turn_id'], differences, set(sentences))
    recording_ids = {event['recording_id'] for event in plays}
    matched_plays = set()
    for selection in case['selections']:
        recording_ids.add(selection['recording']['recording_id'])
        identity = {'selection_id': selection['request_id'], 'selection_seq': selection['selection_seq']}
        if (selection['call_id'], selection['turn_id']) != (call['call_id'], call['turn_id']):
            differences.append(dict(identity, kind='selection_turn_mismatch'))
            continue
        if selection['source'].get('play_seq') in sentences:
            if _swap_selection_matches(selection, bound, sentences):
                matched_plays.add(selection['source']['play_seq'])
            else:
                differences.append(dict(identity, kind='selection_source_mismatch',
                                        expected_play_seq=selection['source'].get('play_seq')))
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
    result = {
        'call': call,
        'plays': plays,
        'selections': case['selections'],
        'recordings': recordings,
        'unmatched_play_seqs': [play['seq'] for play in plays if play['seq'] not in matched_plays],
        'differences': differences,
    }
    if case.get('swap') is not None:
        result['swap'] = case['swap']
    return result
