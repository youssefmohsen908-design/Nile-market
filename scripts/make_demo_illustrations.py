"""Build the original SVG art for the fictional demo catalog. No external product data."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "frontend/static/market/img/demo"
ART = {
    "shirt": (
        "#e9e1d5",
        '<path fill="#d8c4a7" d="m162 116 48-26 28 14 26-14 53 26 36 58-43 28-18-27v149H181V175l-18 27-42-28z"/><path d="m210 90 28 48 26-48m-26 48v186" stroke="#a18561" stroke-width="4" fill="none"/><circle cx="244" cy="177" r="3"/><circle cx="244" cy="208" r="3"/><circle cx="244" cy="239" r="3"/>',
    ),
    "hoodie": (
        "#e0ebeb",
        '<path fill="#728f92" d="m185 135 15-29q39-49 80 0l17 29 48 24 35 132-54 15-28-103v123H182V203l-27 103-55-15 35-132z"/><path fill="#59747b" d="M196 136q44 55 88 0-15-55-44-55t-44 55zm18 108h52l19 54h-90z"/><path stroke="#d7e4df" stroke-width="4" fill="none" d="m228 156-8 38m32-38 8 38"/>',
    ),
    "shoe": (
        "#ece8e4",
        '<path fill="#8398a1" d="M109 243q73-17 117-101l39 27 65 53 54 18q20 11 21 39H92q0-27 17-36"/><path fill="#f1eee1" d="M90 270h315v25q-5 16-24 16H115q-22 0-25-20z"/><path stroke="#edf2ef" stroke-width="7" d="m220 192 39 18m-56-2 37 18m-54-1 37 17"/>',
    ),
    "slip": (
        "#e6e9df",
        '<path fill="#587062" d="M92 239q26-52 77-64l63-5 50 32 76 27q34 14 35 37H90z"/><path fill="#d9d7bd" d="M90 264h303v26q-12 18-41 18H121q-20 0-31-12z"/><path fill="#42594e" d="M139 188q36-27 92-20-42 32-80 34z"/>',
    ),
    "tomato": (
        "#f2e3d9",
        '<ellipse cx="160" cy="230" rx="69" ry="58" fill="#c75144"/><ellipse cx="240" cy="193" rx="80" ry="73" fill="#e07258"/><ellipse cx="324" cy="234" rx="68" ry="56" fill="#b9453b"/><path d="m237 123-29 29 37-10 33 12-19-25 10-24-24 15-22-16zm82 57-16 24 27-7 26 14-10-24-18-7z" fill="#456c4e"/>',
    ),
    "carrot": (
        "#ede9d6",
        '<g transform="rotate(-24 240 190)"><path fill="#729165" d="m238 153-30-88q6-15 18-5l19 53 11-69q19-8 19 10l-11 65 41-45q19 0 12 15l-49 66z"/><path fill="#d0793d" d="M196 139q42-17 86 1 20 13-4 91l-35 88q-11 20-20 1l-27-97q-22-72 0-84z"/><path stroke="#9f542b" stroke-width="5" d="m195 179 29 1m42 21 19 1m-74 29 24 1m18 26 16 1"/></g>',
    ),
    "apple": (
        "#eadfdc",
        '<path fill="#a2474a" d="M238 158q-83-69-117 11-23 67 35 126 38 39 83 14 45 25 84-14 62-63 34-127-30-75-119-10z"/><path fill="#5e7f50" d="M243 143q6-55 61-63-1 46-61 63z"/><path d="M241 151q6-28-18-57" stroke="#6c4935" stroke-width="9" fill="none"/>',
    ),
    "orange": (
        "#f3e6d1",
        '<circle cx="194" cy="201" r="89" fill="#da8c39"/><circle cx="301" cy="233" r="67" fill="#e5a247"/><path fill="#5b764b" d="M193 118q22-49 76-53-26 50-76 53z"/><circle cx="301" cy="233" r="48" fill="#ffcb74"/><path d="m301 189 1 88m-45-45h88m-78-31 65 62m-62 1 61-64" stroke="#fce3a5" stroke-width="4"/>',
    ),
    "steak": (
        "#ece0dc",
        '<path fill="#e9b49e" d="M125 195q-19-71 70-88 89-19 149 34 49 44 10 97-57 78-123 58-88-21-106-101z"/><path fill="#a85555" d="M136 195q-15-56 64-76 75-18 134 35 37 37 7 82-47 62-113 49-77-21-92-90z"/><path stroke="#e8b7a6" stroke-width="5" fill="none" d="M183 145q42 25 70 83t63 33m-172-61q66 10 99 76m40-135q-14 32 26 65"/>',
    ),
    "chicken": (
        "#eddfda",
        '<path fill="#daa48e" d="M108 221q-13-92 93-120 70-22 139 28 54 47-17 106-39 32-120 50-79 15-95-64"/><path fill="#e8bca7" d="M151 253q-26-63 77-108 91-39 128 25 31 53-58 108-114 53-147-25"/><path fill="none" stroke="#f5d5c4" stroke-width="5" d="M127 222q16-54 67-76m8 112q19-56 74-75m-48 82q33-25 64-32"/>',
    ),
    "milk": (
        "#dde9ea",
        '<path fill="#eceee7" d="m166 144 46-62h77l29 62v174H166z"/><path fill="#6c9eac" d="M166 165h152v130H166z"/><path fill="#b4d3d6" d="m166 144 46-62h77l-42 62z"/><path fill="#d8e4dc" d="m247 144 42-62 29 62v174h-71z"/><path fill="#568a9d" d="M247 165h71v130h-71z"/><path fill="#f7fcf8" d="M196 191q-39 53-3 66 37 0 3-66z"/>',
    ),
    "yogurt": (
        "#e0e8e9",
        '<path fill="#f7f6ec" d="M139 151h202l-30 136q-7 27-33 27h-77q-27 0-34-28z"/><path fill="#80aab3" d="m150 201 183-4-17 69-151 1z"/><ellipse cx="240" cy="152" rx="111" ry="28" fill="#92b8c0"/><ellipse cx="240" cy="147" rx="96" ry="19" fill="#d6e8e9"/>',
    ),
    "rice": (
        "#eee7d3",
        '<path fill="#cbb391" d="M140 111q99-15 200 0l-7 197-92 22-95-22z"/><path fill="#ece1bc" d="m144 176 193-4-5 98-91 12-93-8z"/><path fill="#9e8059" d="M139 108h201v21H139z"/><path fill="none" stroke="#a78458" stroke-width="4" d="M225 249q15-30 34-46m-25 34q-18-12-22-28m36 14q6-18 29-22"/>',
    ),
    "coffee": (
        "#e6ded4",
        '<path fill="#694d43" d="M155 104q82-13 165 0l-10 203-72 16-76-14z"/><path fill="#aa8064" d="m158 170 160-6-5 95-76 12-75-9z"/><path fill="#8b6854" d="M153 101h169v19H153z"/><ellipse cx="237" cy="217" rx="25" ry="36" transform="rotate(30 237 217)" fill="#61483d"/><path d="M222 244q12-9 13-27t17-29" stroke="#b48b6d" stroke-width="4" fill="none"/>',
    ),
}
ROOT.mkdir(exist_ok=True)
for name, (background, content) in ART.items():
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 480 400"><rect width="480" height="400" fill="{background}"/><circle cx="240" cy="190" r="143" fill="white" opacity=".19"/><ellipse cx="241" cy="325" rx="138" ry="20" fill="#364137" opacity=".13"/>{content}</svg>\n'
    (ROOT / f"{name}.svg").write_text(svg, encoding="utf-8")
