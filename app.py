"""여러 URL을 QR 코드로 만들고, 가운데에 업로드 이미지를 넣습니다."""

from __future__ import annotations

import io
import re
import zipfile
from urllib.parse import urlparse

import qrcode
import streamlit as st
from PIL import Image, ImageDraw, ImageOps
from qrcode.constants import ERROR_CORRECT_H

SAFE_NAME = re.compile(r"[^a-zA-Z0-9._-]+")


def parse_lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def normalize_url(raw: str) -> str:
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", raw):
        return raw
    return f"https://{raw}"


def sanitize_filename(url: str, index: int) -> str:
    host = urlparse(url).netloc or urlparse(url).path or f"qr-{index:03d}"
    host = host.replace("www.", "")
    name = SAFE_NAME.sub("-", host).strip("-._") or f"qr-{index:03d}"
    return f"{index:03d}-{name}.png"


def load_logo(uploaded) -> Image.Image:
    logo = Image.open(uploaded)
    logo = ImageOps.exif_transpose(logo)
    return logo.convert("RGBA")


def make_qr_with_logo(
    data: str,
    logo: Image.Image | None,
    box_size: int,
    logo_ratio: float,
) -> Image.Image:
    qr = qrcode.QRCode(
        error_correction=ERROR_CORRECT_H,
        box_size=box_size,
        border=2,
    )
    qr.add_data(data)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="black", back_color="white").convert("RGBA")

    if logo is None:
        return qr_img

    qr_w, qr_h = qr_img.size
    max_logo = max(24, int(min(qr_w, qr_h) * logo_ratio))
    overlay = logo.copy()
    overlay.thumbnail((max_logo, max_logo), Image.Resampling.LANCZOS)
    lw, lh = overlay.size

    padding = max(6, int(min(lw, lh) * 0.12))
    bg_w, bg_h = lw + padding * 2, lh + padding * 2
    bg = Image.new("RGBA", (bg_w, bg_h), (255, 255, 255, 0))
    draw = ImageDraw.Draw(bg)
    radius = max(8, min(bg_w, bg_h) // 5)
    draw.rounded_rectangle((0, 0, bg_w - 1, bg_h - 1), radius=radius, fill=(255, 255, 255, 255))
    bg.paste(overlay, (padding, padding), overlay)

    pos = ((qr_w - bg_w) // 2, (qr_h - bg_h) // 2)
    qr_img.alpha_composite(bg, dest=pos)
    return qr_img


def png_bytes(image: Image.Image) -> bytes:
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def zip_bytes(files: list[tuple[str, bytes]]) -> bytes:
    buf = io.BytesIO()
    used: set[str] = set()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files:
            final = name
            n = 2
            while final in used:
                stem = name.rsplit(".", 1)[0]
                final = f"{stem}-{n}.png"
                n += 1
            used.add(final)
            zf.writestr(final, data)
    return buf.getvalue()


st.set_page_config(page_title="일괄 QR 생성", page_icon="▣", layout="wide")
st.title("여러 URL QR 코드 생성")
st.caption("한 줄에 URL 하나씩 넣고, 가운데에 넣을 이미지를 올리면 됩니다. 로고가 있어도 인식되도록 오류정정 수준을 높게 씁니다.")

if "results" not in st.session_state:
    st.session_state.results = []

left, right = st.columns([1.35, 1], gap="large")

with left:
    urls_text = st.text_area(
        "URL 목록",
        height=220,
        placeholder="https://example.com\nhttps://example.org/page",
        help="한 줄에 하나씩 입력하세요. http/https가 없으면 https:// 를 붙입니다.",
    )
    logo_file = st.file_uploader(
        "QR 가운데 이미지",
        type=["png", "jpg", "jpeg", "webp"],
        help="PNG(투명 배경)를 권장합니다. 너무 크면 스캔이 안 될 수 있습니다.",
    )

with right:
    box_size = st.slider("QR 해상도", min_value=6, max_value=16, value=10, help="값이 클수록 이미지가 커집니다.")
    logo_ratio = st.slider(
        "가운데 이미지 크기",
        min_value=12,
        max_value=28,
        value=20,
        format="%d%%",
        help="QR 한 변 대비 비율입니다. 22% 이하를 권장합니다.",
    )
    if logo_file is not None:
        st.image(logo_file, caption="가운데에 들어갈 이미지", width=140)
    else:
        st.info("이미지를 올리지 않으면 가운데가 비어 있는 QR만 만듭니다.")

generate = st.button("QR 코드 만들기", type="primary", use_container_width=True)

if generate:
    lines = parse_lines(urls_text)
    if not lines:
        st.session_state.results = []
        st.warning("URL을 한 줄 이상 입력하세요.")
    else:
        logo = load_logo(logo_file) if logo_file is not None else None
        results = []
        for i, raw in enumerate(lines, start=1):
            url = normalize_url(raw)
            image = make_qr_with_logo(url, logo, box_size=box_size, logo_ratio=logo_ratio / 100)
            results.append(
                {
                    "url": url,
                    "filename": sanitize_filename(url, i),
                    "png": png_bytes(image),
                }
            )
        st.session_state.results = results

results = st.session_state.results
if results:
    st.divider()
    top_l, top_r = st.columns([2, 1])
    with top_l:
        st.subheader(f"생성된 QR {len(results)}개")
    with top_r:
        st.download_button(
            "전체 ZIP 다운로드",
            data=zip_bytes([(item["filename"], item["png"]) for item in results]),
            file_name="qr-codes.zip",
            mime="application/zip",
            use_container_width=True,
        )

    cols = st.columns(4)
    for i, item in enumerate(results):
        with cols[i % 4]:
            st.image(item["png"], use_container_width=True)
            st.caption(item["url"])
            st.download_button(
                "PNG 저장",
                data=item["png"],
                file_name=item["filename"],
                mime="image/png",
                key=f"png-{i}",
                use_container_width=True,
            )
