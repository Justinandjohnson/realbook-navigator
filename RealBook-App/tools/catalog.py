"""The one catalog of every action the coach can take, and who may take it.

This is the single description of the app's actions. Nothing else may describe
one: the chat/coach tool list, the OpenAI Realtime session and the bridge that
Claude or Codex drive all read from here, so a name cannot exist in one place
and drift in another, and a capability cannot be added without appearing at
every door that can drive it.

Three surfaces, one catalog:

* ``voice``  - the app's own coach, speaking over the Realtime API.
* ``claude`` - Claude reaching the page through the header-gated bridge.
* ``codex``  - the same bridge, driven by Codex.

A surface is handed only the actions it can actually drive. A tool whose
upstream is missing (no key for the listening judge, say) is LEFT OUT rather
than offered and then refused, because a refusal wastes a turn and teaches the
model to stop trying.

Two rules keep a session alive and are enforced by the tests, not by hope:

* No parameter may carry a ``pattern``. A Unicode character class in one tool
  schema has already made every Realtime session fail in a sibling project with
  "Failed to create Realtime token", and the failure names nothing useful.
* The Realtime payload is measured: instructions plus the voice surface's own
  schemas must stay under the provider's character gate. Growth is caught here,
  before a session is attempted.
"""
from __future__ import annotations

SURFACES = ("voice", "claude", "codex")

# The character budget the Realtime session body must fit inside. Measured, not
# guessed: instructions plus the voice surface's schemas, compared by a test.
REALTIME_BUDGET = 52_000

# What an action needs before it can work at all. A surface that cannot supply
# the requirement is not offered the tool.
_REQUIRES = {
    "judge_take": "openai",      # gpt-audio listens to the recording
    "last_take": "recording",    # there is no take until one is recorded
}

# Learner progress is saved only through the in-app coach.
# Actions deliberately left off a surface. Nothing is excluded today: an external
# agent that plans a lesson needs to record where the player got to, or the app
# forgets them between sessions - so save_lesson_checkpoint is open on every door.
_NOT_DRIVEN = {}


def catalog():
    """Every action, in catalog order, in the chat shape the app already uses."""
    return [dict(t) for t in TOOLS]


def _allowed(entry, surface, available):
    name = entry["function"]["name"]
    if surface not in SURFACES:
        raise ValueError("%r is not a surface this app has (it has %s)"
                         % (surface, ", ".join(SURFACES)))
    if surface in _NOT_DRIVEN.get(name, ()):
        return False
    need = _REQUIRES.get(name)
    if need and available is not None and not available.get(need, True):
        return False
    return True


def for_surface(surface, available=None):
    """The entries one surface is handed.

    ``available`` maps a requirement name to whether it is met right now; a tool
    whose requirement is unmet is left out. Passing None means "assume all met",
    which is what a test or a listing wants.
    """
    return [t for t in TOOLS if _allowed(t, surface, available)]


def as_tools(surface, available=None):
    """The chat-completions shape, filtered to one surface."""
    return for_surface(surface, available)


def as_realtime(surface="voice", available=None):
    """The Realtime shape: the same keys one level up.

    Realtime rejects the nested chat form with
    "Missing required parameter: 'session.tools[0].name'".
    """
    out = []
    for t in for_surface(surface, available):
        fn = t.get("function") or t
        out.append({
            "type": "function",
            "name": fn.get("name"),
            "description": fn.get("description", ""),
            "parameters": fn.get("parameters") or {"type": "object", "properties": {}},
        })
    return out


def names(surface="voice", available=None):
    """Just the names a surface is handed, in order."""
    return [t["function"]["name"] for t in for_surface(surface, available)]


def is_tool(name):
    """Whether the catalog knows this action at all."""
    return any(t["function"]["name"] == name for t in TOOLS)


