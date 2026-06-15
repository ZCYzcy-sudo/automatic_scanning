import base64
import io
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Optional
import win32con
import win32print
import win32ui
from barcode import Code128
from barcode.writer import ImageWriter
from PIL import Image, ImageWin
from playwright.sync_api import sync_playwright

from api import RebackApi


# ===================== 【配置】 =====================
CONFIG = {
    "print_api": "https://wdgw.jtexpress.com.cn/ops/wdbutler/rebackTransferExpress/printWaybill",
    "authToken": "6f07843a2de745dfb575002bdd0e3ca7",
    "waybill_id": "JT2182377532341",
    "paper_width_mm": 76,
    "dpi": 203,
    # Playwright 截图设备像素比：越大文字越清晰，但越慢（建议 3～4）
    "render_scale": 3,
    # 热敏打印字体（黑体/雅黑在小字号下通常比宋体更清晰）
    "print_font_family": '"Microsoft YaHei","SimHei","PingFang SC",sans-serif',
    # 二值化阈值 0–255：转纯黑/白后笔画更利；None 关闭
    "print_threshold": 140,
    "printer_doc_name": "Jitu",
    # 二联码区域（.two-code-box）展示的条码内容；None 则使用 auto_print 传入的运单号
    "two_code_barcode": "JT5481926729884",
    # 打印在可打印区域内的水平对齐：left / center / right（默认居中，避免整页偏左）
    "print_h_align": "center",
    # 在上述对齐基础上再平移（设备像素）：正数向右、负数向左；个别驱动可微调 2～8
    "print_offset_x": 15,
    "print_offset_y": 0,
}

data_dict = {
    "three-code": "",  # 三段码
    "wd_name": "",  # 网点名称
    "sjr_name": "",  # 收件人名称
    "sjr_phone": "",  # 收件人账号
    "sjr_addr": "",  # 收件人地址
    "jjr_name": "",  # 寄件人名称
    "jjr_phone": "",  # 寄件人账号
    "jjr_addr": "",  # 寄件人地址
    "kh_name": "",  # 客户名称
    "pjy_name": "",  # 派件员名称
    "cz_name": "",  # 操作单位
    "cz_date": "",  # 操作时间
    "bz": "",  # 备注
    "msg": "",
}


