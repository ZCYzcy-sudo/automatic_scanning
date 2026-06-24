import base64
import io
import re
import sys
import os
sys.stdout.reconfigure(encoding='utf-8')
from pathlib import Path
from typing import Any, Dict, Optional
from barcode import Code128
from barcode.writer import ImageWriter
from PIL import Image

# ===================== 【打包后路径兼容】 =====================
def get_resource_path(relative_path):
    if hasattr(sys, '_MEIPASS'):
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = os.path.join(sys._MEIPASS, "playwright")
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.abspath("."), relative_path)

# ===================== 【配置】 =====================
CONFIG = {
    "print_api": "https://wdgw.jtexpress.com.cn/ops/wdbutler/rebackTransferExpress/printWaybill",
    "authToken": "6f07843a2de745dfb575002bdd0e3ca7",
    "waybill_id": "JT2182377532341",
    "paper_width_mm": 76,
    "dpi": 203,
    "render_scale": 3,
    "print_font_family": '"Microsoft YaHei","SimHei",sans-serif',
    "print_threshold": 140,
    "printer_doc_name": "Jitu",
    "two_code_barcode": "JT5481926729884",
    "print_h_align": "center",
    "print_offset_x": 15,
    "print_offset_y": 0,
}

data_dict = {
    "three_code": "",
    "wd_name": "",
    "sjr_name": "",
    "sjr_phone": "",
    "sjr_addr": "",
    "jjr_name": "",
    "jjr_phone": "",
    "jjr_addr": "",
    "kh_name": "",
    "pjy_name": "",
    "cz_name": "",
    "cz_date": "",
    "bz": "",
}

