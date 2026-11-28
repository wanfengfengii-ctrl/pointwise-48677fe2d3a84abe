from source.provenance import original_segment_origin


def assemble_reading_order(db, version, cues):
    cues_by_breakpoint = {}
    for cue in cues:
        item = {'kind': 'cue', 'text': cue['text'], 'origin': cue['origin']}
        cues_by_breakpoint.setdefault(cue['breakpoint_id'], []).append(item)

    # The revision view is ordered even when several anchors have the same reading position.
    positions = {}
    for relation in version['breakpoints']:
        positions.setdefault(relation['position'], []).extend(
            cues_by_breakpoint.get(relation['breakpoint_id'], ()),
        )

    reading = []
    for position, segment in enumerate(version['segments']):
        reading.extend(positions.get(position, ()))
        if 'original_segment_id' in segment:
            origin = original_segment_origin(db, segment['original_segment_id'])
        else:
            origin = segment['origin']
        reading.append({'kind': 'segment', 'text': segment['text'], 'origin': origin})
    reading.extend(positions.get(len(version['segments']), ()))
    return reading
