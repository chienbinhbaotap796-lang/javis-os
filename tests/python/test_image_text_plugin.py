"""Bundled plugin image-text: chèn hook lên ảnh bằng code (tool javis_image_text).

Expected:
  - ảnh ra CÙNG kích thước ảnh vào ở cả 4 khuôn (không crop, không đổi tỉ lệ), kể cả ảnh dọc;
  - hook dài vẫn nằm gọn trong khung (cỡ chữ tự co);
  - ảnh ngoài brain, đường dẫn lưu ngoài brain, ghi đè ảnh gốc, layout lạ đều bị từ chối;
  - plugin đăng ký đúng tên tool trong plugin.yaml.

Run:
    python tests/python/test_image_text_plugin.py
"""
from _paths import ROOT  # noqa: E402
import importlib.util
import sys
import tempfile
from pathlib import Path

fails = []


def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (f"  {extra}" if extra and not cond else ""))
    if not cond:
        fails.append(name)


try:
    from PIL import Image
except ImportError:
    print("skip: không có Pillow")
    sys.exit(0)

PDIR = ROOT / "system" / "plugins" / "image-text"
spec = importlib.util.spec_from_file_location("image_text_plugin", PDIR / "plugin.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

VAULT = Path(tempfile.mkdtemp(prefix="javis-imgtext-"))
(VAULT / "attachments").mkdir()
Image.new("RGB", (1080, 1350), (200, 120, 100)).save(VAULT / "attachments" / "doc.jpg")
Image.new("RGB", (800, 800), (240, 240, 240)).save(VAULT / "attachments" / "vuong.png")
HOOK = "Quần nỉ ống suông, mặc từ sáng tới tối không bí, đi học đi làm đều được"

for anh, size in (("attachments/doc.jpg", (1080, 1350)), ("attachments/vuong.png", (800, 800))):
    for lay in m.LAYOUTS:
        out = f"attachments/out/{Path(anh).stem}-{lay}.jpg"
        r = m.chen_chu({"image": anh, "text": HOOK, "layout": lay, "brand": "Donnan.vn", "out": out}, str(VAULT))
        ok = r.startswith("Đã chèn chữ") and (VAULT / out).is_file()
        check(f"{anh} {lay}: chạy được", ok, r)
        if ok:
            check(f"{anh} {lay}: giữ nguyên khung {size}", Image.open(VAULT / out).size == size)

r = m.chen_chu({"image": "attachments/doc.jpg", "text": "Hook mặc định"}, str(VAULT))
check("mặc định lưu vào attachments/chen-chu/", "attachments/chen-chu/" in r, r)

dai = "Rất dài " * 40
r = m.chen_chu({"image": "attachments/vuong.png", "text": dai, "out": "attachments/out/dai.jpg"}, str(VAULT))
check("hook dài vẫn chạy và có nhắc dưới 100 ký tự", r.startswith("Đã chèn chữ") and "dưới 100" in r, r)

check("chặn ảnh ngoài brain", m.chen_chu({"image": "../../etc/passwd", "text": "x"}, str(VAULT)).startswith("ERROR"))
check("chặn lưu ngoài brain",
      m.chen_chu({"image": "attachments/doc.jpg", "text": "x", "out": "/tmp/ngoai.jpg"}, str(VAULT)).startswith("ERROR"))
check("không ghi đè ảnh gốc",
      m.chen_chu({"image": "attachments/doc.jpg", "text": "x", "out": "attachments/doc.jpg"}, str(VAULT)).startswith("ERROR"))
check("layout lạ bị từ chối",
      m.chen_chu({"image": "attachments/doc.jpg", "text": "x", "layout": "zigzag"}, str(VAULT)).startswith("ERROR"))
check("thiếu text bị từ chối", m.chen_chu({"image": "attachments/doc.jpg"}, str(VAULT)).startswith("ERROR"))
check("ảnh gốc không bị đổi", Image.open(VAULT / "attachments" / "doc.jpg").size == (1080, 1350))


class _Ctx:
    def __init__(self):
        self.tools = []

    def register_tool(self, name, **kw):
        self.tools.append(name)


c = _Ctx()
m.register(c)
yml = (PDIR / "plugin.yaml").read_text(encoding="utf-8")
check("đăng ký javis_image_text khớp plugin.yaml", c.tools == ["javis_image_text"] and "javis_image_text" in yml)
check("có file font và giấy phép OFL", m.FONT.is_file() and (PDIR / "fonts" / "OFL.txt").is_file())

if fails:
    print(f"\n{len(fails)} FAIL")
    sys.exit(1)
print("\nALL OK")
