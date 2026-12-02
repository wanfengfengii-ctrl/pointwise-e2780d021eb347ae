from guide_support import identifier, text


def validate_recording(recording_id, title, content):
    identifier(recording_id)
    text(title)
    text(content)
    return {'recording_id': recording_id, 'title': title, 'content': content}


def same_recording_content(saved, proposed):
    return saved['title'] == proposed['title'] and saved['content'] == proposed['content']
