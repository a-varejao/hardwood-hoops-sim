HIDDEN = "1b1b1b"


def tag(name: str, content: str = "", **attributes) -> str:
    inside = "".join(f' {attribute}="{value}"' for attribute, value in attributes.items())
    return f"[{name}{inside}]{content}[/{name}]"


def bold(content: str) -> str:
    return tag("b", content)


def center(content) -> str:
    return tag("div", str(content), align="center")


def font(content, **attributes) -> str:
    return tag("font", str(content), **attributes)


def image(url: str) -> str:
    return f'[img src="{url}" style="max-width:100%;"]'


def heading(text: str, size: int, color: str = "ffffff") -> str:
    return bold(font(center(text), color=color, face="georgia", size=size))


def table(rows: list[list[str]]) -> str:
    return tag("table", tag("tbody", "".join(tag("tr", "".join(tag("td", cell) for cell in row)) for row in rows)))


def spacing_row(*texts: str) -> list[str]:
    return [font(text, color=HIDDEN) if text else "" for text in texts]


def to_html(code: str) -> str:
    for name in ("table", "tbody", "tr", "td", "div", "font", "sup", "b", "i", "u"):
        code = code.replace(f"[{name}]", f"<{name}>").replace(f"[/{name}]", f"</{name}>")
        parts = code.split(f"[{name} ")
        code = parts[0] + "".join(f"<{name} " + part.replace("]", ">", 1) for part in parts[1:])
    parts = code.split("[img ")
    return (parts[0] + "".join("<img " + part.replace("]", ">", 1) for part in parts[1:])).replace("\n", "<br>")
