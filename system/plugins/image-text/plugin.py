"""Plugin bundled: chèn câu hook lên ảnh bằng code (tool javis_image_text).

Vì sao có: bảo AI vẽ luôn chữ tiếng Việt lên ảnh thì chữ rơi dấu, sai chính tả, và sửa một chữ là
phải vẽ lại cả ảnh, bố cục đổi hẳn. Tách HÌNH và CHỮ: hình là ảnh thật của shop hoặc ảnh AI không
chữ, chữ do code này chèn. Chữ đúng dấu tuyệt đối, sửa hook mất một giây, nền giữ y hệt.

Luật cứng:
- KHÔNG crop, không đổi kích thước: ảnh ra cùng khung và tỉ lệ với ảnh gốc (chủ shop chốt 21/12/2026
  sau khi bot tự cắt ảnh chi tiết sản phẩm sai tỉ lệ). Lớp phủ và chữ chỉ vẽ ĐÈ lên ảnh.
- Ảnh vào và ảnh ra đều phải nằm trong brain: tool do model gọi, model có thể bị nội dung nó đọc
  dắt đi, nên chốt đường dẫn ở code chứ không bằng lời dặn.
- Pillow nạp lười: lõi Javis không bắt buộc Pillow (requirements.txt), máy không có thì tool báo rõ.

Bốn khuôn (layout): top (chữ trên, phủ tối từ đỉnh xuống), bottom (chữ dưới, phủ tối từ đáy lên),
band (dải đặc ở đỉnh, phần ảnh dưới để sạch), center (chữ giữa, phủ tối đều). Font Be Vietnam Pro
ExtraBold đi kèm (OFL), đủ dấu tiếng Việt.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

FONT = Path(__file__).resolve().parent / "fonts" / "BeVietnamPro-ExtraBold.ttf"
LAYOUTS = ("top", "bottom", "band", "center")
DUOI_ANH = (".jpg", ".jpeg", ".png", ".webp")
HOOK_TOI_DA = 100          # quy ước bảng vận hành: hook dưới 100 ký tự
TRAN_BYTE = 30 * 1024 * 1024


# Font cho tên thương hiệu: Helvetica Bold (chủ shop chốt 21/12/2026). Helvetica không có giấy phép
# đi kèm được nên lấy font của máy: macOS có sẵn trong Helvetica.ttc. Máy khác thì rơi về font
# giống Helvetica nhất tìm được (Helvetica Neue, Arial, Liberation Sans, Nimbus Sans), cuối cùng
# mới về font hook đi kèm.
_FONT_BRAND = (
    ("/System/Library/Fonts/Helvetica.ttc", "Helvetica"),
    ("/System/Library/Fonts/HelveticaNeue.ttc", "Helvetica Neue"),
    ("/Library/Fonts/Arial Bold.ttf", None),
    ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", None),
    ("C:/Windows/Fonts/arialbd.ttf", None),
    ("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", None),
    ("/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf", None),
    ("/usr/share/fonts/opentype/urw-base35/NimbusSans-Bold.otf", None),
)


def _font_brand(co):
    """Helvetica Bold nếu máy có, không thì font gần giống nhất. Với .ttc thì dò đúng mặt Bold."""
    from PIL import ImageFont
    for duong, ho in _FONT_BRAND:
        if not Path(duong).is_file():
            continue
        if ho is None:
            try:
                return ImageFont.truetype(duong, co)
            except OSError:
                continue
        for i in range(12):
            try:
                f = ImageFont.truetype(duong, co, index=i)
            except OSError:
                break
            ten, kieu = f.getname()
            if ten == ho and kieu == "Bold":
                return f
    return ImageFont.truetype(str(FONT), co)


def _mau(s, mac_dinh):
    s = str(s or "").strip().lstrip("#")
    if re.fullmatch(r"[0-9a-fA-F]{6}", s):
        return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))
    return mac_dinh


def _ngat_dong(draw, chu, font, rong_toi_da):
    """Ngắt theo từ cho vừa bề rộng. Giữ xuống dòng người dùng tự đặt."""
    dong = []
    for doan in chu.split("\n"):
        hien = ""
        for tu in doan.split():
            thu = (hien + " " + tu).strip()
            if draw.textlength(thu, font=font) <= rong_toi_da or not hien:
                hien = thu
            else:
                dong.append(hien)
                hien = tu
        dong.append(hien)
    return [d for d in dong if d] or [""]


def _vua_khung(draw, chu, rong, cao, co_lon, co_nho):
    """Cỡ chữ lớn nhất mà cả khối chữ nằm gọn trong rong x cao. Không bao giờ tràn khung."""
    from PIL import ImageFont
    co = co_lon
    while True:
        font = ImageFont.truetype(str(FONT), co)
        dong = _ngat_dong(draw, chu, font, rong)
        cach = int(co * 0.22)
        cao_dong = font.getbbox("ÁẬỹg")[3] - font.getbbox("ÁẬỹg")[1]
        tong = len(dong) * cao_dong + (len(dong) - 1) * cach
        rong_max = max(draw.textlength(d, font=font) for d in dong)
        if (tong <= cao and rong_max <= rong) or co <= co_nho:
            # Cân dòng: thu hẹp bề rộng tới mức vẫn giữ số dòng, để không có dòng cuối mồ côi một chữ.
            if len(dong) > 1:
                hep = rong
                while hep > rong * 0.5:
                    thu = _ngat_dong(draw, chu, font, hep - 8)
                    if len(thu) != len(dong):
                        break
                    hep -= 8
                    dong = thu
            return font, dong, cao_dong, cach, tong
        co = max(co_nho, int(co * 0.92))


def _phu_doc(w, h, tu_tren, phan, do_dam):
    """Lớp phủ tối dạng dốc (gradient) theo chiều dọc."""
    from PIL import Image
    a = Image.new("L", (1, h), 0)
    vung = max(1, int(h * phan))
    for y in range(h):
        k = y if tu_tren else (h - 1 - y)
        t = max(0.0, 1.0 - k / vung)
        a.putpixel((0, y), int(255 * do_dam * (t ** 1.4)))
    return a.resize((w, h))


def render(src, dst, text, layout="bottom", brand="", text_color="FFFFFF", band_color="111111",
           overlay=0.65):
    """Vẽ hook lên ảnh src, lưu dst. Trả về dict thông tin. Ảnh ra cùng kích thước ảnh vào."""
    from PIL import Image, ImageDraw, ImageOps

    if layout not in LAYOUTS:
        raise ValueError(f"layout phải là một trong {', '.join(LAYOUTS)}")
    text = unicodedata.normalize("NFC", str(text or "")).strip()
    if not text:
        raise ValueError("thiếu text (câu hook)")
    goc = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    w, h = goc.size
    nen = goc.convert("RGBA")
    den = Image.new("RGBA", (w, h), (0, 0, 0, 255))
    le = int(min(w, h) * 0.07)
    co_lon, co_nho = int(min(w, h) * 0.056), max(14, int(min(w, h) * 0.032))
    mau_chu = _mau(text_color, (255, 255, 255))
    overlay = min(0.9, max(0.0, float(overlay)))
    draw = ImageDraw.Draw(nen)

    if layout == "band":
        cao_khoi = int(h * 0.26)
        font, dong, cao_dong, cach, tong = _vua_khung(draw, text, w - 2 * le, cao_khoi - le, co_lon, co_nho)
        cao_dai = max(int(tong + le * 1.2), int(h * 0.14))
        draw.rectangle([0, 0, w, cao_dai], fill=_mau(band_color, (17, 17, 17)) + (255,))
        y0, can = (cao_dai - tong) // 2, "left"
    else:
        cao_khoi = int(h * (0.36 if layout == "center" else 0.28))
        font, dong, cao_dong, cach, tong = _vua_khung(draw, text, w - 2 * le, cao_khoi, co_lon, co_nho)
        if layout == "center":
            mask = Image.new("L", (w, h), int(255 * overlay * 0.75))
            y0, can = (h - tong) // 2, "center"
        else:
            tren = layout == "top"
            mask = _phu_doc(w, h, tren, min(0.75, (tong + 2 * le) / h + 0.18), overlay)
            y0, can = (le if tren else h - le - tong), "left"
        nen = Image.composite(den, nen, mask)
        draw = ImageDraw.Draw(nen)

    bu = font.getbbox("ÁẬỹg")[1]
    y = y0 - bu
    for d in dong:
        x = (w - draw.textlength(d, font=font)) / 2 if can == "center" else le
        if layout != "band":   # bóng mờ nhẹ cho chữ nổi trên ảnh sáng
            draw.text((x + 2, y + 2), d, font=font, fill=(0, 0, 0, 140))
        draw.text((x, y), d, font=font, fill=mau_chu + (255,))
        y += cao_dong + cach

    brand = unicodedata.normalize("NFC", str(brand or "")).strip()
    if brand:
        fb = _font_brand(max(12, int(min(w, h) * 0.034)))
        bw = draw.textlength(brand, font=fb)
        by = (le // 2) if layout == "bottom" else (h - le // 2 - fb.size)
        net = max(1, fb.size // 22)   # nét viền cùng màu cho chữ "bold đậm" hơn mặt Bold thường
        draw.text((w - le // 2 - bw + 1, by + 1), brand, font=fb, fill=(0, 0, 0, 150))
        draw.text((w - le // 2 - bw, by), brand, font=fb, fill=(255, 255, 255, 240),
                  stroke_width=net, stroke_fill=(255, 255, 255, 240))

    ra = nen.convert("RGB")
    assert ra.size == (w, h)
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    if str(dst).lower().endswith(".png"):
        ra.save(dst)
    else:
        ra.save(dst, quality=92, subsampling=0)
    return {"size": f"{w}x{h}", "font_size": font.size, "lines": len(dong), "layout": layout}


def _trong_brain(vault, raw):
    p = Path(str(raw or "").strip()).expanduser()
    p = (p if p.is_absolute() else (vault / p)).resolve()
    p.relative_to(vault)        # ValueError nếu ra ngoài brain
    return p


def _slug(s):
    s = unicodedata.normalize("NFD", s.lower()).replace("đ", "d")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:40] or "hook"


def chen_chu(args, vault_root):
    """Lõi của tool, tách riêng để test không cần plugin host. Trả về chuỗi cho model."""
    args = args or {}
    if not vault_root:
        return "ERROR: không xác định được brain hiện tại."
    try:
        import PIL  # noqa: F401
    except ImportError:
        return "ERROR: máy chưa có Pillow. Chạy `pip install pillow` trong môi trường của Javis rồi thử lại."
    vault = Path(vault_root).resolve()
    text = str(args.get("text") or "").strip()
    if not text:
        return "ERROR: thiếu 'text' (câu hook cần chèn)."
    layout = str(args.get("layout") or "bottom").strip().lower()
    if layout not in LAYOUTS:
        return f"ERROR: layout '{layout}' không có. Chọn một trong: {', '.join(LAYOUTS)}."
    try:
        src = _trong_brain(vault, args.get("image"))
    except ValueError:
        return "ERROR: ảnh nằm ngoài brain. Chỉ chèn chữ được cho ảnh trong brain."
    if not src.is_file() or src.suffix.lower() not in DUOI_ANH:
        return f"ERROR: không thấy ảnh '{args.get('image')}' trong brain (nhận jpg/png/webp)."
    if src.stat().st_size > TRAN_BYTE:
        return "ERROR: ảnh lớn quá 30MB."
    out = str(args.get("out") or "").strip()
    try:
        dst = _trong_brain(vault, out) if out else (
            vault / "attachments" / "chen-chu" / f"{src.stem}_{layout}_{_slug(text)}.jpg")
    except ValueError:
        return "ERROR: đường dẫn lưu nằm ngoài brain."
    if dst.suffix.lower() not in (".jpg", ".jpeg", ".png"):
        dst = dst.with_suffix(".jpg")
    if dst.resolve() == src:
        return "ERROR: không ghi đè ảnh gốc. Đặt 'out' khác đường dẫn ảnh gốc."
    try:
        info = render(src, dst, text, layout=layout, brand=args.get("brand") or "",
                      text_color=args.get("text_color") or "FFFFFF",
                      band_color=args.get("band_color") or "111111",
                      overlay=args.get("overlay", 0.65))
    except Exception as e:
        return f"ERROR: chèn chữ thất bại: {e}"
    rel = dst.relative_to(vault).as_posix()
    nhac = (f" Lưu ý: hook dài {len(text)} ký tự, nên dưới {HOOK_TOI_DA}." if len(text) > HOOK_TOI_DA else "")
    return (f"Đã chèn chữ (khuôn {info['layout']}, {info['lines']} dòng, cỡ {info['font_size']}px), "
            f"giữ nguyên khung {info['size']} của ảnh gốc, lưu tại {rel}.{nhac} "
            f"HÃY NHÚNG vào câu trả lời: ![{text[:40]}]({rel})")


def register(ctx):
    def _check():
        if not FONT.is_file():
            return "Thiếu file font của plugin image-text (fonts/BeVietnamPro-ExtraBold.ttf)."
        return None

    def _run(args, cctx):
        return chen_chu(args, getattr(cctx, "vault_root", None))

    ctx.register_tool(
        name="javis_image_text",
        description=("Chèn câu HOOK lên một ảnh trong brain bằng code (chữ tiếng Việt luôn đúng dấu, KHÔNG nhờ AI vẽ "
                     "chữ). Giữ nguyên khung và tỉ lệ ảnh gốc, không crop, không ghi đè ảnh gốc. Tham số: image "
                     "(đường dẫn ảnh trong brain, bắt buộc), text (hook, nên dưới 100 ký tự, bắt buộc), layout "
                     "(top|bottom|band|center: xoay khuôn giữa các ảnh liền nhau để cả loạt không lộ một khuôn), "
                     "brand (tên thương hiệu nhỏ ở góc, tuỳ chọn), out (đường dẫn lưu trong brain, tuỳ chọn). "
                     "Ảnh nhiều chi tiết ở đỉnh thì dùng bottom, nhiều chi tiết ở đáy thì dùng top hoặc band. "
                     "Sau khi gọi, NHÚNG ![](đường-dẫn) trả về vào câu trả lời."),
        handler=_run, min_mode="safe", check_fn=_check,
        schema={"type": "object", "properties": {
            "image": {"type": "string", "description": "Ảnh nền trong brain, vd attachments/san-pham/ao-polo-1.jpg"},
            "text": {"type": "string", "description": "Câu hook cần chèn (nên dưới 100 ký tự). Xuống dòng bằng \\n nếu muốn tự ngắt."},
            "layout": {"type": "string", "enum": list(LAYOUTS),
                       "description": "top: chữ trên; bottom: chữ dưới (mặc định); band: dải đặc ở đỉnh; center: chữ giữa"},
            "brand": {"type": "string", "description": "Tên thương hiệu nhỏ ở góc, vd Donnan.vn (tuỳ chọn)"},
            "text_color": {"type": "string", "description": "Màu chữ hex, mặc định FFFFFF"},
            "band_color": {"type": "string", "description": "Màu dải khi layout=band, hex, mặc định 111111"},
            "overlay": {"type": "number", "description": "Độ phủ tối 0-0.9, mặc định 0.65"},
            "out": {"type": "string", "description": "Đường dẫn lưu trong brain (tuỳ chọn). Mặc định attachments/chen-chu/"}},
            "required": ["image", "text"]},
    )