class WebSkt:
    """
    面单 HTML → 截图 → 热敏打印；逻辑与原模块级函数一致。
    默认使用模块级 CONFIG；也可传入独立 config 字典。
    """

    _chromium_verified: bool = False

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        self.config = CONFIG if config is None else config

    def ensure_playwright_chromium_installed(self) -> None:
        """
        确保 Playwright 的 Chromium 浏览器内核已下载。
        否则 playwright 的 launch 会直接报错（Executable doesn't exist...）。
        """
        if WebSkt._chromium_verified:
            return

        try:
            with sync_playwright() as p:
                exec_path = getattr(p.chromium, "executable_path", None)
            if exec_path and Path(exec_path).exists():
                WebSkt._chromium_verified = True
                return
        except Exception:
            # 这里不要直接失败，后续会用 install 再兜底
            pass

        print("Playwright Chromium 未安装，正在自动下载（可能需要几分钟）...")
        cmd = [sys.executable, "-m", "playwright", "install", "chromium"]
        subprocess.run(cmd, check=True)
        WebSkt._chromium_verified = True

    def barcode_png_data_uri(self, value: str) -> str:
        """Code128 条码 PNG，供 Playwright 内嵌 data URI 使用。"""
        buf = io.BytesIO()
        Code128(value, writer=ImageWriter(dpi=400)).write(
            buf,
            {
                "write_text": False,
                # "font_size": 9,
                # "text_distance": 3.0,
                "module_height": 50,
                "module_width": 2.2,
                # "quiet_zone": 1.2,
            },
        )
        b64 = base64.standard_b64encode(buf.getvalue()).decode("ascii")
        return f"data:image/png;base64,{b64}"

    def inject_two_code_barcode(self, html: str, barcode_value: str) -> str:
        if not (barcode_value or "").strip():
            return html
        data_uri = self.barcode_png_data_uri(barcode_value.strip())
        order = self.config["two_code_barcode"]

        inner1 = (
            '<div class="one-code-box" style="display:flex; flex-direction: column; align-items:center;'
            "justify-content:center;padding:5px 15px 0px 40px;box-sizing:border-box;\">"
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
            "justify-content:center;padding:5px 15px 0px 40px;box-sizing:border-box;\">"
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
        """将列表接口解析出的 print_data 填入面单 HTML 模板。"""
        pd = print_data or {}

        def _sub(pattern: str, value: str, text: str, count: int = 1) -> str:
            if not value:
                return text

            def _repl(match: re.Match[str]) -> str:
                return match.group(1) + value + match.group(2)

            return re.sub(
                pattern, _repl, text, count=count, flags=re.IGNORECASE | re.DOTALL
            )

        three = (pd.get("three-code") or "").strip()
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
        """注入字体与抗锯齿设置，提升热敏打印清晰度。"""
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

    # def get_waybill_data(self, waybill_id: str) -> Dict[str, Any]:
    #     return RebackApi(
    #         auth_token=self.config["authToken"],
    #         print_api=self.config["print_api"],
    #         default_timeout=10,
    #     ).fetch_reback_print_waybill(waybill_id)

    def html_to_image(self, html_content: str) -> bytes:
        self.ensure_playwright_chromium_installed()

        scale = float(self.config.get("render_scale") or 1)
        if scale < 1:
            scale = 1

        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                # Windows 环境下通常不需要，但禁用 GPU 更稳定（尤其是截图渲染）。
                args=["--disable-gpu"],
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

                # scale="device"：按 device_scale_factor 输出物理像素，减轻再放大到纸张宽度时的模糊
                img_bytes = dom.screenshot(scale="device")
            finally:
                context.close()
                browser.close()

        return img_bytes

    def print_image(self, img_bytes: bytes) -> None:
        printer_name = win32print.GetDefaultPrinter()
        img = Image.open(io.BytesIO(img_bytes))

        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")

        mm2px = lambda mm: int(mm * self.config["dpi"] / 25.4)
        target_w = mm2px(self.config["paper_width_mm"])
        w, h = img.size
        scale = target_w / w
        target_h = int(h * scale)

        # 先转灰度再缩放，最后二值化，避免彩色边缘发虚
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
        html_path = Path(__file__).resolve().parent / "imgpdf.html"
        raw = html_path.read_text(encoding="utf-8", errors="replace")
        low = raw.lower()
        start = low.find("<!doctype")
        if start < 0:
            start = low.find("<html")
        if start >= 0:
            end = low.rfind("</html>")
            return raw[start : end + len("</html>")] if end >= start else raw[start:]
        return raw

    def auto_print_with_data(
        self,
        waybill_id: str,
        print_data: Dict[str, str],
    ) -> None:
        """使用列表接口解析出的 print_data 填充面单并打印。"""
        print(f"📦 打印运单（列表数据）：{waybill_id}")
        html = self._load_waybill_html_template()
        html = self._inject_print_sharpness_css(html)
        html = self.apply_print_data_to_html(html, print_data)
        barcode_value = self.config.get("two_code_barcode") or waybill_id
        html = self.inject_two_code_barcode(html, str(barcode_value))
        img_bytes = self.html_to_image(html)
        self.print_image(img_bytes)

    def auto_print(self, waybill_id: str) -> None:
        print(f"📦 获取运单：{waybill_id}")
        html = self._load_waybill_html_template()
        html = self._inject_print_sharpness_css(html)
        barcode_value = self.config.get("two_code_barcode") or waybill_id
        html = self.inject_two_code_barcode(html, str(barcode_value))
        img_bytes = self.html_to_image(html)
        self.print_image(img_bytes)


# 与原先函数式接口兼容（默认使用模块级 CONFIG）
_default = WebSkt()
ensure_playwright_chromium_installed = _default.ensure_playwright_chromium_installed
barcode_png_data_uri = _default.barcode_png_data_uri
inject_two_code_barcode = _default.inject_two_code_barcode
# get_waybill_data = _default.get_waybill_data
html_to_image = _default.html_to_image
print_image = _default.print_image
auto_print = _default.auto_print


# ===================== 启动 =====================
if __name__ == "__main__":
    auto_print(CONFIG["waybill_id"])