TOOLS = [
    {"type": "function", "function": {
        "name": 'read_screen',
        "description": "What the user is looking at RIGHT NOW (instrument, open panel, open song, open scale and its root, chart page). Call this first whenever the user says 'this', 'it', or asks about what is on screen.",
        "parameters": {'properties': {}, 'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'brief_page',
        "description": "A SHORT, spoken orientation to the page that is open right now: the tune, its key and form, what the chart shows, and where the player is in their practice. Call this when the user says 'brief me on this', 'tell me what I'm looking at', 'read me this page', or presses the 'Read me this page' button. Returns a ready one-line 'brief' to say out loud in one to three sentences - never read the fields or the chart's changes back word for word.",
        "parameters": {'properties': {}, 'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'find_tune',
        "description": 'Look a tune up in the real index. Returns real rows with book, printed page and chart page. Use this for ANY factual question about a tune; never answer from memory.',
        "parameters": {'properties': {'q': {'description': 'tune title, fuzzy is fine', 'type': 'string'}},
         'required': ['q'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'open_tune',
        "description": "Open a tune's chart on the user's screen.",
        "parameters": {'properties': {'book': {'description': 'optional book key: rb1 rb2 nrb1 nrb2 nrb3',
                                 'type': 'string'},
                        'q': {'description': 'tune title', 'type': 'string'}},
         'required': ['q'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'get_scale',
        "description": "Full detail for one scale or mode: the interval recipe, the chords it fits, a plain-English 'what it sounds like', where to use it and a practice tip.",
        "parameters": {'properties': {'id': {'description': 'scale id, e.g. dorian, mixolydian, blues',
                               'type': 'string'}},
         'required': ['id'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'open_scale',
        "description": "Show a scale on the user's screen, spelled out in a chosen root, with the notation drawn and the note names shown.",
        "parameters": {'properties': {'id': {'description': 'scale id, e.g. dorian', 'type': 'string'},
                        'root': {'description': 'note name, e.g. C, Eb, F#, Bb', 'type': 'string'}},
         'required': ['id'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'list_scales',
        "description": 'The full list of scales and modes you can teach, with their ids and families. Call this before get_scale or open_scale whenever you are not certain which scale id to use; never invent an id.',
        "parameters": {'properties': {}, 'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'list_exercises',
        "description": 'The practice shelf: the real exercise books that exist for tone, scales, modes, triads, intervals and rhythm, with titles and page counts. Call this before open_exercise, or when the player asks what to practise; never invent a book.',
        "parameters": {'properties': {'category': {'description': 'optional: one of tone, scales, modes, triads, '
                                                    'intervals, rhythm',
                                     'type': 'string'}},
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'open_exercise',
        "description": "Open a page of a practice book on the player's screen. Use it when the player needs something to actually work on - long tones, a scale routine, arpeggio drills.",
        "parameters": {'properties': {'category': {'enum': ['tone',
                                              'scales',
                                              'modes',
                                              'triads',
                                              'intervals',
                                              'rhythm'],
                                     'type': 'string'},
                        'measure': {'description': 'optional bar number to zoom in on; the page is '
                                                   'cropped to the line that bar sits on',
                                    'type': 'integer'},
                        'page': {'description': 'optional page number, defaults to 1',
                                 'type': 'integer'},
                        'q': {'description': 'optional title words to pick a particular book, e.g. '
                                             "'long tones' or 'Klosé'",
                              'type': 'string'}},
         'required': ['category'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'read_notation',
        "description": "Read the ACTUAL NOTES on a page of a practice book: every bar, with pitches and rhythms. Two readers work together - one reads printed notation, one checks the page - so the answer is either the notes (with how confident the reading is) or a plain refusal saying why that page cannot be read. Use it whenever you need to talk about what the music says ('what notes are in bar 3?', 'is that a C sharp or a D flat?', 'what does exercise 12 do?'). It reads printed notation only. When it refuses a page - rhythm-only staves, a two-column layout, a page of text - say so, and NEVER guess a note.",
        "parameters": {'properties': {'book': {'description': "optional title words to pick the book, e.g. 'Klosé' "
                                                "or 'berklee scales'",
                                 'type': 'string'},
                        'category': {'enum': ['tone',
                                              'scales',
                                              'modes',
                                              'triads',
                                              'intervals',
                                              'rhythm',
                                              'theory'],
                                     'type': 'string'},
                        'measure': {'description': 'optional: report only this bar', 'type': 'integer'},
                        'page': {'description': 'page number to read', 'type': 'integer'}},
         'required': ['category', 'page'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'find_in_book',
        "description": "Search INSIDE the practice books for an exercise, key or technique, and get the page to open. Use this instead of guessing a page number when the player asks where something is ('where are the diminished arpeggios?', 'which exercise is in F# minor?'). Only some books have a contents list yet - the result reports its own coverage, so say so plainly if the book the player wanted is not covered.",
        "parameters": {'properties': {'book': {'description': 'optional: words from a book title to search only that '
                                                'book',
                                 'type': 'string'},
                        'category': {'description': 'optional: one of tone, scales, modes, triads, '
                                                    'intervals, rhythm',
                                     'type': 'string'},
                        'q': {'description': "what to look for, e.g. 'diminished', 'F# minor', "
                                             "'overtone', 'No. 12'",
                              'type': 'string'}},
         'required': ['q'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'search_library',
        "description": "Search the WORDS inside every practice book. Returns real passages, each stamped with the book and page they came from. Use this to quote what a book actually says about a topic ('what does it say about tritone substitution?') or to find where a technique is explained. It reports its own coverage, so be honest if a book could not be searched. The result carries match_mode: 'exact' means every word was found on the page, 'broad' means these are the closest related pages - if it is 'broad', say the match is approximate. Pair it with read_page to read a hit in full, then open_exercise to put that page on the player's screen.",
        "parameters": {'properties': {'book': {'description': 'optional: words from a book title to search only that '
                                                'book',
                                 'type': 'string'},
                        'category': {'description': 'optional: one of tone, scales, modes, triads, '
                                                    'intervals, rhythm',
                                     'type': 'string'},
                        'q': {'description': "what to look for, e.g. 'tritone substitution', "
                                             "'diminished arpeggio', 'D dorian'",
                              'type': 'string'}},
         'required': ['q'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'read_page',
        "description": 'Read the FULL text of one page of a practice book (not just a snippet). Use it after search_library points you at a page, so you can read the whole passage, understand it, and build an explanation or a lesson from it. Every word comes from the book; quote it with the book and page. If the page has no readable text (a notation-only scan), has_text is false - say so and use read_notation or open_exercise instead.',
        "parameters": {'properties': {'category': {'description': 'one of tone, scales, modes, triads, intervals, '
                                                    'rhythm',
                                     'type': 'string'},
                        'idx': {'description': "the book's index on its shelf, as returned by "
                                               'search_library or list_exercises',
                                'type': 'integer'},
                        'page': {'description': '1-based page number', 'type': 'integer'}},
         'required': ['category', 'idx', 'page'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'show_fingering',
        "description": 'Draw the finger chart for one written note, in the reference panel on the right, and keep it up while you explain. Use this whenever the player asks how to finger a note, or when you are talking about a note in the tune they are looking at. Give the note as a written-pitch name like Bb3, C4, Eb5 or F#6 - the way it appears on their chart, not concert pitch. Saxophone only for now.',
        "parameters": {'properties': {'instrument': {'description': 'instrument id; defaults to saxophone',
                                       'type': 'string'},
                        'note': {'description': 'the written note, e.g. Bb3, C4, Eb5, F#6',
                                 'type': 'string'}},
         'required': ['note'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'make_lesson',
        "description": "Build a lesson plan and put it in the reference panel on the right. Use this whenever the player wants to learn about a key, a sound or a concept ('teach me everything about Bb', 'how do I get better at the blues', 'I want to work on minor ii-V-I'). The plan ties together the songs that use it, the scales to know, and the exact exercise pages and book passages to practise - all from real data, never invented. After you call it, teach from the steps it returns, one at a time.",
        "parameters": {'properties': {'key': {'description': 'optional key if they named one, e.g. Bb, Gm, F# minor',
                                'type': 'string'},
                        'topic': {'description': "what to build the plan around, e.g. 'Bb blues', "
                                                 "'minor ii-V-I', 'autumn leaves', 'turnarounds'",
                                  'type': 'string'}},
         'required': ['topic'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": "save_lesson_checkpoint",
        "description": "Save the selected instrument's next practice step and curriculum level. Call only after the player asks to save progress or confirms the exact checkpoint.",
        "parameters": {
            "type": "object",
            "properties": {
                "level": {"type": "integer", "minimum": 1, "maximum": 5},
                "next_step": {"type": "string", "minLength": 1, "maxLength": 500},
            },
            "required": ["level", "next_step"],
        }}},
    {"type": "function", "function": {
        "name": 'find_by_creator',
        "description": "Everything we hold by one composer, artist or author - the tunes they wrote or are famous for playing, and any practice books they wrote. Use it when the player asks about a creator ('show me everything by Wayne Shorter', 'what did Miles Davis write', 'teach me through Horace Silver'). It also returns real passages from the practice books that mention them, each stamped with book and page. Put the works on their screen with open_tune and teach through the tunes - never describe a composer from memory without a passage to back it. Only the New Real Book volumes carry a composer credit, so this is thin for the classic Real Books and empty for bass clef.",
        "parameters": {'properties': {'instrument': {'description': 'optional transposition; defaults to the one the '
                                                      'player is on',
                                       'type': 'string'},
                        'name': {'description': "the composer, artist or author, e.g. 'Miles Davis', "
                                                "'Wayne Shorter', 'Joe Henderson'",
                                 'type': 'string'}},
         'required': ['name'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'get_changes',
        "description": 'A machine summary of chord symbols and a provisional key. Check returned tune and edition before using it. Symbols are a flat sequence without measure boundaries. For exact measures use a verified chart grid or ask the player to check the printed symbols.',
        "parameters": {'properties': {'book': {'description': 'book id: rb1, rb2, nrb1, nrb2, nrb3',
                                 'type': 'string'},
                        'page': {'description': 'the PDF page number of the chart on screen',
                                 'type': 'integer'}},
         'required': ['book', 'page'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'key_drill',
        "description": "Show the scale and saxophone fingerings for a written key. Pass an independently confirmed key explicitly for a tune. The book and page fallback is a machine read and cannot verify the tune's key.",
        "parameters": {'properties': {'book': {'description': 'book key (rb1, rb2, nrb1, nrb2, nrb3) to read the key '
                                                'from',
                                 'type': 'string'},
                        'key': {'description': 'a key on its own, e.g. D, E flat, C minor, F#',
                                'type': 'string'},
                        'page': {'description': 'PDF page number of the chart to read the key from',
                                 'type': 'integer'}},
         'required': [],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'song_plan',
        "description": "Find practice ideas and shelf material for a tune. Give the title or chart book and PDF page, and optionally the part to practise. Any harmony is an inferred summary without bar alignment. For exact printed bars or roots, read the matching verified chart instead. Name the book and page of any drill you cite.",
        "parameters": {'properties': {'book': {'description': 'book key (rb1, rb2, nrb1, nrb2, nrb3) if opening by '
                                                'page',
                                 'type': 'string'},
                        'page': {'description': 'PDF page number of the chart', 'type': 'integer'},
                        'part': {'description': "the part to work on: a bar range like '9-16', or a "
                                                "section like 'the bridge'",
                                 'type': 'string'},
                        'title': {'description': 'the song title, e.g. Autumn Leaves',
                                  'type': 'string'}},
         'required': [],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'list_essentials',
        "description": 'The curated jam-essentials list: the tiers and the tunes in each, in the order they are meant to be learned. Use it when someone asks what to learn first, what the essential tunes are, or what is in the beginner list. It returns the tier names, each tune and its key. Pair it with open_tune to put a tune up.',
        "parameters": {'properties': {}, 'required': [], 'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'expand_page',
        "description": "Build on the figure printed on a practice-book page: the same notes sequenced up the key the page is written in, drawn on a staff and played. Every note comes from the page - nothing is invented. Use it when the player asks to expand, extend or build on an exercise they are looking at, and name the book and page when you speak.",
        "parameters": {'properties': {'bars': {'description': 'how many bars of the sequence, 1-4',
                                                'type': 'integer'},
                        'category': {'description': 'shelf category if not the page on screen, e.g. scales',
                                     'type': 'string'},
                        'idx': {'description': 'book number within that category',
                                'type': 'integer'},
                        'page': {'description': 'page of the book', 'type': 'integer'}},
         'required': [],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'get_tracks',
        "description": 'The practice links for one tune: a listen link, a backing track, a play-along, and reference sites. Calling it PUTS THEM ON SCREEN for the player to click, under the chart with a page open or on the coach tab otherwise. Use it whenever the player asks to hear the tune or something to play along with - never just say a link exists.',
        "parameters": {'properties': {'title': {'description': 'the song title, e.g. Autumn Leaves',
                                  'type': 'string'}},
         'required': ['title'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'list_creators',
        "description": 'Browse the composers and artists the books credit, ranked by how many of their tunes we hold. Use it when someone asks who is in the books, or wants ideas of whose music to learn; then use find_by_creator to open one. The classic Real Books carry no credits, so this is thin for them and empty for bass clef.',
        "parameters": {'properties': {'limit': {'description': 'how many to return, default 40', 'type': 'integer'},
                        'q': {'description': 'optional filter, part of a name', 'type': 'string'}},
         'required': [],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'get_song_guide',
        "description": 'Coach notes for a song: its key, form, what it teaches, and which scales to use where. Use before explaining how to solo over a tune.',
        "parameters": {'properties': {'q': {'description': 'tune title', 'type': 'string'}},
         'required': ['q'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'open_level',
        "description": 'Show one of the five learning-path levels (skills + songs).',
        "parameters": {'properties': {'n': {'description': 'level number 1-5', 'type': 'integer'}},
         'required': ['n'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'play_example',
        "description": 'Put a listen link on screen for the tune on the stand, or for what the player named. It appears under the chart, or on the coach tab if no page is open, ready to click. Use it when someone wants to hear an example.',
        "parameters": {'properties': {'q': {'description': "e.g. 'C dorian scale' or a tune title",
                              'type': 'string'}},
         'required': ['q'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'go_tab',
        "description": "Switch the main tab on the user's screen.",
        "parameters": {'properties': {'tab': {'enum': ['search', 'jam', 'coach', 'tools'], 'type': 'string'}},
         'required': ['tab'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'play_tune',
        "description": "Play the player's own recording of a tune, following it on screen. The app ships no audio: a recording has to have been added first, and if there is none this says so rather than pretending. Use it when the user says 'play it', 'let me hear it' or 'run it'.",
        "parameters": {'properties': {'q': {'description': 'optional tune title; omit to play the tune already open',
                              'type': 'string'}},
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'stop_playback',
        "description": 'Stop the recording, or pause it.',
        "parameters": {'properties': {'action': {'enum': ['stop', 'pause'], 'type': 'string'}}, 'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'set_speed',
        "description": "Change how fast the recording plays WITHOUT changing the pitch, so a fast head can be worked up to. 1 is the record's own speed; 0.5 is half speed. Use for 'slow it down', 'take it slower', 'speed it up'.",
        "parameters": {'properties': {'speed': {'description': '0.25 to 2; 1 is normal', 'type': 'number'}},
         'required': ['speed'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'set_loop',
        "description": "Loop a section of the recording. Give it either in whole BARS (from/to, the way a player speaks - 'loop the bridge', 'bars 3 to 7') or in SECONDS from the start of the audio (a/b). Bars need a bar map on the page; without one, say so and offer map_bars. When following the chart, the looped bars are the ones highlighted.",
        "parameters": {'properties': {'a': {'description': 'loop start in seconds', 'type': 'number'},
                        'b': {'description': 'loop end in seconds', 'type': 'number'},
                        'from': {'description': 'first bar of the loop (1-based)', 'type': 'integer'},
                        'on': {'description': 'false clears the loop', 'type': 'boolean'},
                        'to': {'description': "last bar of the loop; defaults to 'from'",
                               'type': 'integer'}},
         'required': [],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'follow_chart',
        "description": 'Turn the chart highlight on or off while the recording plays, so the bars being heard are boxed on the page. Optional and off by default. With no bar map it says so and highlights nothing - never guesses.',
        "parameters": {'properties': {'on': {'type': 'boolean'}}, 'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'map_bars',
        "description": 'Start making a bar map: the recording plays and the player taps the start of each bar on the page, which is what lets the highlight follow the right page. Only offer this to the user; the taps are theirs.',
        "parameters": {'properties': {}, 'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'transpose_chart',
        "description": "Move a tune's machine-read changes into another key and show them. Use for 'play it in F', 'put this in a friendlier key'. The printed page itself cannot be re-keyed; this is the chord list beside it.",
        "parameters": {'properties': {'key': {'description': 'concert key, e.g. F, Bb, Eb, F#', 'type': 'string'}},
         'required': ['key'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'metronome',
        "description": "Start, stop or set the built-in metronome (40-240 bpm). Use for 'give me a click', 'metronome at 120', 'count me in'.",
        "parameters": {'properties': {'beats': {'description': 'beats per bar, 2 to 7', 'type': 'integer'},
                        'bpm': {'description': '40 to 240', 'type': 'integer'},
                        'on': {'description': 'start (true) or stop (false)', 'type': 'boolean'}},
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'tuner',
        "description": "Start or stop the built-in microphone tuner, which names the note and how many cents off it is. Use for 'am I in tune', 'check my A'.",
        "parameters": {'properties': {'on': {'type': 'boolean'}}, 'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'play_band',
        "description": "Play the tune that is open with a band: the app plays an arrangement of its chord chart in the chosen style. Use for 'play with the band', 'give me a backing track', 'comp for me', 'let me play along'. Set the style and tempo first with set_style and set_tempo if the player asked for one.",
        "parameters": {'properties': {'style': {'description': 'optional style id; see the six styles the panel '
                                                 'offers',
                                  'type': 'string'},
                        'tempo': {'description': 'optional tempo in BPM', 'type': 'integer'}},
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'set_style',
        "description": "Choose the band's style before playing it. Use for 'play it as a bossa', 'make it a ballad', 'swing it', 'a jazz waltz'. Call without a style to hear the list of six.",
        "parameters": {'properties': {'style': {'description': 'one of swing-medium, swing-up, ballad, bossa, samba, '
                                                 'waltz',
                                  'type': 'string'}},
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'set_tempo',
        "description": "Set the tempo the band will play at, in BPM (20 to 400). Use for 'take it at 140', 'slow it down to 90'.",
        "parameters": {'properties': {'bpm': {'description': '20 to 400 beats per minute', 'type': 'integer'}},
         'required': ['bpm'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'count_in',
        "description": "Set how many bars of click the band plays before the tune starts - 0, 1 or 2. Use for 'count me in', 'give me two bars'.",
        "parameters": {'properties': {'bars': {'description': '0, 1 or 2', 'type': 'integer'}},
         'required': ['bars'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'log_practice',
        "description": 'Record that the player worked on a tune today, so their practice log and streak stay true. Use when they say they practised, shedded, or worked on a tune.',
        "parameters": {'properties': {'tune': {'description': "the tune's name; leave out to log the tune that is "
                                                'open',
                                 'type': 'string'}},
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'practice_log',
        "description": "Read the player's practice log: how many days in a row they have practised and which tunes they logged most recently. Use for 'how is my streak', 'what have I been practising'.",
        "parameters": {'properties': {}, 'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'what_to_play',
        "description": "Suggest what to practise today, from the player's own practice log together with the jam-essential standards and the learning path. Every suggestion carries the reason for it. Use for 'what should I play', 'what should I practise today'.",
        "parameters": {'properties': {}, 'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'read_annotations',
        "description": 'Read what the player has marked on the chart that is open: the bars they have highlighted and the notes they have left. Use when they ask what they marked, or before adding to it.',
        "parameters": {'properties': {}, 'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'note_chart',
        "description": 'Leave a written note on the open chart page for the player to find later. Pass bar to pin it beside a numbered bar when a bar map exists; without a bar it goes near the top of the page. Use when they ask you to remember something about the tune, or to write something on the chart.',
        "parameters": {'properties': {'bar': {'description': 'Bar number to pin the note to, if known.',
                                'type': 'integer'},
                        'text': {'description': "The note itself, in the player's words.",
                                 'type': 'string'}},
         'required': ['text'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'highlight_bars',
        "description": 'Highlight a run of bars on the open chart page, the way the player would drag across them. Needs a bar map on the page - if there is none, say so and offer to make one with map_bars. Use when they say to mark, highlight or box some bars.',
        "parameters": {'properties': {'from': {'description': 'First bar of the run.', 'type': 'integer'},
                        'to': {'description': 'Last bar of the run; the same as from for one bar.',
                               'type': 'integer'}},
         'required': ['from'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'clear_annotations',
        "description": 'Remove every highlight and note from the open chart page. Use only when they ask to clear the page, never to tidy up on your own.',
        "parameters": {'properties': {}, 'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'read_chart_grid',
        "description": 'Read the current editable, measure-aligned chord grid: tune, key, and each numbered bar with its cells and repeats. Use this before editing or to read exact grid measures. Before treating it as the printed chart, confirm that its provenance matches the tune, edition, page and requested bars. A derived or edited grid may differ from the print.',
        "parameters": {'properties': {}, 'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'edit_chord',
        "description": "Put a chord into one cell of the open chart in the editor, or add one if the cell does not exist yet. Use the format's chord symbols (C^7, A-7, D9, F/G, n for no chord); a symbol that is not a chord is refused and the chart is left alone.",
        "parameters": {'properties': {'bar': {'description': 'bar number, 1-based', 'type': 'integer'},
                        'cell': {'description': 'cell number in the bar, 1-based; omit to add',
                                 'type': 'integer'},
                        'chord': {'description': 'the chord symbol, e.g. Bb^7', 'type': 'string'}},
         'required': ['bar', 'chord'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'set_chart_key',
        "description": "Change the key the open chart is in, major or minor. This is a HARD transposition of the editor's own chart, not the read-only transpose of the scanned page.",
        "parameters": {'properties': {'key': {'description': 'a key root, e.g. C, Eb, F#, Bb', 'type': 'string'},
                        'minor': {'description': 'true for a minor key', 'type': 'boolean'}},
         'required': ['key'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'set_chart_feel',
        "description": 'Change the feel of the open chart: its tempo in beats per minute, its style (e.g. Medium Swing, Bossa, Ballad) or its time signature.',
        "parameters": {'properties': {'style': {'description': "the style's name", 'type': 'string'},
                        'tempo': {'description': 'beats per minute, 20-400', 'type': 'integer'},
                        'time': {'description': 'a time signature, e.g. 4/4, 3/4, 5/4, 6/8',
                                 'type': 'string'}},
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'edit_section',
        "description": 'Start a section (A, B, C or D), an intro or a verse at a bar of the open chart, or clear the section that is there. Use it to lay out the form.',
        "parameters": {'properties': {'bar': {'description': 'bar number, 1-based', 'type': 'integer'},
                        'letter': {'description': 'A, B, C, D, i for intro, V for verse, or empty to '
                                                  'clear',
                                   'type': 'string'}},
         'required': ['bar'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'export_chart',
        "description": "Export the open chart from the editor: irealb for a shareable URL, midi for a sequencer (with optional part 'sax', 'horn', 'piano' or 'bass' for a single player's part in their own key), musicxml for notation, audio for the rendered band track when one exists, or setlist for a plain list of tunes. Returns what was written and where it is, or the plain reason it could not be.",
        "parameters": {'properties': {'format': {'description': 'irealb, midi, musicxml, audio or setlist',
                                   'type': 'string'},
                        'instrument': {'description': 'optional instrument key when exporting a '
                                                      "concert chart: 'C', 'Bb', 'Eb', 'F', 'BassClef'",
                                       'type': 'string'},
                        'part': {'description': "optional MIDI part: 'sax', 'horn', 'piano' or 'bass'",
                                 'type': 'string'}},
         'required': ['format'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'run_drill',
        "description": 'Run one drill on its own: the app shows what to play (notation the player can hear), counts in, records exactly the bars asked for, transcribes the take, grades it against the targets, shows the take as notation with a tick or cross per check, and repeats hands-free until it passes pass_streak times in a row. The player presses Start once. Returns at once; follow it with drill_status.',
        "parameters": {'properties': {'drill': {'description': "One drill. Notes are WRITTEN pitch for the player's "
                                                 "horn, e.g. 'D#5'; a note without an octave ('D#') "
                                                 'matches any octave.',
                                  'properties': {'bars': {'description': 'bars to record, 1-16 '
                                                                         '(default 4)',
                                                          'type': 'integer'},
                                                 'beats': {'description': 'beats per bar (default 4)',
                                                           'type': 'integer'},
                                                 'click': {'description': 'keep the metronome on while '
                                                                          'recording (default true)',
                                                           'type': 'boolean'},
                                                 'count_in': {'description': 'bars of count-in, 0-2 '
                                                                             '(default 1)',
                                                              'type': 'integer'},
                                                 'end_on': {'description': 'every phrase must end on '
                                                                           'one of these notes',
                                                            'items': {'type': 'string'},
                                                            'type': 'array'},
                                                 'example': {'description': 'what to play, shown as '
                                                                            'notation and playable: '
                                                                            "[{n:'E5', d:'half', "
                                                                            "chord:'B7sus4'}, "
                                                                            "{n:'D#5', d:'half', "
                                                                            "chord:'BMaj7'}]; d is "
                                                                            'whole, half, quarter, '
                                                                            'eighth, dotted half or '
                                                                            "dotted quarter; n:'r' is "
                                                                            'a rest',
                                                             'items': {'type': 'object'},
                                                             'type': 'array'},
                                                 'explain': {'description': 'one or two plain '
                                                                            'sentences: what to play '
                                                                            'and why',
                                                             'type': 'string'},
                                                 'max_tries': {'description': 'give up after this many '
                                                                              'tries (default 8)',
                                                               'type': 'integer'},
                                                 'min_notes': {'type': 'integer'},
                                                 'only': {'description': 'use only these notes (10% '
                                                                         'slack)',
                                                          'items': {'type': 'string'},
                                                          'type': 'array'},
                                                 'pass_streak': {'description': 'passes in a row to '
                                                                                'finish (default 3)',
                                                                 'type': 'integer'},
                                                 'rest': {'description': 'seconds between tries '
                                                                         '(default 3)',
                                                          'type': 'integer'},
                                                 'targets': {'description': 'notes that must land in '
                                                                            'time: [{bar:3, beat:1, '
                                                                            "note:'D#5', tol:0.75, "
                                                                            "label:'D# on BMaj7'}]",
                                                             'items': {'type': 'object'},
                                                             'type': 'array'},
                                                 'tempo': {'description': 'BPM, 40-240 (default 80)',
                                                           'type': 'integer'},
                                                 'title': {'type': 'string'},
                                                 'tune': {'description': 'the tune this drill belongs '
                                                                         'to, for the log',
                                                          'type': 'string'},
                                                 'type': {'description': "'drill' (default) or "
                                                                         "'explain' (a card to read "
                                                                         'and hear, no recording)',
                                                          'type': 'string'}},
                                  'type': 'object'},
                        'title': {'type': 'string'}},
         'required': ['drill'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'run_lesson',
        "description": "Run a lesson: a list of steps, each a drill or an 'explain' card, one after another, hands-free between tries. Every result is logged (GET /api/drill/log). Returns at once; follow it with drill_status.",
        "parameters": {'properties': {'steps': {'items': {'description': 'One drill. Notes are WRITTEN pitch for the '
                                                           "player's horn, e.g. 'D#5'; a note without "
                                                           "an octave ('D#') matches any octave.",
                                            'properties': {'bars': {'description': 'bars to record, '
                                                                                   '1-16 (default 4)',
                                                                    'type': 'integer'},
                                                           'beats': {'description': 'beats per bar '
                                                                                    '(default 4)',
                                                                     'type': 'integer'},
                                                           'click': {'description': 'keep the '
                                                                                    'metronome on '
                                                                                    'while recording '
                                                                                    '(default true)',
                                                                     'type': 'boolean'},
                                                           'count_in': {'description': 'bars of '
                                                                                       'count-in, 0-2 '
                                                                                       '(default 1)',
                                                                        'type': 'integer'},
                                                           'end_on': {'description': 'every phrase '
                                                                                     'must end on one '
                                                                                     'of these notes',
                                                                      'items': {'type': 'string'},
                                                                      'type': 'array'},
                                                           'example': {'description': 'what to play, '
                                                                                      'shown as '
                                                                                      'notation and '
                                                                                      'playable: '
                                                                                      "[{n:'E5', "
                                                                                      "d:'half', "
                                                                                      "chord:'B7sus4'}, "
                                                                                      "{n:'D#5', "
                                                                                      "d:'half', "
                                                                                      "chord:'BMaj7'}]; "
                                                                                      'd is whole, '
                                                                                      'half, quarter, '
                                                                                      'eighth, dotted '
                                                                                      'half or dotted '
                                                                                      "quarter; n:'r' "
                                                                                      'is a rest',
                                                                       'items': {'type': 'object'},
                                                                       'type': 'array'},
                                                           'explain': {'description': 'one or two '
                                                                                      'plain '
                                                                                      'sentences: what '
                                                                                      'to play and why',
                                                                       'type': 'string'},
                                                           'max_tries': {'description': 'give up after '
                                                                                        'this many '
                                                                                        'tries '
                                                                                        '(default 8)',
                                                                         'type': 'integer'},
                                                           'min_notes': {'type': 'integer'},
                                                           'only': {'description': 'use only these '
                                                                                   'notes (10% slack)',
                                                                    'items': {'type': 'string'},
                                                                    'type': 'array'},
                                                           'pass_streak': {'description': 'passes in a '
                                                                                          'row to '
                                                                                          'finish '
                                                                                          '(default 3)',
                                                                           'type': 'integer'},
                                                           'rest': {'description': 'seconds between '
                                                                                   'tries (default 3)',
                                                                    'type': 'integer'},
                                                           'targets': {'description': 'notes that must '
                                                                                      'land in time: '
                                                                                      '[{bar:3, '
                                                                                      'beat:1, '
                                                                                      "note:'D#5', "
                                                                                      'tol:0.75, '
                                                                                      "label:'D# on "
                                                                                      "BMaj7'}]",
                                                                       'items': {'type': 'object'},
                                                                       'type': 'array'},
                                                           'tempo': {'description': 'BPM, 40-240 '
                                                                                    '(default 80)',
                                                                     'type': 'integer'},
                                                           'title': {'type': 'string'},
                                                           'tune': {'description': 'the tune this '
                                                                                   'drill belongs to, '
                                                                                   'for the log',
                                                                    'type': 'string'},
                                                           'type': {'description': "'drill' (default) "
                                                                                   "or 'explain' (a "
                                                                                   'card to read and '
                                                                                   'hear, no '
                                                                                   'recording)',
                                                                    'type': 'string'}},
                                            'type': 'object'},
                                  'type': 'array'},
                        'title': {'type': 'string'}},
         'required': ['steps'],
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'drill_status',
        "description": "Read the running drill's step, try, streak and completed checks. Use its saved attempt ID when reviewing that attempt. Live pitch matches are provisional.",
        "parameters": {'properties': {}, 'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'stop_drill',
        "description": 'Stop the running lesson or drill now.',
        "parameters": {'properties': {}, 'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'last_take',
        "description": "Read the latest available recorded take, its ID, transcribed notes and any saved live pitch observations. Confirm the take matches the exercise before assessing it.",
        "parameters": {'properties': {}, 'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'judge_take',
        "description": "Assess time, tone, phrasing and harmony from a finished take's waveform. Use the exact attempt ID from drill_status or last_take when discussing a specific exercise. Separate the waveform assessment from the saved live pitch observations and the transcription.",
        "parameters": {'properties': {'id': {'description': 'A take id to judge instead of the most recent one. '
                                              'Leave empty for the last take.',
                               'type': 'string'}},
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'separate_stems',
        "description": "Separate a finished take into its parts on this machine and report each part's level. Use when the player wants the horn line alone, or a take has a band behind it. There is no saxophone stem: a horn lands in 'other'. Defaults to the newest finished take.",
        "parameters": {'properties': {
            'take_id': {'description': 'A take id; leave empty for the newest finished take.',
                        'type': 'string'},
            'stem': {'description': "which part to keep: other (the horn), bass, drums, "
                                    "vocals, guitar or piano (default other)",
                     'type': 'string'},
            'enhance': {'description': 'clean the kept part (default true)',
                        'type': 'boolean'}},
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'hear_chords',
        "description": "Listen to a finished take and name its chords bar by bar, with the key it heard, in the player's written key. Use when the player asks what the changes were, or before building a lesson from a recording. Defaults to the newest finished take.",
        "parameters": {'properties': {
            'take_id': {'description': 'A take id; leave empty for the newest finished take.',
                        'type': 'string'}},
         'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'record_take',
        "description": "Record a free take of whatever the player plays and transcribe it. action 'start' opens the recorder and begins listening; action 'stop' ends it and returns the finished take's id, its note count and its notes. Use it when the player says 'record me' - start, let them play, then stop. A drill or a lesson records itself already, so do not use this for one of those.",
        "parameters": {'properties': {
            'action': {'description': "'start' begins recording, 'stop' ends it and transcribes",
                       'enum': ['start', 'stop'], 'type': 'string'},
            'tune': {'description': 'optional tune name to tag the take with; defaults to the tune that is open',
                     'type': 'string'}},
         'required': ['action'], 'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'explain',
        "description": "Explain something in the plainest words and PUT IT ON SCREEN as a card beside the chart, for explain, simpler, ELI15 or 'I don't get it'. The card holds your plain sentences, one comparison, one thing to try, and the app's own notes to hear. Assume no theory.",
        "parameters": {'properties': {
            'topic': {'description': "what is being explained, e.g. 'ii-V-I'", 'type': 'string'},
            'plain': {'description': 'two or three short sentences, no term undefined',
                      'type': 'string'},
            'like': {'description': 'one everyday comparison', 'type': 'string'},
            'try_this': {'description': 'one thing to play now', 'type': 'string'},
            'chord': {'description': "optional CONCERT chord to name and sound, e.g. 'F#-7'",
                      'type': 'string'},
            'scale': {'description': "optional scale to name and sound, e.g. 'Bb major'",
                      'type': 'string'}},
         'required': ['topic', 'plain'], 'type': 'object'}}},
    {"type": "function", "function": {
        "name": 'show_visual',
        "description": "Draw something on the player's screen as a piano keyboard plus a staff, with every note named and, for a chord, each tone's degree. USE THIS EVERY TIME YOU NAME NOTES to practise - a chord, an arpeggio, a scale, an interval, or an explicit line. Naming notes in words alone is a fault. Pass the CONCERT chord symbol; the app draws it in the player's own written key and you read the notes off the picture. Never transpose by hand. value is the chord symbol ('F#-7'), the scale ('Bb major'), the interval ('C P5'), or the written notes ('D4 F#4 A4 C5').",
        "parameters": {'properties': {
            'kind': {'description': 'chord (a stack), arpeggio (a chord played one note at '
                                    'a time, with root/3rd/5th/7th labelled), scale, '
                                    'interval, or notes (written note names in order)',
                     'enum': ['chord', 'arpeggio', 'scale', 'interval', 'notes'],
                     'type': 'string'},
            'value': {'description': "what to draw: a chord symbol like F#-7, a scale like "
                                     "'Bb major', an interval like 'C P5', or written notes "
                                     "like 'D4 F#4 A4 C5'",
                      'type': 'string'}},
         'required': ['kind', 'value'], 'type': 'object'}}},
]
