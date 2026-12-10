"""Colosseum's text format.

Strings are big-endian UTF-16. The value 0xFFFF starts a control code: one
byte naming the code, followed by 0, 1 or 4 bytes of arguments. Because of
that single byte, text after a control code is no longer 2-byte aligned, so it
is always read byte by byte here.
"""
import re

NEW_LINE = 0x00
DIALOGUE_END = 0x02
CLEAR_WINDOW = 0x03          # the next "page" of a dialogue box

ONE_BYTE_ARG = {0x07, 0x09, 0x38, 0x52, 0x53, 0x5B, 0x5C}
FOUR_BYTE_ARG = {0x08}

# Characters the game draws with private code points.
SPECIAL_CHARS = {
    0x2642: " male", 0x2640: " female",
    0x2031: "",          # the speech-bubble mark in front of "someone: ..."
}


def code_length(code):
    if code in ONE_BYTE_ARG:
        return 1
    if code in FOUR_BYTE_ARG:
        return 4
    return 0


def decode(data, start=0, stop_at_page=True, resolver=None, keep_lines=False):
    """Turn raw string bytes into speakable text.

    Returns (text, offset_of_stop, reason) where reason is "page", "end" or
    "eof". `resolver(code)` supplies the words for variable codes such as the
    player's name; codes it does not know are left out.
    """
    out = []
    i = start
    n = len(data)
    reason = "eof"
    while i + 1 < n:
        c = (data[i] << 8) | data[i + 1]
        if c == 0:
            reason = "end"
            break
        if c == 0xFFFF:
            if i + 2 >= n:
                break
            code = data[i + 2]
            if code == CLEAR_WINDOW and stop_at_page:
                reason = "page"
                break
            if code == DIALOGUE_END:
                reason = "end"
                break
            i += 3 + code_length(code)
            if code in (NEW_LINE, CLEAR_WINDOW):
                out.append("\n" if keep_lines else " ")
            elif resolver is not None:
                word = resolver(code)
                if word:
                    out.append(word)
            continue
        out.append(SPECIAL_CHARS.get(c, chr(c)))
        i += 2
    if keep_lines:
        return "\n".join(tidy(line) for line in "".join(out).split("\n")), i, reason
    return tidy("".join(out)), i, reason


def looks_like_text(text):
    """False for rubbish read from a text box that is not really showing
    anything (the US game only uses Latin letters and a few symbols)."""
    if not text:
        return False
    odd = sum(1 for ch in text if ord(ch) > 0x2700 or (ord(ch) < 0x20))
    return odd * 4 <= len(text)


# The move each TM teaches (the same 50 in Colosseum and XD as in Ruby and Sapphire).
TM_MOVES = ("Focus Punch|Dragon Claw|Water Pulse|Calm Mind|Roar|Toxic|Hail|Bulk Up|Bullet Seed|"
            "Hidden Power|Sunny Day|Taunt|Ice Beam|Blizzard|Hyper Beam|Light Screen|Protect|"
            "Rain Dance|Giga Drain|Safeguard|Frustration|Solar Beam|Iron Tail|Thunderbolt|Thunder|"
            "Earthquake|Return|Dig|Psychic|Shadow Ball|Brick Break|Double Team|Reflect|Shock Wave|"
            "Flamethrower|Sludge Bomb|Sandstorm|Fire Blast|Rock Tomb|Aerial Ace|Torment|Facade|"
            "Secret Power|Rest|Attract|Thief|Steel Wing|Skill Swap|Snatch|Overheat").split("|")
_TM = re.compile(r"\bTM ?(\d\d)\b")


def _tm_name(match, text):
    n = int(match.group(1))
    if not 1 <= n <= len(TM_MOVES):
        return match.group(0)
    move = TM_MOVES[n - 1]
    after = text[match.end():match.end() + 30].replace("-", "").replace(" ", "").upper()
    if after.lstrip(",:").startswith(move.replace(" ", "").upper()):
        return match.group(0)            # (the move's name is already there)
    return "%s, %s" % (match.group(0), move)


def tidy(text):
    text = " ".join(text.split())
    if text.startswith(": "):
        text = text[2:]
    if "- " in text:
        text = re.sub(r"(\w)- (\w)", r"\1-\2", text)   # a word split over two lines
    if "TM" in text:
        text = _TM.sub(lambda m: _tm_name(m, text), text)
    return (text.replace("POKéMON", "Pokémon").replace("POKé", "Poké")
            .replace("P\u2605DA", "PDA"))


def utf16_name(raw):
    """Decode a fixed-size, zero-terminated name field (nicknames, trainers)."""
    chars = []
    for i in range(0, len(raw) - 1, 2):
        c = (raw[i] << 8) | raw[i + 1]
        if c == 0:
            break
        if c == 0xFFFF:
            break
        chars.append(SPECIAL_CHARS.get(c, chr(c)))
    return tidy("".join(chars))
