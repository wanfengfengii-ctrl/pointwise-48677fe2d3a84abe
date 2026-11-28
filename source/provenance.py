from source.breakpoints import read_original_breakpoint
from source.segments import read_original_segment


def original_segment_origin(db, original_segment_id):
    segment = read_original_segment(db, original_segment_id)
    return {
        'type': 'original_segment',
        'original_segment_id': segment['original_segment_id'],
        'manuscript_id': segment['manuscript_id'],
        'original_index': segment['original_index'],
    }


def original_breakpoint_origin(db, breakpoint_id):
    breakpoint = read_original_breakpoint(db, breakpoint_id)
    return dict(breakpoint, type='original_breakpoint')
