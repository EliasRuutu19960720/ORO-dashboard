"""Build app/static/my_miners.css from the miner-table block in styles.css."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
styles = ROOT / "app" / "static" / "styles.css"
out = ROOT / "app" / "static" / "my_miners.css"

text = styles.read_text(encoding="utf-8")
start = text.index(".my-miners-unified {")
end = text.index(".agents-empty {", start)
block = text[start:end]

HEADER = """/* My Miners table theme — loaded on /my-miners after styles.css */

#my-miners-content {
  --table-font: "Times New Roman", Times, serif;
  --chip-radius: 8px;
  --chip-pad-y: 0.22rem;
  --chip-pad-x: 0.55rem;
}

"""


def prefix_selector(sel: str) -> str:
    sel = sel.strip()
    if sel.startswith("#my-miners-content"):
        return sel
    if sel.startswith(".my-miners-unified"):
        return f"#my-miners-content {sel}"
    if sel.startswith(".miner-table-unified"):
        suffix = sel[len(".miner-table-unified") :]
        return f"#my-miners-content table.miner-table-unified{suffix}"
    return f"#my-miners-content {sel}"


def transform(css: str) -> str:
    parts = []
    i = 0
    while i < len(css):
        if css[i] != "." and css[i] != "#":
            chunk_end = css.find(".", i)
            if chunk_end == -1:
                parts.append(("text", css[i:]))
                break
            parts.append(("text", css[i:chunk_end]))
            i = chunk_end
            continue
        brace = css.find("{", i)
        if brace == -1:
            parts.append(("text", css[i:]))
            break
        selector = css[i:brace].strip()
        depth = 1
        j = brace + 1
        while j < len(css) and depth:
            if css[j] == "{":
                depth += 1
            elif css[j] == "}":
                depth -= 1
            j += 1
        body = css[brace + 1 : j - 1]
        parts.append(("rule", selector, body))
        i = j
    lines = [HEADER]
    for kind, *rest in parts:
        if kind == "text":
            t = rest[0].strip()
            if t:
                lines.append(t)
            continue
        selector, body = rest
        prefixed = ",\n".join(prefix_selector(s) for s in selector.split(","))
        body = body.replace(
            "font-family: var(--table-font);",
            "font-family: var(--table-font) !important;",
        )
        if "view-source-btn" in selector or "agents-view-btn" in selector:
            body = body.replace("appearance: none;", "appearance: none !important;")
            body = body.replace(
                "-webkit-appearance: none;",
                "-webkit-appearance: none !important;",
            )
            body = body.replace("border: none;", "border: none !important;")
            body = body.replace("background: #0ea5e9;", "background: #0ea5e9 !important;")
            body = body.replace("color: #ffffff;", "color: #ffffff !important;")
        lines.append(f"{prefixed} {{\n{body}\n}}\n")
    return "\n".join(lines)


out.write_text(transform(block), encoding="utf-8")
print(f"Wrote {out} ({out.stat().st_size} bytes)")
