def compare_editions(previous, proposed):
    differences = []
    for key in sorted(previous.keys() | proposed.keys(), key=int):
        before = previous.get(key)
        after = proposed.get(key)
        if before is None:
            classification = 'added'
        elif after is None:
            classification = 'removed'
        elif before == after:
            classification = 'retained'
        else:
            classification = 'redirected'
        differences.append({
            'digit': int(key),
            'old_recording_id': before,
            'new_recording_id': after,
            'classification': classification,
        })
    return differences
