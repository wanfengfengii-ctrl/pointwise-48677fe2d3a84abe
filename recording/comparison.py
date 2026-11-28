def texts_match(expected, actual):
    return expected == actual


def compare_takes(items, takes):
    items_by_id = {item['item_id']: item for item in items}
    first_by_item = {}
    for take in takes:
        first_by_item.setdefault(take['item_id'], take)

    sequence_differences = []
    text_differences = []
    eligible_originals = {}
    for observed_sequence, (item_id, take) in enumerate(first_by_item.items(), start=1):
        item = items_by_id[item_id]
        ordered = observed_sequence == item['sequence']
        exact = texts_match(item['text'], take['text'])
        if not ordered:
            sequence_differences.append({
                'item_id': item_id,
                'take_id': take['take_id'],
                'observed_sequence': observed_sequence,
                'expected_sequence': item['sequence'],
                'expected_item_at_observed_sequence': items[observed_sequence - 1]['item_id'],
            })
        if not exact:
            text_differences.append({
                'item_id': item_id,
                'take_id': take['take_id'],
                'expected': item['text'],
                'actual': take['text'],
            })
        if ordered and exact:
            eligible_originals[item_id] = take

    return {
        'read_item_ids': list(first_by_item),
        'missing_item_ids': [item_id for item_id in items_by_id if item_id not in first_by_item],
        'first_takes': list(first_by_item.values()),
        'sequence_differences': sequence_differences,
        'text_differences': text_differences,
        'eligible_originals': eligible_originals,
    }
