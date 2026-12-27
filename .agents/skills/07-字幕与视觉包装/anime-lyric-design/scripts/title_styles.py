"""Optional title artwork. Decoration and translations never change cue text."""
import math
import re

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from title_animation import _number, _object


def _integer(value, low, high, field):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{field} must be an integer in [{low}, {high}]")
    return value


def _color(value):
    if not isinstance(value, str) or not re.fullmatch("#[0-9a-fA-F]{6}", value):
        raise ValueError("Styled titles need #RRGGBB colors")
    return value


def _one_line(text, field):
    if not isinstance(text, str) or not text.strip() or "\n" in text or "\r" in text:
        raise ValueError(f"{field} needs one nonempty line")
    return text


def _tile(width, height, canvas):
    if width > canvas[0] or height > canvas[1]:
        raise ValueError("Styled text exceeds canvas")
    return Image.new("RGBA", (width, height))


def _line(runs, font, stroke, canvas, spacing=0, stroke_fill="#171519"):
    # Share the baseline across colored spans, then center using visible ink.
    spans = []
    x = 0
    for text, color in runs:
        if text:
            l, t, r, b = font.getbbox(text, anchor="ls", stroke_width=stroke)
            spans.append((round(x), text, color, round(x)+l, t, round(x)+r, b))
            x += font.getlength(text) + spacing
    left = min(s[3] for s in spans)
    top = min(s[4] for s in spans)
    img = _tile(max(s[5] for s in spans)-left, max(s[6] for s in spans)-top, canvas)
    draw = ImageDraw.Draw(img)
    for x, text, color, *_ in spans:
        draw.text((x-left, -top), text, fill=color, font=font, anchor="ls",
                  stroke_width=stroke, stroke_fill=stroke_fill)
    bounds = img.getbbox()
    if not bounds:
        raise ValueError("No visible text in title")
    return img.crop(bounds)


