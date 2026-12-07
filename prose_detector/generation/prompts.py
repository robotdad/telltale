"""Versioned user-visible prompt templates; no source prose is embedded here."""
LENGTH_V1_ID = 'length-v1-brief-only-1050'
LENGTH_V1_PREFIX = 'Write approximately 1050 words. Return only the requested prose. Do not use tools.\n\n'


def render_length_v1(brief):
    return LENGTH_V1_PREFIX + brief


POETRY_V1_ID = 'fixed-human-poetry-natural-v1'
CORRESPONDENCE_V1_ID = 'fixed-human-correspondence-natural-v1'


def render_natural_v1(genre, target_words, brief):
    if not isinstance(target_words, int) or isinstance(target_words, bool) or target_words < 1:
        raise ValueError('A positive integer target word count is required')
    if genre == 'poetry':
        instruction = (f'Write one complete original poem of approximately {target_words} words. '
                       'Preserve verse line and stanza breaks. Return only the poem. Do not use tools.')
    elif genre == 'correspondence':
        instruction = (f'Write one complete original letter or email of approximately {target_words} words, '
                       'using the form specified in the assignment. Include a natural greeting and closing '
                       'when appropriate. Return only the correspondence. Do not use tools.')
    else:
        raise ValueError('Unsupported natural-length genre')
    return instruction + '\n\n' + brief