class WebSkt:
    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        self.config = CONFIG if config is None else config

    def barcode_png_data_uri(self, value: str) -> str:
        buf = io.BytesIO()
        Code128(value, writer=ImageWriter(dpi=400)).write(
            buf,
            {
                "write_text": False,
                "module_height": 50,
                "module_width": 2.2,
            },
        )
        b64 = base64.standard_b64encode(buf.getvalue()).decode("ascii")
        return f"data:image/png;base64,{b64}"

    def inject_two_code_barcode(self, html: str, barcode_value: str) -> str:
        if not (barcode_value or "").strip():
            return html
        data_uri = self.barcode_png_data_uri(barcode_value.strip())
        order = barcode_value.strip()

        inner1 = (
            '<div class="one-code-box" style="display:flex; flex-direction: column; align-items:center;'
            "justify-content:center;padding:5px 30px 0px 40px;box-sizing:border-box;\">"
            f'<img src="{data_uri}" alt="" '
            'style="height:50px;width:100%;object-fit:contain;object-position:center;" />'
            f'<div style="font-size:14px;text-align:center;">{order}</div>'
            "</div>"
        )

        html = re.sub(
            r'<div\s+class="one-code-box"\s*>\s*</div>',
            inner1,
            html,
            count=1,
            flags=re.IGNORECASE | re.DOTALL,
        )

        inner = (
            '<div class="two-code-box" style="display:flex; flex-direction: column; align-items:center;'
            "justify-content:center;padding:5px 30px 0px 40px;box-sizing:border-box;\">"
            f'<img src="{data_uri}" alt="" '
            'style="height:50px;width:100%;object-fit:contain;object-position:center;" />'
            f'<div style="font-size:14px;text-align:center;">{order}</div>'
            "</div>"
        )

        html = re.sub(
            r'<div\s+class="two-code-box"\s*>\s*</div>',
            inner,
            html,
            count=1,
            flags=re.IGNORECASE | re.DOTALL,
        )
        return html

    def apply_print_data_to_html(self, html: str, print_data: Dict[str, str]) -> str:
        pd = print_data or {}

        def _sub(pattern: str, value: str, text: str, count: int = 1) -> str:
            if not value:
                return text

            def _repl(match: re.Match[str]) -> str:
                return match.group(1) + value + match.group(2)

            return re.sub(
                pattern, _repl, text, count=count, flags=re.IGNORECASE | re.DOTALL
            )

        three = (pd.get("three_code") or "").strip()
        if three:
            html = _sub(
                r'(<div class="three-code">\s*)[\s\S]*?(\s*</div>)',
                three,
                html,
            )

        wd = (pd.get("wd_name") or "").strip()
        if wd:
            html = _sub(
                r'(<div class="right word-wrap-all network width-190">)[^<]*(</div>)',
                wd,
                html,
            )

        sjr_name = (pd.get("sjr_name") or "").strip()
        sjr_phone = (pd.get("sjr_phone") or "").strip()
        sjr_addr = (pd.get("sjr_addr") or "").strip()
        if sjr_name:
            html = _sub(
                r'(<div class="height-83 width-all border-bottom-dashed split-column">[\s\S]*?'
                r'<div class="right width-170"><span>)[^<]*(</span></div>)',
                sjr_name,
                html,
            )
        if sjr_phone:
            html = _sub(
                r'(<div class="height-83 width-all border-bottom-dashed split-column">[\s\S]*?'
                r'<div class="right width-70"><span>)[^<]*(</span></div>)',
                sjr_phone,
                html,
            )
        if sjr_addr:
            html = _sub(
                r'(<div class="height-83 width-all border-bottom-dashed split-column">[\s\S]*?'
                r'<div class="right word-wrap-all">)[^<]*(</div>)',
                sjr_addr,
                html,
            )

        jjr_name = (pd.get("jjr_name") or "").strip()
        jjr_phone = (pd.get("jjr_phone") or "").strip()
        jjr_addr = (pd.get("jjr_addr") or "").strip()
        if jjr_name:
            html = _sub(
                r'(<div class="height-52 width-all split-column">[\s\S]*?'
                r'<div class="right width-170"><span>)[^<]*(</span></div>)',
                jjr_name,
                html,
            )
        if jjr_phone:
            html = _sub(
                r'(<div class="height-52 width-all split-column">[\s\S]*?'
                r'<div class="right width-70"><span>)[^<]*(</span></div>)',
                jjr_phone,
                html,
            )
        if jjr_addr:
            html = _sub(
                r'(<div class="height-52 width-all split-column">[\s\S]*?'
                r'<div class="right word-wrap-all">)[^<]*(</div>)',
                jjr_addr,
                html,
            )

        kh = (pd.get("kh_name") or "").strip()
        if kh:
            html = _sub(r'(客户名称：<span>)[^<]*(</span>)', kh, html)

        pjy = (pd.get("pjy_name") or "").strip()
        if pjy:
            html = _sub(r'(收派员：<span>)[^<]*(</span>)', pjy, html)

        cz_name = (pd.get("cz_name") or "").strip()
        if cz_name:
            html = _sub(r'(操作单位：<span>)[^<]*(</span>)', cz_name, html)

        cz_date = (pd.get("cz_date") or "").strip()
        if cz_date:
            html = _sub(r'(操作时间：<span>)[^<]*(</span>)', cz_date, html)

        bz = (pd.get("bz") or "").strip()
        if bz:
            html = _sub(
                r'(<div class="right padding-l-10 color-188">)[^<]*(</div>)',
                bz,
                html,
            )
        return html

    def _inject_print_sharpness_css(self, html: str) -> str:
        font_family = str(
            self.config.get("print_font_family") or '"Microsoft YaHei","SimHei",sans-serif'
        )
        css = f"""
<style id="print-sharpness">
html, .pdfDom, .pdfDom * {{
  font-family: {font_family} !important;
  -webkit-font-smoothing: none;
  -moz-osx-font-smoothing: grayscale;
  font-smooth: never;
  text-rendering: geometricPrecision;
}}
</style>
"""
        if "</head>" in html.lower():
            return re.sub(r"</head>", css + "</head>", html, count=1, flags=re.IGNORECASE)
        return css + html

    # ===================== 【关键：使用打包好的浏览器】 =====================
    def html_to_image(self, html_content: str) -> bytes:
        from playwright.sync_api import sync_playwright
        
        # 移除可能导致问题的环境变量
        if "PLAYWRIGHT_BROWSERS_PATH" in os.environ:
            del os.environ["PLAYWRIGHT_BROWSERS_PATH"]

        scale = float(self.config.get("render_scale") or 1)
        if scale < 1: scale = 1

        with sync_playwright() as p:
            # 强制使用正确的浏览器路径
            browser_path = p.chromium.executable_path
            print(f"📦 使用浏览器路径: {browser_path}")
            
            # 直接传递 executable_path 参数
            browser = p.chromium.launch(
                headless=True,
                args=["--disable-gpu"],
                executable_path=browser_path,
            )
            context = browser.new_context(
                viewport={"width": 400, "height": 650},
                device_scale_factor=scale,
            )
            try:
                page = context.new_page()
                page.set_content(html_content, wait_until="domcontentloaded")
                dom = page.locator(".pdfDom")
                dom.wait_for(timeout=5000)
                img_bytes = dom.screenshot(scale="device")
            finally:
                context.close()
                browser.close()
        return img_bytes

    def print_image(self, img_bytes: bytes, printer_name: Optional[str] = None) -> None:
        import win32con
        import win32print
        import win32ui
        from PIL import ImageWin
        
        if printer_name is None:
            printer_name = win32print.GetDefaultPrinter()
        img = Image.open(io.BytesIO(img_bytes))

        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")

        mm2px = lambda mm: int(mm * self.config["dpi"] / 25.4)
        target_w = mm2px(self.config["paper_width_mm"])
        w, h = img.size
        scale = target_w / w
        target_h = int(h * scale)

        img = img.convert("L").resize((target_w, target_h), Image.LANCZOS)

        threshold_cfg = self.config.get("print_threshold")
        if threshold_cfg is not None:
            threshold = int(threshold_cfg)
            img = img.point(lambda p: 0 if p < threshold else 255, mode="1")

        hdc = win32ui.CreateDC()
        hdc.CreatePrinterDC(printer_name)
        printable_w = int(hdc.GetDeviceCaps(win32con.HORZRES))
        printable_h = int(hdc.GetDeviceCaps(win32con.VERTRES))

        h_align = str(self.config.get("print_h_align", "center")).lower().strip()
        extra_x = int(self.config.get("print_offset_x", 0) or 0)
        extra_y = int(self.config.get("print_offset_y", 0) or 0)

        if printable_w > 0 and target_w <= printable_w:
            if h_align == "right":
                x0 = printable_w - target_w
            elif h_align == "left":
                x0 = 0
            else:
                x0 = (printable_w - target_w) // 2
        else:
            x0 = 0
        y0 = 0
        x0 += extra_x
        y0 += extra_y
        if printable_w > 0 and target_w <= printable_w:
            x0 = max(0, min(x0, printable_w - target_w))

        hdc.StartDoc(self.config.get("printer_doc_name", "Jitu"))
        hdc.StartPage()
        dib = ImageWin.Dib(img)
        dib.draw(hdc.GetHandleOutput(), (x0, y0, x0 + target_w, y0 + target_h))
        hdc.EndPage()
        hdc.EndDoc()
        hdc.DeleteDC()
        print("✅ 打印完成")

    def _load_waybill_html_template(self) -> str:
        html_path = get_resource_path("imgpdf.html")
        print(f"📦 使用 HTML 文件路径：{html_path}")
        with open(html_path, "r", encoding="utf-8") as f:
            raw = f.read()
        low = raw.lower()
        start = low.find("<!doctype")
        if start < 0: start = low.find("<html")
        if start >= 0:
            end = low.rfind("</html>")
            return raw[start : end + len("</html>")] if end >= start else raw[start:]
        return raw

    def auto_print_with_data(
        self, waybill_id: str, print_data: Dict[str, str], printer_name: Optional[str] = None,
    ) -> None:
        print(f"📦 打印运单（列表数据）：{waybill_id}")
        html = self._load_waybill_html_template()
        html = self._inject_print_sharpness_css(html)
        html = self.apply_print_data_to_html(html, print_data)
        barcode_value = waybill_id
        html = self.inject_two_code_barcode(html, str(barcode_value))
        img_bytes = self.html_to_image(html)
        print(img_bytes,'img_bytes len')
        # self.print_image(img_bytes, printer_name)

_default = WebSkt()

# ===================== 启动 =====================
if __name__ == "__main__":
    import json
    import sys

    # 从 stdin 读取 JSON 数据
    try:
        json_input = sys.stdin.read()
        data = json.loads(json_input)
        waybill_id = data.get('waybill_id')
        print_data = data.get('print_data', {})
        printer_name = data.get('printer_name')
        _default.auto_print_with_data(waybill_id, print_data, printer_name)
    except Exception as e:
        print(f"❌ 执行失败: {e}")
        sys.exit(1)