def _bilingual(text, fill, ft, spec, font, name, canvas):
    _object(spec, {"translation", "highlight", "accent", "font", "size", "gap", "brackets"}, "bilingual")
    translation = _one_line(spec.get("translation"), "translation")
    accent = _color(spec.get("accent", "#FF4946"))
    brackets = spec.get("brackets", True)
    if type(brackets) is not bool:
        raise ValueError("brackets must be true or false")
    if "highlight" in spec:
        word = _one_line(spec["highlight"], "highlight")
        if word not in text:
            raise ValueError("highlight must occur in the original text")
        runs = [(part, accent if part == word else fill)
                for part in re.split(f"({re.escape(word)})", text)]
    else:
        runs = [(text, fill)]
    if brackets:
        runs = [("『", fill), *runs, ("』", fill)]
    size = _integer(spec.get("size", max(1, round(.45*ft.size))), 1, canvas[1], "size")
    gap = _integer(spec.get("gap", round(.12*ft.size)), 0, canvas[1], "gap")
    subtitle = spec.get("font", name)
    if not isinstance(subtitle, str) or subtitle.startswith(("//", "\\\\")):
        raise ValueError("bilingual.font must be a local font path")
    upper = _line(runs, ft, 1, canvas)
    lower = _line([(translation, fill)], font(subtitle, size), 1, canvas)
    img = _tile(max(upper.width, lower.width), upper.height+gap+lower.height, canvas)
    img.paste(upper, ((img.width-upper.width)//2, 0))
    img.paste(lower, ((img.width-lower.width)//2, upper.height+gap))
    return img


def _stripes(text, fill, ft, spec, canvas):
    _object(spec, {"period", "thickness", "glow", "color", "strength"}, "stripes")
    ink = _line([(text, fill)], ft, 0, canvas)
    period = _integer(spec.get("period", 8), 2, ink.height, "period")
    thickness = _integer(spec.get("thickness", period//2), 1, period-1, "thickness")
    radius = _number(spec.get("glow", 8), "glow")
    strength = _number(spec.get("strength", .85), "strength")
    color = _color(spec.get("color", "#FF2738"))
    if not 0 <= radius <= 64 or not 0 <= strength <= 1:
        raise ValueError("stripes needs glow in [0, 64] and strength in [0, 1]")
    img, pad = _light(ink, radius, strength, color, canvas)
    for y in range(thickness, ink.height, period):
        ink.paste((0, 0, 0, 0), (0, y, ink.width, min(ink.height, y+period-thickness)))
    img.alpha_composite(ink, (pad, pad))
    return img


def _light(ink, radius, strength, color, canvas):
    pad = math.ceil(3*radius) if strength else 0
    img = _tile(ink.width+2*pad, ink.height+2*pad, canvas)
    if pad:
        # Light only the outside contour. The cut rows inside solid strokes stay clear.
        mask = Image.new("L", img.size)
        mask.paste(ink.getchannel("A"), (pad, pad))
        halo = ImageChops.subtract(mask.filter(ImageFilter.GaussianBlur(radius)), mask)
        light = Image.new("RGBA", img.size, color)
        light.putalpha(halo.point(lambda a: round(strength*a)))
        img.alpha_composite(light)
    return img, pad


def _spaced(text, fill, ft, part, canvas):
    spacing = _integer(part.get("spacing", 0), 0, canvas[0], "spacing")
    radius = _number(part.get("glow", 0), "glow")
    if not 0 <= radius <= 64:
        raise ValueError("glow must be in [0, 64]")
    runs = [(char, fill) for char in text] if spacing else [(text, fill)]
    stroke = part.get("stroke", {})
    _object(stroke, {"width", "color"}, "stroke")
    width = _integer(stroke.get("width", int("stroke" in part)), 0, 32, "stroke.width")
    ink = _line(runs, ft, width, canvas, spacing, _color(stroke.get("color", "#171519")))
    if not radius:
        return ink
    img, pad = _light(ink, radius, 1, "#FFFFFF", canvas)
    img.alpha_composite(ink, (pad, pad))
    return img


def _shadow(ink, x, y, spec, canvas):
    """Keep the text anchor fixed even for asymmetric shadows."""
    _object(spec, {"x", "y", "color", "blur", "opacity"}, "shadow")
    dx = _integer(spec.get("x", 2), -canvas[0], canvas[0], "shadow.x")
    dy = _integer(spec.get("y", 3), -canvas[1], canvas[1], "shadow.y")
    color = _color(spec.get("color", "#000000"))
    blur = _number(spec.get("blur", 2), "shadow.blur")
    opacity = _number(spec.get("opacity", .8), "shadow.opacity")
    if not 0 <= blur <= 64 or not 0 <= opacity <= 1:
        raise ValueError("shadow needs blur in [0, 64] and opacity in [0, 1]")
    if not opacity:
        return ink, x, y
    pad = math.ceil(3 * blur)
    left, top = max(0, pad-dx), max(0, pad-dy)
    image = _tile(left+ink.width+max(0, pad+dx), top+ink.height+max(0, pad+dy), canvas)
    mask = Image.new("L", image.size)
    mask.paste(ink.getchannel("A"), (left+dx, top+dy))
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    image.paste(color, (0, 0, *image.size))
    image.putalpha(mask.point(lambda a: round(a*opacity)))
    image.alpha_composite(ink, (left, top))
    return image, x-left, y-top


def styled_glyph(part, ft, font, name, canvas):
    """Return the whole group as one sprite, including its glow for motion bounds."""
    text = _one_line(part["text"], "text")
    fill = _color(part.get("color", "#fff6e2"))
    if part.keys() & {"spacing", "glow", "stroke", "shadow"}:
        if "bilingual" in part or "stripes" in part:
            raise ValueError("spacing, glow, stroke and shadow require a plain title group")
        img = _spaced(text, fill, ft, part, canvas)
    elif "bilingual" in part:
        if "stripes" in part:
            raise ValueError("Choose bilingual or stripes per title group")
        img = _bilingual(text, fill, ft, part["bilingual"], font, name, canvas)
    else:
        img = _stripes(text, fill, ft, part["stripes"], canvas)
    x = round(_number(part["x"], "x") - img.width/2)
    y = round(_number(part["y"], "y") - img.height/2)
    if "shadow" in part:
        img, x, y = _shadow(img, x, y, part["shadow"], canvas)
    return img, (x, y, x+img.width, y+img.height)
